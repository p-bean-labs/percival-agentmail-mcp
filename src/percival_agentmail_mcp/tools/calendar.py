"""Calendar read tools (4 tools).

Implements the four read-only operations of the AgentMail Calendar API:

- ``mail_get_calendar`` — the calendar itself (default time zone, event
  count and version);
- ``mail_list_calendar_events`` — the events *stored* on the calendar
  (one item per one-off or recurring event, plus each edited date),
  ordered by most recently updated;
- ``mail_list_calendar_agenda`` — every date in a time window, with
  recurring events expanded and cancelled dates left out, ordered by
  start;
- ``mail_get_calendar_event`` — one event, or one date of a series.

The contract is the one of §2.2 and §4.2 of
``docs/plans/2026-11-23-agentmail-2.0.26-refactor-plan.md``. Reads are
retried (they are safe to repeat) but never mutated.
"""

import json
import re
from datetime import datetime, timedelta

from mcp.server.fastmcp import Context, FastMCP

from percival_agentmail_mcp.client import AgentMailClientWrapper
from percival_agentmail_mcp.config import ServerConfig
from percival_agentmail_mcp.constants import MAX_RESULTS_CAP
from percival_agentmail_mcp.decorators import retryable, with_agentmail
from percival_agentmail_mcp.helpers import cap_limit

# ``consistency`` values accepted by Get Calendar, Get Event and Get
# Agenda. ``eventual`` is the default (the read is served by the region
# closest to the caller and can trail a write by a few seconds);
# ``primary`` reads the latest state. List Events has no primary read.
_CONSISTENCY_VALUES = ("eventual", "primary")

# The provider rejects a window wider than 366 days.
_MAX_WINDOW_DAYS = 366

# Event identifiers: a UUID for a one-off event or for the definition of a
# series, optionally followed by the slot of one date of that series
# (``<uuid>_tYYYYMMDDTHHMMSS`` for a timed date, ``<uuid>_dYYYYMMDD`` for
# an all-day date). Both forms are accepted by Get, Update, Delete and
# Respond.
_UUID_PATTERN = r"[0-9a-fA-F]{8}-?[0-9a-fA-F]{4}-?[0-9a-fA-F]{4}-?[0-9a-fA-F]{4}-?[0-9a-fA-F]{12}"
_EVENT_ID_RE = re.compile(rf"^{_UUID_PATTERN}(?:_t(?P<timed>\d{{8}}T\d{{6}})|_d(?P<allday>\d{{8}}))?$")

# Fields kept from the calendar object. ``Calendar`` is ``extra="allow"``,
# so unknown fields the SDK may carry are dropped instead of leaking.
_CALENDAR_FIELDS = (
    "inbox_id",
    "timezone",
    "event_count",
    "created_at",
    "updated_at",
    "etag",
)

# Fields kept from an event. Everything a caller needs for a later
# conditional write (ids, ``etag``, times and status) is here; the extra
# fields the SDK may carry are dropped.
_EVENT_FIELDS = (
    "event_id",
    "kind",
    "series_id",
    "original_start",
    "original_start_at",
    "is_exception",
    "title",
    "description",
    "location",
    "metadata",
    "status",
    "all_day",
    "start",
    "end",
    "timezone",
    "duration_mode",
    "duration_value",
    "start_at",
    "end_at",
    "recurrence",
    "attendees",
    "attendee_count",
    "response_status",
    "uid",
    "sequence",
    "source",
    "organizer_email",
    "origin_message_id",
    "resource_revision",
    "created_at",
    "updated_at",
    "etag",
)

# Fields kept from the two listings. ``next_page_token`` is the cursor the
# caller feeds back on the next call.
_EVENT_LIST_FIELDS = ("count", "limit", "next_page_token", "events")

# Nested objects are projected too: ``Attendee`` and ``Recurrence`` are
# ``extra="allow"`` in the SDK, so an unknown field of the provider would
# otherwise reach the caller through the event.
_ATTENDEE_FIELDS = ("email", "name", "status", "role", "comment", "responded_at")
_RECURRENCE_FIELDS = ("rule", "exdates", "rdates", "truncate_before")
_RECURRENCE_PERIOD_FIELDS = ("start", "end", "duration")


