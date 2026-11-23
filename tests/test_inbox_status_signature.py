"""Tests for inbox status and signature handling (Fase 2 of the refactor plan).

The provider contract (``docs/plans/2026-11-23-agentmail-2.0.26-refactor-plan.md``
§2.1 and §4.1) adds three optional inputs to ``mail_update_inbox``:

- ``status`` — ``active`` / ``deactivated``;
- ``signature`` — ``{"text": ..., "html": ...}`` (text required, html optional);
- ``clear_signature`` — removes the signature by sending ``{"signature": null}``.

These tests drive the **real** SDK (2.0.26, pinned in ``uv.lock``) against a
simulated HTTP endpoint, so the assertions describe the JSON that actually
reaches the wire — not the kwargs we happen to pass.
"""

import json
from collections.abc import Awaitable, Callable

import pytest
import respx
from mcp.server.fastmcp import FastMCP

from percival_agentmail_mcp.client import AgentMailClientWrapper
from percival_agentmail_mcp.config import ServerConfig
from percival_agentmail_mcp.lifespan import LifespanContext
from percival_agentmail_mcp.tools import register_tools
from tests.conftest import _FakeMCPContext

API_KEY = "am_test_12345678"
INBOX_ID = "agent@agentmail.to"

# A complete, provider-shaped inbox. ``Inbox`` requires ``pod_id``,
# ``inbox_id``, ``email``, ``created_at`` and ``updated_at``.
INBOX_PAYLOAD = {
    "pod_id": "pod_1",
    "inbox_id": INBOX_ID,
    "email": INBOX_ID,
    "display_name": "Test Agent",
    "created_at": "2026-01-01T00:00:00Z",
    "updated_at": "2026-01-02T00:00:00Z",
}


def _make_context() -> _FakeMCPContext:
    """Lifespan context with a real wrapper (real underlying SDK)."""
    wrapper = AgentMailClientWrapper(api_key=API_KEY)
    config = ServerConfig(api_key=API_KEY, inbox_id=INBOX_ID)
    return _FakeMCPContext(LifespanContext(client=wrapper, config=config))


def _tool_fn(name: str) -> Callable[..., Awaitable[str]]:
    """Return the handler of ``name`` from a real FastMCP server."""
    server = FastMCP("test-inbox-status-signature")
    register_tools(server)
    return server._tool_manager._tools[name].fn


def _inbox_route(rmock: respx.MockRouter, payload: dict | None = None) -> respx.Route:
    return rmock.patch(url__regex=r"/v0/inboxes/[^/]+$").respond(200, json=payload or INBOX_PAYLOAD)


# ---------------------------------------------------------------------------
# Status transitions
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_deactivation_patches_only_status() -> None:
    """``status='deactivated'`` sends exactly that field."""
    ctx = _make_context()

    with respx.mock(base_url="https://api.agentmail.to") as rmock:
        route = _inbox_route(rmock)
        await _tool_fn("mail_update_inbox")(ctx, status="deactivated")

        assert route.call_count == 1
        body = json.loads(route.calls[0].request.content.decode())
        assert body == {"status": "deactivated"}


@pytest.mark.asyncio
async def test_reactivation_patches_only_status() -> None:
    """``status='active'`` reactivates the inbox."""
    ctx = _make_context()

    with respx.mock(base_url="https://api.agentmail.to") as rmock:
        route = _inbox_route(rmock)
        await _tool_fn("mail_update_inbox")(ctx, status="active")

        body = json.loads(route.calls[0].request.content.decode())
        assert body == {"status": "active"}


@pytest.mark.asyncio
async def test_status_travels_with_other_fields() -> None:
    """Status is additive: it may travel with ``display_name``."""
    ctx = _make_context()

    with respx.mock(base_url="https://api.agentmail.to") as rmock:
        route = _inbox_route(rmock)
        await _tool_fn("mail_update_inbox")(ctx, display_name="New Name", status="deactivated")

        body = json.loads(route.calls[0].request.content.decode())
        assert body == {"display_name": "New Name", "status": "deactivated"}


