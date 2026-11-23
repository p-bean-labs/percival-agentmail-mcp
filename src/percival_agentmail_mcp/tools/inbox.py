"""Inbox management tools (3 tools)."""

import json
import re

from mcp.server.fastmcp import Context, FastMCP

from percival_agentmail_mcp.client import AgentMailClientWrapper
from percival_agentmail_mcp.config import ServerConfig
from percival_agentmail_mcp.constants import MAX_RESULTS_CAP
from percival_agentmail_mcp.decorators import retryable, with_agentmail
from percival_agentmail_mcp.helpers import cap_limit

# Bug D residual — discovered live 2026-07-22 against the
# agentmail API: it rejects ``display_name`` with the literal
# characters ``(`` or ``)`` ("Display name contains invalid
# character(s): ( )" — HTTP 400 ValidationError). The handler
# short-circuits here so the LLM gets a clear, actionable error
# instead of a generic Bad-Request echo.
_DISPLAY_NAME_FORBIDDEN_CHARS = re.compile(r"[()]")

# Status values accepted by the AgentMail provider (wheel 2.0.26).
# The provider omits ``status`` when the inbox is active.
_INBOX_STATUSES = ("active", "deactivated")

# Signature limits enforced by the provider (see §2.1 of the refactor
# plan): ``text`` up to 1.000 characters, ``html`` up to 4.000.
_SIGNATURE_TEXT_MAX = 1000
_SIGNATURE_HTML_MAX = 4000

# Fields projected from the inbox object returned by the PATCH. The
# whitelist keeps the documented ``Inbox`` fields, drops unknown extras
# the SDK may carry (``Inbox`` is ``extra="allow"``) and never leaks
# credentials echoed back inside nested structures.
_INBOX_RESPONSE_FIELDS = (
    "pod_id",
    "inbox_id",
    "email",
    "display_name",
    "client_id",
    "status",
    "deactivate_at",
    "signature",
    "metadata",
    "created_at",
    "updated_at",
)


def _normalize_display_name(value: str) -> str:
    """Trim and compress whitespace on a display_name before sending.

    The AgentMail upstream rejects ``display_name`` containing
    parentheses ("(" or ")") with HTTP 400. We surface this as a
    clear ValueError BEFORE paying a round-trip to the API.
    """
    trimmed = " ".join(value.split())
    if _DISPLAY_NAME_FORBIDDEN_CHARS.search(trimmed):
        raise ValueError(
            "display_name may not contain '(' or ')'. The AgentMail upstream "
            "rejects these characters with HTTP 400 'Display name contains "
            "invalid character(s): ( )'. Remove the parenthesized suffix — "
            "e.g. 'Nano v2 - MCP Test' instead of 'Nano v2 - MCP Test "
            "(v0.8.0)'."
        )
    return trimmed


def _normalize_status(value: str) -> str:
    """Validate the inbox status before it reaches the provider."""
    normalized = value.strip().lower()
    if normalized not in _INBOX_STATUSES:
        raise ValueError(
            f"status must be one of {list(_INBOX_STATUSES)}, got {value!r}. "
            "Use 'active' to (re)activate the inbox and 'deactivated' to stop "
            "receiving and sending mail."
        )
    return normalized


def _normalize_signature(value: dict) -> dict:
    """Validate the signature payload before it reaches the provider.

    The provider expects ``{"text": ..., "html": ...}`` where ``text``
    is required (up to 1.000 characters) and ``html`` is optional (up
    to 4.000). Anything else is rejected locally so the caller gets a
    precise message instead of an opaque upstream 400.
    """
    if not isinstance(value, dict):
        raise ValueError(
            "signature must be a JSON object with a 'text' key and an optional "
            f"'html' key, got {type(value).__name__}: {value!r}."
        )
    unknown = sorted(key for key in value if key not in ("text", "html"))
    if unknown:
        raise ValueError(
            f"signature contains unsupported key(s) {unknown}. Only 'text' and "
            "'html' are accepted by the AgentMail provider."
        )
    text = value.get("text")
    if not isinstance(text, str) or not text.strip():
        raise ValueError(
            f"signature requires a non-empty 'text' string (up to {_SIGNATURE_TEXT_MAX} characters). Got text={text!r}."
        )
    if len(text) > _SIGNATURE_TEXT_MAX:
        raise ValueError(
            f"signature.text is {len(text)} characters; the AgentMail provider accepts at most {_SIGNATURE_TEXT_MAX}."
        )
    normalized: dict[str, str] = {"text": text}
    html = value.get("html")
    if html is not None:
        if not isinstance(html, str) or not html.strip():
            raise ValueError(
                "signature.html must be a non-empty string when provided "
                f"(up to {_SIGNATURE_HTML_MAX} characters). Got html={html!r}."
            )
        if len(html) > _SIGNATURE_HTML_MAX:
            raise ValueError(
                f"signature.html is {len(html)} characters; the AgentMail "
                f"provider accepts at most {_SIGNATURE_HTML_MAX}."
            )
        normalized["html"] = html
    return normalized


def _project_inbox(payload: dict, *, client: AgentMailClientWrapper, config: ServerConfig) -> dict:
    """Project the inbox returned by the PATCH and mask secrets.

    Only the documented ``Inbox`` fields are kept, ``status`` is
    normalized to ``active`` when the provider omits it (the provider
    omits the field for active inboxes), and any occurrence of the API
    key is masked — including inside nested structures such as
    ``metadata`` or the signature body.
    """
    projected = {key: payload[key] for key in _INBOX_RESPONSE_FIELDS if key in payload}
    projected.setdefault("status", "active")
    return client.sanitize_payload(projected, redact_values=(config.api_key,))