def _normalize_consistency(value: str | None) -> str | None:
    """Validate the ``consistency`` argument before it reaches the provider."""
    if value is None:
        return None
    normalized = value.strip().lower()
    if normalized not in _CONSISTENCY_VALUES:
        raise ValueError(
            f"consistency must be one of {list(_CONSISTENCY_VALUES)}, got {value!r}. "
            "Use 'primary' to read the latest state right after a write, or "
            "'eventual' (the default) to accept a read that can trail a write "
            "by a few seconds."
        )
    return normalized


def _validate_event_id(event_id: str) -> str:
    """Validate an event identifier before it reaches the provider.

    Two shapes are accepted: the UUID of a one-off event or of a series,
    and the dated id of one date of a series. Rejecting a malformed id
    locally saves a round-trip and gives the caller a precise message.
    """
    candidate = event_id.strip() if isinstance(event_id, str) else ""
    if not candidate:
        raise ValueError(
            "event_id is required and must not be empty. Use the UUID of an "
            "event or series, or the dated id of one date of a series "
            "(<uuid>_tYYYYMMDDTHHMMSS or <uuid>_dYYYYMMDD)."
        )
    match = _EVENT_ID_RE.match(candidate)
    if not match:
        raise ValueError(
            f"event_id {event_id!r} is not a valid event identifier. Expected a "
            "UUID (one-off event or series) optionally followed by the slot of "
            "one date of a series: '<uuid>_tYYYYMMDDTHHMMSS' for a timed date "
            "or '<uuid>_dYYYYMMDD' for an all-day date."
        )
    slot = match.group("timed") or match.group("allday")
    if slot:
        date_part = slot.split("T")[0]
        try:
            datetime.strptime(date_part, "%Y%m%d")
        except ValueError:
            raise ValueError(
                f"event_id {event_id!r} carries an invalid date {date_part!r}. "
                "The slot must be a real calendar date (YYYYMMDD)."
            ) from None
    return candidate


def _parse_instant(value: str, *, field: str) -> datetime:
    """Parse an ISO 8601 instant that carries an explicit UTC offset.

    The ``after`` / ``before`` bounds of the agenda are absolute instants,
    not wall-clock times: a naive value would be ambiguous and the provider
    would have to guess the offset.
    """
    if not isinstance(value, str):
        raise ValueError(f"{field} must be an ISO 8601 instant string, got {type(value).__name__}.")
    text = value.strip()
    if not text:
        raise ValueError(f"{field} must be a non-empty ISO 8601 instant string.")
    if text.endswith(("Z", "z")):
        text = f"{text[:-1]}+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        raise ValueError(
            f"{field} {value!r} is not a valid ISO 8601 instant. Use a value "
            "such as '2026-10-07T00:00:00Z' or '2026-10-07T00:00:00-03:00'."
        ) from None
    if parsed.tzinfo is None:
        raise ValueError(
            f"{field} {value!r} has no UTC offset. The agenda window is defined "
            "by absolute instants, so the value must carry one (for example "
            "'2026-10-07T00:00:00Z' or '2026-10-07T00:00:00-03:00')."
        )
    return parsed


def _validate_window(after: datetime | None, before: datetime | None) -> None:
    """Check the order and the width of the agenda window."""
    if after is None or before is None:
        return
    if after >= before:
        raise ValueError(
            f"'after' must be strictly before 'before' (got after={after.isoformat()}, before={before.isoformat()})."
        )
    if before - after > timedelta(days=_MAX_WINDOW_DAYS):
        raise ValueError(
            f"The window between 'after' and 'before' is {(before - after).days} days; "
            f"the AgentMail provider accepts at most {_MAX_WINDOW_DAYS} days."
        )


def _project_calendar(payload: dict) -> dict:
    """Keep only the documented fields of the calendar object."""
    return {key: payload[key] for key in _CALENDAR_FIELDS if key in payload}


def _project_attendee(payload: dict) -> dict:
    """Keep only the documented fields of an attendee."""
    return {key: payload[key] for key in _ATTENDEE_FIELDS if key in payload}


def _project_recurrence(payload: dict) -> dict:
    """Keep only the documented fields of a stored recurrence."""
    projected = {key: payload[key] for key in _RECURRENCE_FIELDS if key in payload}
    rdates = projected.get("rdates")
    if isinstance(rdates, list):
        # An RDATE is either a wall-clock time or a period.
        projected["rdates"] = [
            {key: item[key] for key in _RECURRENCE_PERIOD_FIELDS if key in item} if isinstance(item, dict) else item
            for item in rdates
        ]
    return projected