@pytest.mark.asyncio
async def test_invalid_status_is_rejected_without_http_call() -> None:
    """An unknown status is refused locally — no round-trip is paid."""
    ctx = _make_context()

    with respx.mock(base_url="https://api.agentmail.to", assert_all_called=False) as rmock:
        route = _inbox_route(rmock)
        result = await _tool_fn("mail_update_inbox")(ctx, status="paused")

        assert route.call_count == 0

    parsed = json.loads(result)
    assert parsed["status"] == "error"
    assert "status" in parsed["message"]
    assert "deactivated" in parsed["message"]


# ---------------------------------------------------------------------------
# Signature: set, preserve, clear
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_signature_is_patched_with_text_and_html() -> None:
    """Setting a signature sends both parts."""
    ctx = _make_context()

    with respx.mock(base_url="https://api.agentmail.to") as rmock:
        route = _inbox_route(rmock)
        await _tool_fn("mail_update_inbox")(ctx, signature={"text": "Regards, Agent", "html": "<p>Regards</p>"})

        body = json.loads(route.calls[0].request.content.decode())
        assert body == {"signature": {"text": "Regards, Agent", "html": "<p>Regards</p>"}}


@pytest.mark.asyncio
async def test_signature_text_only_is_patched() -> None:
    """``html`` is optional."""
    ctx = _make_context()

    with respx.mock(base_url="https://api.agentmail.to") as rmock:
        route = _inbox_route(rmock)
        await _tool_fn("mail_update_inbox")(ctx, signature={"text": "Regards, Agent"})

        body = json.loads(route.calls[0].request.content.decode())
        assert body == {"signature": {"text": "Regards, Agent"}}


@pytest.mark.asyncio
async def test_omitted_signature_preserves_the_current_one() -> None:
    """No signature argument means no ``signature`` key on the wire."""
    ctx = _make_context()

    with respx.mock(base_url="https://api.agentmail.to") as rmock:
        route = _inbox_route(rmock)
        await _tool_fn("mail_update_inbox")(ctx, display_name="New Name")

        body = json.loads(route.calls[0].request.content.decode())
        assert "signature" not in body


@pytest.mark.asyncio
async def test_clear_signature_sends_null_only() -> None:
    """``clear_signature=true`` alone sends exactly ``{"signature": null}``."""
    ctx = _make_context()

    with respx.mock(base_url="https://api.agentmail.to") as rmock:
        route = _inbox_route(rmock)
        await _tool_fn("mail_update_inbox")(ctx, clear_signature=True)

        assert route.call_count == 1
        body = json.loads(route.calls[0].request.content.decode())
        assert body == {"signature": None}


@pytest.mark.asyncio
async def test_clear_signature_travels_with_other_fields() -> None:
    """Clearing the signature may travel with another update."""
    ctx = _make_context()

    with respx.mock(base_url="https://api.agentmail.to") as rmock:
        route = _inbox_route(rmock)
        await _tool_fn("mail_update_inbox")(ctx, display_name="New Name", clear_signature=True)

        body = json.loads(route.calls[0].request.content.decode())
        assert body == {"display_name": "New Name", "signature": None}


@pytest.mark.asyncio
async def test_signature_and_clear_signature_are_mutually_exclusive() -> None:
    """Setting and clearing at the same time is refused locally."""
    ctx = _make_context()

    with respx.mock(base_url="https://api.agentmail.to", assert_all_called=False) as rmock:
        route = _inbox_route(rmock)
        result = await _tool_fn("mail_update_inbox")(ctx, signature={"text": "Hi"}, clear_signature=True)

        assert route.call_count == 0

    parsed = json.loads(result)
    assert parsed["status"] == "error"
    assert "clear_signature" in parsed["message"]


@pytest.mark.asyncio
async def test_signature_requires_text() -> None:
    """``text`` is mandatory on the provider contract."""
    ctx = _make_context()

    with respx.mock(base_url="https://api.agentmail.to", assert_all_called=False) as rmock:
        route = _inbox_route(rmock)
        result = await _tool_fn("mail_update_inbox")(ctx, signature={"html": "<p>Hi</p>"})

        assert route.call_count == 0

    parsed = json.loads(result)
    assert parsed["status"] == "error"
    assert "text" in parsed["message"]