def register(mcp: FastMCP) -> None:
    @mcp.tool("mail_get_inbox_info")
    @with_agentmail
    async def get_inbox_info(
        ctx: Context,
        client: AgentMailClientWrapper,
        config: ServerConfig,
    ) -> str:
        """Returns safe inbox display and timestamp metadata without identifiers or arbitrary user metadata.

        The projection is restricted to ``display_name``, ``created_at``,
        ``updated_at`` and ``status``. ``status`` is ``"active"`` or
        ``"deactivated"``; the provider omits the field for active
        inboxes, so a missing status is reported as ``"active"``.
        """
        inbox = await client.client.inboxes.get(inbox_id=config.inbox_id)
        payload = json.loads(await client.format_response(inbox))
        if isinstance(payload, dict):
            projected = {key: payload[key] for key in ("display_name", "created_at", "updated_at") if key in payload}
            status = payload.get("status")
            projected["status"] = status if isinstance(status, str) and status else "active"
            payload = projected
        return json.dumps(payload, indent=2)

    @mcp.tool("mail_update_inbox")
    @with_agentmail
    async def update_inbox(
        ctx: Context,
        client: AgentMailClientWrapper,
        config: ServerConfig,
        display_name: str | None = None,
        metadata: dict | None = None,
        status: str | None = None,
        signature: dict[str, str] | None = None,
        clear_signature: bool = False,
    ) -> str:
        """Modifies the agent's primary inbox settings.

        At least one effective field MUST be provided — ``display_name``,
        ``metadata``, ``status``, ``signature`` or ``clear_signature=true``
        — because the AgentMail upstream rejects empty-body updates with
        HTTP 400 (Bug D in the 2026-07-21 incident report). The
        ``display_name`` is trimmed and internal whitespace is compressed
        before being sent.

        ``metadata`` must be a JSON object (``dict``); anything else
        produces a clear ``ValueError`` before reaching the SDK. The
        ``metadata`` kwarg is exposed by the AgentMail SDK pinned in
        ``uv.lock`` (2.0.26).

        ``status`` is ``"active"`` or ``"deactivated"``. A deactivated
        inbox does not receive incoming mail (messages that arrive while
        it is deactivated are discarded and are NOT delivered after
        reactivation), does not send outgoing mail and does not deliver
        scheduled drafts; reactivation with ``status="active"`` does not
        resend scheduled drafts that failed while it was deactivated.

        ``signature`` is the signature AgentMail appends to every message
        the inbox sends: ``{"text": "..."}`` (up to 1000 characters) plus
        an optional ``"html"`` part (up to 4000 characters). Omitting
        ``signature`` — or passing ``null`` — preserves the current
        signature. Use ``clear_signature=true`` to remove it; it cannot
        be combined with ``signature``.
        """
        norm_name = _normalize_display_name(display_name) if display_name else None
        # metadata must be a dict (JSON object); reject anything else
        # client-side so the LLM gets a clear hint instead of an opaque
        # Pydantic ValidationError from the SDK.
        if metadata is not None and not isinstance(metadata, dict):
            raise ValueError(
                "update_inbox expects `metadata` to be a JSON object "
                f"(dict of string→string), got {type(metadata).__name__}: "
                f"{metadata!r}. Use display_name= for human-readable labels."
            )
        norm_meta = metadata if metadata else None
        norm_status = _normalize_status(status) if status is not None else None

        if signature is not None and clear_signature:
            raise ValueError(
                "update_inbox accepts either `signature` or `clear_signature=true`, "
                "not both. Send `signature` to set or replace the signature, or "
                "`clear_signature=true` to remove the current one."
            )
        norm_signature = _normalize_signature(signature) if signature is not None else None

        if not norm_name and not norm_meta and norm_status is None and norm_signature is None and not clear_signature:
            raise ValueError(
                "update_inbox requires at least one effective field: `display_name`, "
                "`metadata`, `status`, `signature` or `clear_signature=true`. "
                f"Got display_name={display_name!r}, metadata={metadata!r}, "
                f"status={status!r}, signature={signature!r}, "
                f"clear_signature={clear_signature!r}."
            )

        kwargs: dict = {"inbox_id": config.inbox_id}
        if norm_name is not None:
            kwargs["display_name"] = norm_name
        if norm_meta is not None:
            kwargs["metadata"] = norm_meta
        if norm_status is not None:
            kwargs["status"] = norm_status
        if norm_signature is not None:
            kwargs["signature"] = norm_signature
        elif clear_signature:
            # Explicit null removes the signature. The SDK omits fields
            # left at their sentinel, so passing None is what puts
            # `"signature": null` on the wire.
            kwargs["signature"] = None

        # The pinned AgentMail SDK (2.0.26) exposes ``metadata``,
        # ``status`` and ``signature`` on ``inboxes.update``; the call
        # itself is the source of truth. SDK-level retries are disabled
        # because a PATCH is a mutation with no idempotency key.
        inbox = await client.client.inboxes.update(**kwargs, request_options={"max_retries": 0})
        payload = json.loads(await client.format_response(inbox))
        if not isinstance(payload, dict):
            return json.dumps(payload, indent=2)
        return json.dumps(_project_inbox(payload, client=client, config=config), indent=2)

    @mcp.tool("mail_list_inbox_events")
    @with_agentmail
    @retryable
    async def list_inbox_events(
        ctx: Context,
        client: AgentMailClientWrapper,
        config: ServerConfig,
        limit: int | None = None,
    ) -> str:
        """Fetches recent event logs for the agent's inbox, useful for tracking automated actions like message delivery or receipt."""
        events = await client.client.inboxes.events.list(
            inbox_id=config.inbox_id,
            limit=cap_limit(limit, config.max_results, MAX_RESULTS_CAP),
        )
        return await client.format_response(events)