def _project_event(payload: dict) -> dict:
    """Keep only the documented fields of an event."""
    projected = {key: payload[key] for key in _EVENT_FIELDS if key in payload}
    attendees = projected.get("attendees")
    if isinstance(attendees, list):
        projected["attendees"] = [_project_attendee(attendee) for attendee in attendees if isinstance(attendee, dict)]
    recurrence = projected.get("recurrence")
    if isinstance(recurrence, dict):
        projected["recurrence"] = _project_recurrence(recurrence)
    return projected


def _project_event_list(payload: dict) -> dict:
    """Keep only the documented fields of a listing and of its events."""
    projected = {key: payload[key] for key in _EVENT_LIST_FIELDS if key in payload}
    events = projected.get("events")
    if isinstance(events, list):
        projected["events"] = [_project_event(event) for event in events if isinstance(event, dict)]
    return projected


def _render(
    payload: dict,
    *,
    client: AgentMailClientWrapper,
    config: ServerConfig,
    redact_inbox: bool,
) -> str:
    """Project, sanitize and fence a Calendar payload.

    The secrets masked here are the API key and — for the payloads that
    nest the inbox's own address (``attendees[].email``,
    ``organizer_email``, ``metadata``) — the address of the configured
    inbox. The calendar object keeps its ``inbox_id``: it is the identity
    of the resource and a field consumed by the callers.

    The provider stores attendee addresses in lower case, so the lower
    case form of the inbox address is masked as well — a configuration
    with an upper case local part would otherwise slip through.
    """
    redact_values = (config.api_key,)
    if redact_inbox:
        inbox = str(config.inbox_id)
        redact_values = (config.api_key, inbox, inbox.lower(), inbox.upper())
    sanitized = client.sanitize_payload(payload, redact_values=redact_values)
    return json.dumps(client.fence_calendar_payload(sanitized), indent=2)