@pytest.mark.asyncio
async def test_signature_text_over_the_limit_is_rejected() -> None:
    """``text`` is capped at 1.000 characters (§2.1)."""
    ctx = _make_context()

    with respx.mock(base_url="https://api.agentmail.to", assert_all_called=False) as rmock:
        route = _inbox_route(rmock)
        result = await _tool_fn("mail_update_inbox")(ctx, signature={"text": "x" * 1001})

        assert route.call_count == 0

    parsed = json.loads(result)
    assert parsed["status"] == "error"
    assert "1000" in parsed["message"]


@pytest.mark.asyncio
async def test_signature_html_over_the_limit_is_rejected() -> None:
    """``html`` is capped at 4.000 characters (§2.1)."""
    ctx = _make_context()

    with respx.mock(base_url="https://api.agentmail.to", assert_all_called=False) as rmock:
        route = _inbox_route(rmock)
        result = await _tool_fn("mail_update_inbox")(ctx, signature={"text": "Hi", "html": "x" * 4001})

        assert route.call_count == 0

    parsed = json.loads(result)
    assert parsed["status"] == "error"
    assert "4000" in parsed["message"]


@pytest.mark.asyncio
async def test_update_without_effective_fields_is_rejected() -> None:
    """An update with no effective field is refused before the HTTP call."""
    ctx = _make_context()

    with respx.mock(base_url="https://api.agentmail.to", assert_all_called=False) as rmock:
        route = _inbox_route(rmock)
        result = await _tool_fn("mail_update_inbox")(ctx)

        assert route.call_count == 0

    parsed = json.loads(result)
    assert parsed["status"] == "error"
    for field in ("display_name", "metadata", "status", "signature", "clear_signature"):
        assert field in parsed["message"]


# ---------------------------------------------------------------------------
# Retry behaviour of the PATCH
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_patch_is_attempted_once_on_transient_failure() -> None:
    """A failing PATCH must not be retried by the SDK.

    The PATCH is a mutation without an idempotency key, so the SDK-level
    retries are disabled (``request_options={"max_retries": 0}``).
    """
    ctx = _make_context()

    with respx.mock(base_url="https://api.agentmail.to") as rmock:
        route = rmock.patch(url__regex=r"/v0/inboxes/[^/]+$").respond(500, json={"message": "synthetic failure"})
        result = await _tool_fn("mail_update_inbox")(ctx, status="deactivated")

        assert route.call_count == 1

    parsed = json.loads(result)
    assert parsed["status"] == "error"
    assert parsed["code"] == 500


# ---------------------------------------------------------------------------
# Projections
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_get_inbox_info_reports_deactivated_status() -> None:
    """``mail_get_inbox_info`` tells whether the inbox is active."""
    ctx = _make_context()
    payload = dict(INBOX_PAYLOAD, status="deactivated")

    with respx.mock(base_url="https://api.agentmail.to") as rmock:
        rmock.get(url__regex=r"/v0/inboxes/[^/]+$").respond(200, json=payload)
        result = await _tool_fn("mail_get_inbox_info")(ctx)

    parsed = json.loads(result)
    assert parsed["status"] == "deactivated"
    # The projection stays restricted: no identifiers, no arbitrary metadata.
    assert set(parsed) == {"display_name", "created_at", "updated_at", "status"}


@pytest.mark.asyncio
async def test_get_inbox_info_defaults_to_active_when_status_is_absent() -> None:
    """The provider omits ``status`` for active inboxes."""
    ctx = _make_context()

    with respx.mock(base_url="https://api.agentmail.to") as rmock:
        rmock.get(url__regex=r"/v0/inboxes/[^/]+$").respond(200, json=INBOX_PAYLOAD)
        result = await _tool_fn("mail_get_inbox_info")(ctx)

    parsed = json.loads(result)
    assert parsed["status"] == "active"


@pytest.mark.asyncio
async def test_patch_response_is_projected_and_drops_unknown_extras() -> None:
    """The PATCH response keeps the documented fields and drops the rest."""
    ctx = _make_context()
    payload = dict(
        INBOX_PAYLOAD,
        status="deactivated",
        signature={"text": "Regards", "html": "<p>Regards</p>"},
        unexpected_extra="should not be returned",
    )

    with respx.mock(base_url="https://api.agentmail.to") as rmock:
        _inbox_route(rmock, payload)
        result = await _tool_fn("mail_update_inbox")(ctx, status="deactivated")

    parsed = json.loads(result)
    assert parsed["status"] == "deactivated"
    assert parsed["signature"] == {"text": "Regards", "html": "<p>Regards</p>"}
    assert parsed["inbox_id"] == INBOX_ID
    assert "unexpected_extra" not in parsed


@pytest.mark.asyncio
async def test_patch_response_masks_secrets_in_nested_structures() -> None:
    """The API key echoed back inside ``metadata`` is masked."""
    ctx = _make_context()
    payload = dict(
        INBOX_PAYLOAD,
        metadata={"token": API_KEY, "team": "ops"},
        signature={"text": f"sent with {API_KEY}"},
    )

    with respx.mock(base_url="https://api.agentmail.to") as rmock:
        _inbox_route(rmock, payload)
        result = await _tool_fn("mail_update_inbox")(ctx, display_name="New Name")

    assert API_KEY not in result
    parsed = json.loads(result)
    assert parsed["metadata"]["token"] == "[redacted]"
    assert parsed["metadata"]["team"] == "ops"
    # The signature body is a nested structure too.
    assert parsed["signature"]["text"] == "sent with [redacted]"


# ---------------------------------------------------------------------------
# 403 inbox_deactivated on the send path
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_send_against_deactivated_inbox_returns_local_guidance() -> None:
    """A 403 ``inbox_deactivated`` explains how to fix it.

    The MCP envelope keeps the HTTP code; the message gains the local
    guidance pointing at ``mail_update_inbox(status='active')``.
    """
    ctx = _make_context()

    with respx.mock(base_url="https://api.agentmail.to") as rmock:
        route = rmock.post(url__regex=r"/v0/inboxes/[^/]+/messages/send$").respond(
            403,
            json={
                "name": "inbox_deactivated",
                "code": "inbox_deactivated",
                "message": "The inbox is deactivated.",
            },
        )
        result = await _tool_fn("mail_send_email")(
            ctx,
            to=["someone@example.com"],
            subject="Hello",
            text="Body",
        )

        assert route.call_count == 1

    parsed = json.loads(result)
    assert parsed["status"] == "error"
    assert parsed["code"] == 403
    assert parsed["tool"] == "send_email"
    assert "deactivated" in parsed["message"]
    assert "mail_update_inbox" in parsed["message"]


# ---------------------------------------------------------------------------
# Full MCP transport path (schema validation included)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_status_update_through_the_mcp_transport() -> None:
    """The new inputs survive the public schema and reach the wire."""
    ctx = _make_context()
    server = FastMCP("test-inbox-transport")
    register_tools(server)

    with respx.mock(base_url="https://api.agentmail.to") as rmock:
        route = _inbox_route(rmock)
        await server._tool_manager.call_tool(
            "mail_update_inbox",
            {"status": "deactivated", "signature": {"text": "Regards"}},
            context=ctx,
        )

        body = json.loads(route.calls[0].request.content.decode())
        assert body == {"status": "deactivated", "signature": {"text": "Regards"}}


@pytest.mark.asyncio
async def test_clear_signature_through_the_mcp_transport() -> None:
    """``clear_signature`` is exposed as a boolean on the public schema."""
    ctx = _make_context()
    server = FastMCP("test-inbox-transport-clear")
    register_tools(server)

    with respx.mock(base_url="https://api.agentmail.to") as rmock:
        route = _inbox_route(rmock)
        await server._tool_manager.call_tool(
            "mail_update_inbox",
            {"clear_signature": True},
            context=ctx,
        )

        body = json.loads(route.calls[0].request.content.decode())
        assert body == {"signature": None}