def register(mcp: FastMCP) -> None:
    @mcp.tool("mail_get_calendar")
    @with_agentmail
    @retryable
    async def get_calendar(
        ctx: Context,
        client: AgentMailClientWrapper,
        config: ServerConfig,
        consistency: str | None = None,
    ) -> str:
        """Returns the agent's calendar: its default time zone, how many events it holds and its current version.

        Every inbox has exactly one calendar; it exists from the moment the
        inbox does. The ``etag`` is the version to send in ``If-Match`` for a
        conditional change — treat it as opaque.

        Use ``consistency='primary'`` to read the latest state right after a
        write; the default read can trail a write by a few seconds.

        Requires the ``calendar_read`` API key permission. Calendar is
        available in US production but not yet in EU production, where the
        provider answers HTTP 403.
        """
        norm_consistency = _normalize_consistency(consistency)
        kwargs: dict = {"inbox_id": config.inbox_id}
        if norm_consistency is not None:
            kwargs["consistency"] = norm_consistency

        calendar = await client.client.inboxes.calendar.get(**kwargs)
        payload = json.loads(await client.format_response(calendar))
        if not isinstance(payload, dict):
            return json.dumps(payload, indent=2)
        return _render(_project_calendar(payload), client=client, config=config, redact_inbox=False)

    @mcp.tool("mail_list_calendar_events")
    @with_agentmail
    @retryable
    async def list_calendar_events(
        ctx: Context,
        client: AgentMailClientWrapper,
        config: ServerConfig,
        limit: int | None = None,
        page_token: str | None = None,
    ) -> str:
        """Lists the events *stored* on the agent's calendar, most recently updated first.

        One item per one-off or recurring event, plus one item for each
        individually edited date of a series. Cancelled events are included.
        Use this to see what the agent created or manages; use
        ``mail_list_calendar_agenda`` to see what is on the calendar in a
        time window.

        The listing is paginated: pass the ``next_page_token`` of a
        response as ``page_token`` to read the next page, one page per
        call. ``limit`` defaults to the server's configured maximum (25) and
        is capped at 50.

        This listing has no primary read: it is always served by the region
        that answers the request, so it can trail a write by a few seconds.

        Requires the ``calendar_event_read`` API key permission.
        """
        kwargs: dict = {
            "inbox_id": config.inbox_id,
            "limit": cap_limit(limit, config.max_results, MAX_RESULTS_CAP),
        }
        if page_token:
            kwargs["page_token"] = page_token

        result = await client.client.inboxes.calendar.list_events(**kwargs)
        payload = json.loads(await client.format_response(result))
        if not isinstance(payload, dict):
            return json.dumps(payload, indent=2)
        return _render(_project_event_list(payload), client=client, config=config, redact_inbox=True)

    @mcp.tool("mail_list_calendar_agenda")
    @with_agentmail
    @retryable
    async def list_calendar_agenda(
        ctx: Context,
        client: AgentMailClientWrapper,
        config: ServerConfig,
        after: str | None = None,
        before: str | None = None,
        include_overlapping: bool | None = None,
        consistency: str | None = None,
        limit: int | None = None,
        page_token: str | None = None,
    ) -> str:
        """Lists every date on the agent's calendar within a time window, in start order.

        This is the "what is on the calendar" view: one-off events plus the
        dates of recurring events expanded, with cancelled dates left out.
        Agenda items omit ``description``, ``metadata`` and ``attendees`` —
        read the event by id for the full object. An item the inbox is
        invited to keeps ``response_status``, where ``needs_action`` marks an
        invitation waiting for a reply.

        ``after`` and ``before`` are absolute instants and must carry an
        explicit UTC offset (for example ``2026-10-07T00:00:00Z``). The
        window is at most 366 days and ``after`` must be strictly before
        ``before``. Both are optional: the provider defaults to now through
        90 days from now.

        ``include_overlapping`` controls whether events already running at
        ``after`` are included; the provider includes them by default, so
        pass ``False`` to exclude them.

        The agenda is paginated: pass the ``next_page_token`` of a response
        as ``page_token`` to read the next page, one page per call.
        ``limit`` defaults to the server's configured maximum (25) and is
        capped at 50.

        Use ``consistency='primary'`` to read the latest state right after a
        write.

        Requires the ``calendar_event_read`` API key permission.
        """
        norm_consistency = _normalize_consistency(consistency)
        after_instant = _parse_instant(after, field="after") if after is not None else None
        before_instant = _parse_instant(before, field="before") if before is not None else None
        _validate_window(after_instant, before_instant)

        kwargs: dict = {
            "inbox_id": config.inbox_id,
            "limit": cap_limit(limit, config.max_results, MAX_RESULTS_CAP),
        }
        if norm_consistency is not None:
            kwargs["consistency"] = norm_consistency
        if after_instant is not None:
            kwargs["after"] = after_instant
        if before_instant is not None:
            kwargs["before"] = before_instant
        if include_overlapping is not None:
            kwargs["include_overlapping"] = include_overlapping
        if page_token:
            kwargs["page_token"] = page_token

        result = await client.client.inboxes.calendar.get_agenda(**kwargs)
        payload = json.loads(await client.format_response(result))
        if not isinstance(payload, dict):
            return json.dumps(payload, indent=2)
        return _render(_project_event_list(payload), client=client, config=config, redact_inbox=True)

    @mcp.tool("mail_get_calendar_event")
    @with_agentmail
    @retryable
    async def get_calendar_event(
        ctx: Context,
        client: AgentMailClientWrapper,
        config: ServerConfig,
        event_id: str,
        consistency: str | None = None,
    ) -> str:
        """Reads one event, or one date of a recurring event, by its identifier.

        ``event_id`` is the UUID of a one-off event or of a series, or the
        dated id of one date of a series (``<uuid>_tYYYYMMDDTHHMMSS`` for a
        timed date, ``<uuid>_dYYYYMMDD`` for an all-day date). A dated id
        returns that date as it currently stands, including any edit made to
        it individually.

        The ``etag`` in the response is the version to send in ``If-Match``
        for a conditional change — treat it as opaque.

        Use ``consistency='primary'`` to read the latest state right after a
        write; the default read can trail a write by a few seconds.

        Requires the ``calendar_event_read`` API key permission.
        """
        norm_event_id = _validate_event_id(event_id)
        norm_consistency = _normalize_consistency(consistency)

        kwargs: dict = {
            "inbox_id": config.inbox_id,
            "event_id": norm_event_id,
        }
        if norm_consistency is not None:
            kwargs["consistency"] = norm_consistency

        result = await client.client.inboxes.calendar.get_event(**kwargs)
        payload = json.loads(await client.format_response(result))
        if not isinstance(payload, dict):
            return json.dumps(payload, indent=2)
        return _render(_project_event(payload), client=client, config=config, redact_inbox=True)
