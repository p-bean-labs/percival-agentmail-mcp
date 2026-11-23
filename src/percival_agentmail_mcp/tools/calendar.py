"""Calendar tools (8 tools).

Implements the four read-only operations and the four mutations of the
AgentMail Calendar API:

- ``mail_get_calendar`` — the calendar itself (default time zone, event
  count and version);
- ``mail_list_calendar_events`` — the events *stored* on the calendar
  (one item per one-off or recurring event, plus each edited date),
  ordered by most recently updated;
- ``mail_list_calendar_agenda`` — every date in a time window, with
  recurring events expanded and cancelled dates left out, ordered by
  start;
- ``mail_get_calendar_event`` — one event, or one date of a series;
- ``mail_create_calendar_event`` — creates a one-off or recurring event;
- ``mail_update_calendar_event`` — changes the fields the caller asked for;
- ``mail_delete_calendar_event`` — deletes an event or series, or cancels
  one date of a series;
- ``mail_respond_to_calendar_event`` — accepts, declines or tentatively
  accepts an invitation the inbox received.

The contract is the one of §2.2 and §4.2 of
``docs/plans/2026-11-23-agentmail-2.0.26-refactor-plan.md``.

Reads are retried (they are safe to repeat). Mutations are never retried:
the tool itself does not use ``@retryable`` and every SDK call carries
``request_options={"max_retries": 0}``, so a mutation reaches the
provider exactly once. Emailing attendees is opt-in on every mutation.
"""

import json
import re
from datetime import datetime, timedelta
from enum import Enum
from functools import lru_cache
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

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

# Wall-clock times of an event: a date for an all-day event, a date and a
# time for a timed one. The provider decides which one applies from
# ``all_day``; the two are never mixed inside one event.
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_DATETIME_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}$")

# IANA time zone names, as accepted by the provider: ``UTC``,
# ``America/Sao_Paulo``, ``America/Argentina/Buenos_Aires``, ``Etc/GMT+5``.
_IANA_TIMEZONE_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_+-]*(?:/[A-Za-z0-9_+-]+)*$")

# Statuses and modes the provider accepts on a write.
_EVENT_STATUSES = ("confirmed", "tentative", "cancelled")
_DURATION_MODES = ("exact", "nominal")
_RESPOND_STATUSES = ("accepted", "declined", "tentative")
_ATTENDEE_ROLES = ("required", "optional")
_ATTENDEE_STATUSES = ("needs_action", "accepted", "declined", "tentative")

# Limits enforced by the provider on a write (see the "Limits" table of
# https://docs.agentmail.to/calendar-reference).
_TITLE_MAX = 1000
_LOCATION_MAX = 1024
_DESCRIPTION_MAX_BYTES = 65536
_METADATA_MAX_BYTES = 16384
_ATTENDEES_MAX = 100
_ATTENDEE_NAME_MAX = 256
_COMMENT_MAX_BYTES = 4096
_IDEMPOTENCY_KEY_MAX = 128

# The provider accepts at most 128 KB of JSON for an event.
_MAX_REQUEST_BODY_BYTES = 128 * 1024

# The provider accepts years from 1900 to 9999.
_MIN_YEAR = 1900
_MAX_YEAR = 9999

# An idempotency key is 1 to 128 *visible* ASCII characters: no space and
# no control character.
_IDEMPOTENCY_KEY_RE = re.compile(r"^[\x21-\x7e]{1,128}$")

# A comment may not carry control characters other than tab, line feed and
# carriage return.
_CONTROL_CHAR_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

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

# Fields kept from the envelope of a mutation. A create, an update and a
# response carry the stored ``event`` and an ``operation_id``; a delete
# carries a ``deletion_id`` when the whole event goes away, or the
# cancelled date as ``event`` when only one date of a series is
# cancelled.
_MUTATION_FIELDS = ("event", "operation_id", "deletion_id")

# Nested objects are projected too: ``Attendee`` and ``Recurrence`` are
# ``extra="allow"`` in the SDK, so an unknown field of the provider would
# otherwise reach the caller through the event.
_ATTENDEE_FIELDS = ("email", "name", "status", "role", "comment", "responded_at")
_RECURRENCE_FIELDS = ("rule", "exdates", "rdates", "truncate_before")
_RECURRENCE_PERIOD_FIELDS = ("start", "end", "duration")


class _Omitted(Enum):
    """Sentinel for an argument the caller did not send.

    FastMCP fills every declared parameter before the tool runs, so
    ``None`` cannot tell "leave this field alone" from "send null to
    clear it". The clearable fields of the update tool therefore default
    to this sentinel: an omitted argument arrives as ``OMITTED`` and an
    explicit ``null`` arrives as ``None``.

    The member's value is ``None``, so the generated JSON schema shows the
    natural ``"default": null`` and pydantic emits no warning.
    """

    OMITTED = None


OMITTED = _Omitted.OMITTED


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


def _is_dated_event_id(event_id: str) -> bool:
    """Tell whether an identifier points at one date of a series.

    A plain UUID addresses the event itself (a one-off event or the
    definition of a series). The dated forms address a single date, and
    the provider refuses ``all_day``, ``timezone`` and ``recurrence`` on
    them.
    """
    match = _EVENT_ID_RE.match(event_id)
    return bool(match and (match.group("timed") or match.group("allday")))


def _parse_wall_time(value: str, *, field: str) -> tuple[str, str, datetime]:
    """Check a wall-clock time of an event and return it.

    ``start`` and ``end`` are local times in the event's time zone, not
    instants: ``YYYY-MM-DDTHH:MM:SS`` for a timed event and ``YYYY-MM-DD``
    for an all-day one. The returned kind is ``"datetime"`` or ``"date"``.
    """
    text = value.strip() if isinstance(value, str) else ""
    if not text:
        raise ValueError(
            f"{field} must be a non-empty wall-clock time. Use 'YYYY-MM-DDTHH:MM:SS' for a timed "
            "event or 'YYYY-MM-DD' for an all-day one."
        )
    if _DATETIME_RE.match(text):
        kind, fmt = "datetime", "%Y-%m-%dT%H:%M:%S"
    elif _DATE_RE.match(text):
        kind, fmt = "date", "%Y-%m-%d"
    else:
        raise ValueError(
            f"{field} {value!r} is not a wall-clock time. Use 'YYYY-MM-DDTHH:MM:SS' for a timed "
            "event or 'YYYY-MM-DD' for an all-day one."
        )
    try:
        parsed = datetime.strptime(text, fmt)
    except ValueError:
        raise ValueError(f"{field} {value!r} is not a real calendar date and time.") from None
    if not _MIN_YEAR <= parsed.year <= _MAX_YEAR:
        raise ValueError(
            f"{field} {value!r} is in the year {parsed.year}; the provider accepts years from "
            f"{_MIN_YEAR} to {_MAX_YEAR}."
        )
    return text, kind, parsed


def _validate_time_pair(start: str | None, end: str | None, *, all_day: bool | None) -> None:
    """Check the format and the order of the ``start`` / ``end`` pair.

    The pair is only checked when both ends are known: a dated event id
    accepts ``end`` alone, and the order of that end against the stored
    start is a rule of the saved event, which is left to the provider.
    """
    start_parsed = _parse_wall_time(start, field="start") if start is not None else None
    end_parsed = _parse_wall_time(end, field="end") if end is not None else None
    if start_parsed is None or end_parsed is None:
        return

    if start_parsed[1] != end_parsed[1]:
        raise ValueError(
            f"start and end must use the same format: start is {start_parsed[1]} and end is "
            f"{end_parsed[1]}. Use 'YYYY-MM-DDTHH:MM:SS' for a timed event or 'YYYY-MM-DD' for "
            "an all-day one."
        )
    if all_day is True and start_parsed[1] != "date":
        raise ValueError(
            f"start and end must be plain dates ('YYYY-MM-DD') for an all-day event, got start={start!r} "
            f"and end={end!r}."
        )
    if all_day is False and start_parsed[1] != "datetime":
        raise ValueError(
            f"start and end must carry a time ('YYYY-MM-DDTHH:MM:SS') for a timed event, got start={start!r} "
            f"and end={end!r}. Send all_day=true for an event that lasts whole days."
        )
    if start_parsed[1] == "date":
        # The end of an all-day event is its last day, inclusive: an
        # all-day event may start and end on the same date.
        if end_parsed[2] < start_parsed[2]:
            raise ValueError(f"end ({end!r}) must not be before start ({start!r}).")
    elif end_parsed[2] <= start_parsed[2]:
        raise ValueError(f"end ({end!r}) must be after start ({start!r}) for a timed event.")


def _validate_title(value: str) -> str:
    """Check the title of an event against the provider's limits."""
    if not isinstance(value, str):
        raise ValueError(f"title must be a string, got {type(value).__name__}.")
    trimmed = value.strip()
    if not trimmed:
        raise ValueError(f"title must not be empty; the provider accepts 1 to {_TITLE_MAX} characters.")
    if len(trimmed) > _TITLE_MAX:
        raise ValueError(f"title is {len(trimmed)} characters; the provider accepts at most {_TITLE_MAX}.")
    return trimmed


def _validate_description(value: str | None) -> str | None:
    """Check the size of a description, in UTF-8 bytes."""
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError(f"description must be a string, got {type(value).__name__}.")
    size = len(value.encode("utf-8"))
    if size > _DESCRIPTION_MAX_BYTES:
        raise ValueError(f"description is {size} UTF-8 bytes; the provider accepts at most {_DESCRIPTION_MAX_BYTES}.")
    return value


def _validate_location(value: str | None) -> str | None:
    """Check the size of a location."""
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError(f"location must be a string, got {type(value).__name__}.")
    if len(value) > _LOCATION_MAX:
        raise ValueError(f"location is {len(value)} characters; the provider accepts at most {_LOCATION_MAX}.")
    return value


def _validate_metadata(value: dict | None) -> dict | None:
    """Check the size of the metadata, as the JSON that reaches the wire."""
    if value is None:
        return None
    if not isinstance(value, dict):
        raise ValueError(
            f"metadata must be a JSON object (dict), got {type(value).__name__}: {value!r}. Use the "
            "other fields for human-readable labels."
        )
    size = len(json.dumps(value, ensure_ascii=False).encode("utf-8"))
    if size > _METADATA_MAX_BYTES:
        raise ValueError(f"metadata is {size} bytes as JSON; the provider accepts at most {_METADATA_MAX_BYTES}.")
    return value


@lru_cache(maxsize=1)
def _timezone_database_available() -> bool:
    """Tell whether this runtime can resolve IANA time zone names.

    The container image carries the IANA database; when it is missing,
    the time zone is not validated locally and the provider decides. A
    missing database must not turn every valid time zone into a local
    error.
    """
    try:
        ZoneInfo("UTC")
    except Exception:
        return False
    return True


def _validate_timezone(value: str | None) -> str | None:
    """Check an explicit IANA time zone name."""
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError(f"timezone must be a string, got {type(value).__name__}.")
    text = value.strip()
    if not text:
        raise ValueError("timezone must not be empty. Use an IANA name such as 'America/Sao_Paulo'.")
    if not _IANA_TIMEZONE_RE.match(text):
        raise ValueError(
            f"timezone {value!r} is not an IANA time zone name. Use a name such as "
            "'America/Sao_Paulo', 'Europe/Berlin' or 'UTC'."
        )
    if _timezone_database_available():
        try:
            ZoneInfo(text)
        except ZoneInfoNotFoundError:
            raise ValueError(
                f"timezone {value!r} is not a known IANA time zone. Use a name from the IANA "
                "database, such as 'America/Sao_Paulo'."
            ) from None
    return text


def _validate_event_status(value: str | None) -> str | None:
    """Check the status of an event."""
    if value is None:
        return None
    normalized = value.strip().lower()
    if normalized not in _EVENT_STATUSES:
        raise ValueError(
            f"status must be one of {list(_EVENT_STATUSES)}, got {value!r}. Use 'cancelled' to keep "
            "an event on the calendar without deleting it."
        )
    return normalized


def _validate_duration_mode(value: str | None) -> str | None:
    """Check the duration mode of a timed event."""
    if value is None:
        return None
    normalized = value.strip().lower()
    if normalized not in _DURATION_MODES:
        raise ValueError(f"duration_mode must be one of {list(_DURATION_MODES)}, got {value!r}.")
    return normalized


def _validate_response_status(value: str) -> str:
    """Check the answer given to an invitation."""
    normalized = value.strip().lower()
    if normalized not in _RESPOND_STATUSES:
        raise ValueError(
            f"status must be one of {list(_RESPOND_STATUSES)}, got {value!r}. The provider accepts "
            "only 'accepted', 'declined' or 'tentative'."
        )
    return normalized


def _validate_recurrence(value: dict | None) -> dict | None:
    """Check the shape of a recurrence.

    The rule itself is interpreted by the provider: only its presence and
    the shape of the list around it are checked here. Any other key the
    caller sends travels to the provider untouched — the interpretation
    of the recurrence is left to the API (§4.2).
    """
    if value is None:
        return None
    if not isinstance(value, dict):
        raise ValueError(f"recurrence must be a JSON object with a 'rule' key, got {type(value).__name__}: {value!r}.")
    rule = value.get("rule")
    if not isinstance(rule, str) or not rule.strip():
        raise ValueError(
            "recurrence requires a non-empty 'rule' — an RFC 5545 RRULE body such as 'FREQ=WEEKLY;BYDAY=MO,WE,FR'."
        )
    normalized: dict = dict(value)
    normalized["rule"] = rule.strip()
    for key in ("exdates", "rdates"):
        items = value.get(key)
        if items is None:
            continue
        if not isinstance(items, list):
            raise ValueError(f"recurrence.{key} must be a list, got {type(items).__name__}.")
    return normalized


def _validate_attendees(value: list[dict] | None) -> list[dict] | None:
    """Check the attendee list of an event.

    The documented fields are checked here; any other key the caller
    sends travels to the provider untouched, so the provider is the one
    that decides what it accepts (§4.2).
    """
    if value is None:
        return None
    if not isinstance(value, list):
        raise ValueError(f"attendees must be a list of objects, got {type(value).__name__}.")
    if len(value) > _ATTENDEES_MAX:
        raise ValueError(f"attendees has {len(value)} entries; the provider accepts at most {_ATTENDEES_MAX}.")

    normalized: list[dict] = []
    for index, attendee in enumerate(value):
        if not isinstance(attendee, dict):
            raise ValueError(f"attendees[{index}] must be an object with an 'email' key.")
        email = attendee.get("email")
        if not isinstance(email, str) or not email.strip():
            raise ValueError(f"attendees[{index}] requires a non-empty 'email' address.")
        item: dict = dict(attendee)
        item["email"] = email.strip()

        name = attendee.get("name")
        if name is not None:
            if not isinstance(name, str):
                raise ValueError(f"attendees[{index}]['name'] must be a string.")
            if len(name) > _ATTENDEE_NAME_MAX:
                raise ValueError(
                    f"attendees[{index}]['name'] is {len(name)} characters; the provider accepts at most "
                    f"{_ATTENDEE_NAME_MAX}."
                )
            item["name"] = name

        role = attendee.get("role")
        if role is not None:
            if role not in _ATTENDEE_ROLES:
                raise ValueError(f"attendees[{index}]['role'] must be one of {list(_ATTENDEE_ROLES)}, got {role!r}.")
            item["role"] = role

        status = attendee.get("status")
        if status is not None:
            if status not in _ATTENDEE_STATUSES:
                raise ValueError(
                    f"attendees[{index}]['status'] must be one of {list(_ATTENDEE_STATUSES)}, got {status!r}."
                )
            item["status"] = status

        comment = attendee.get("comment")
        if comment is not None:
            _validate_comment(comment)
            item["comment"] = comment

        normalized.append(item)
    return normalized


def _validate_comment(value: str | None) -> str | None:
    """Check the comment that accompanies an answer to an invitation."""
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError(f"comment must be a string, got {type(value).__name__}.")
    size = len(value.encode("utf-8"))
    if size > _COMMENT_MAX_BYTES:
        raise ValueError(f"comment is {size} UTF-8 bytes; the provider accepts at most {_COMMENT_MAX_BYTES}.")
    if _CONTROL_CHAR_RE.search(value):
        raise ValueError("comment must not contain control characters other than tab, line feed and carriage return.")
    return value


def _validate_idempotency_key(value: str | None) -> str | None:
    """Check the idempotency key of a delete."""
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError(f"idempotency_key must be a string, got {type(value).__name__}.")
    if not _IDEMPOTENCY_KEY_RE.match(value):
        raise ValueError(
            f"idempotency_key must be 1 to {_IDEMPOTENCY_KEY_MAX} visible ASCII characters — no space "
            "and no control character."
        )
    return value


def _validate_client_id(value: str | None) -> str | None:
    """Check the idempotency key of a create."""
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError(f"client_id must be a string, got {type(value).__name__}.")
    text = value.strip()
    if not text:
        raise ValueError("client_id must not be empty when it is given.")
    return text


def _validate_if_match(value: str | None) -> str | None:
    """Check the opaque version token of a conditional write."""
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError(f"if_match must be a string, got {type(value).__name__}.")
    text = value.strip()
    if not text:
        raise ValueError("if_match must not be empty when it is given.")
    return text


def _check_request_body(fields: dict) -> None:
    """Refuse a payload the provider would reject as too large.

    The provider accepts at most 128 KB of JSON for an event. The free
    text fields — the description, the metadata and the comment of each
    attendee — can reach that limit together, so the size of the body
    that would be sent is checked before the round-trip.
    """
    size = len(json.dumps(fields, ensure_ascii=False).encode("utf-8"))
    if size > _MAX_REQUEST_BODY_BYTES:
        raise ValueError(
            f"The request body is {size} bytes as JSON; the provider accepts at most "
            f"{_MAX_REQUEST_BODY_BYTES} bytes (128 KB) for an event. Reduce the description, the "
            "metadata or the comments of the attendees."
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


def _render_mutation(
    payload: dict,
    *,
    client: AgentMailClientWrapper,
    config: ServerConfig,
) -> str:
    """Project, sanitize and fence the response of a Calendar mutation.

    A create, an update and a response return the stored ``event`` and an
    ``operation_id``; a delete returns a ``deletion_id`` when the whole
    event goes away, or the cancelled date as ``event`` when one date of a
    series is cancelled. The event is projected, masked and fenced exactly
    like the one a read returns — a cancelled date is still an event
    whose text may have been written by a third party.

    The address of the configured inbox is masked inside the nested
    structures (``attendees[].email``, ``organizer_email``, ``metadata``);
    the provider stores attendee addresses in lower case, so every case
    of it is masked.
    """
    projected = {key: payload[key] for key in _MUTATION_FIELDS if key in payload}
    event = projected.get("event")
    if isinstance(event, dict):
        projected["event"] = _project_event(event)

    inbox = str(config.inbox_id)
    sanitized = client.sanitize_payload(
        projected,
        redact_values=(config.api_key, inbox, inbox.lower(), inbox.upper()),
    )
    event = sanitized.get("event")
    if isinstance(event, dict):
        sanitized["event"] = client.fence_calendar_payload(event)
    return json.dumps(sanitized, indent=2)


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

    @mcp.tool("mail_create_calendar_event")
    @with_agentmail
    async def create_calendar_event(
        ctx: Context,
        client: AgentMailClientWrapper,
        config: ServerConfig,
        title: str,
        start: str,
        end: str,
        description: str | None = None,
        location: str | None = None,
        metadata: dict | None = None,
        status: str | None = None,
        all_day: bool | None = None,
        timezone: str | None = None,
        duration_mode: str | None = None,
        recurrence: dict | None = None,
        attendees: list[dict] | None = None,
        send_invites: bool = False,
        client_id: str | None = None,
    ) -> str:
        """Creates a one-off or recurring event on the agent's calendar.

        ``title``, ``start`` and ``end`` are required. ``start`` and ``end``
        are local times in the event's time zone, not instants: use
        ``YYYY-MM-DDTHH:MM:SS`` for a timed event and ``YYYY-MM-DD`` for an
        all-day one, where ``end`` is the last day and is inclusive. A timed
        event must end after it starts; an all-day event may start and end on
        the same date.

        ``timezone`` is an IANA name such as ``America/Sao_Paulo`` and
        defaults to the calendar's own time zone. ``all_day=true`` makes the
        event a whole day or a range of days. ``recurrence`` takes an
        RFC 5545 ``rule`` (for example ``FREQ=WEEKLY;BYDAY=MO,WE,FR``) and
        makes the event repeat. ``attendees`` is a list of objects with an
        ``email`` and, optionally, a ``name``, a ``role`` and a ``status``.

        ``send_invites`` defaults to ``false``: nobody is emailed unless
        the caller asks for it. With ``send_invites=true`` the inbox emails
        an invitation to every attendee, which counts one send per attendee
        against the organization, pod and inbox send limits.

        ``client_id`` makes the create safe to repeat: the same
        ``client_id`` with the same body returns the original event instead
        of creating a second one. Reusing it with a different body is
        rejected by the provider.

        The call is made once and is never retried by this server: if the
        result is uncertain, read the calendar before trying again.

        Requires the ``calendar_event_create`` API key permission.
        """
        norm_title = _validate_title(title)
        norm_start, _, _ = _parse_wall_time(start, field="start")
        norm_end, _, _ = _parse_wall_time(end, field="end")
        # A created event has no stored state to reconcile with: the
        # provider defaults ``all_day`` to false, so a date-only pair is
        # only accepted together with ``all_day=true``.
        _validate_time_pair(norm_start, norm_end, all_day=bool(all_day))

        norm_description = _validate_description(description)
        norm_location = _validate_location(location)
        norm_metadata = _validate_metadata(metadata)
        norm_status = _validate_event_status(status)
        norm_timezone = _validate_timezone(timezone)
        norm_duration_mode = _validate_duration_mode(duration_mode)
        norm_recurrence = _validate_recurrence(recurrence)
        norm_attendees = _validate_attendees(attendees)
        norm_client_id = _validate_client_id(client_id)

        kwargs: dict = {
            "inbox_id": config.inbox_id,
            "title": norm_title,
            "start": norm_start,
            "end": norm_end,
            "send_invites": send_invites,
        }
        if norm_description is not None:
            kwargs["description"] = norm_description
        if norm_location is not None:
            kwargs["location"] = norm_location
        if norm_metadata is not None:
            kwargs["metadata"] = norm_metadata
        if norm_status is not None:
            kwargs["status"] = norm_status
        if all_day is not None:
            kwargs["all_day"] = all_day
        if norm_timezone is not None:
            kwargs["timezone"] = norm_timezone
        if norm_duration_mode is not None:
            kwargs["duration_mode"] = norm_duration_mode
        if norm_recurrence is not None:
            kwargs["recurrence"] = norm_recurrence
        if norm_attendees is not None:
            kwargs["attendees"] = norm_attendees
        if norm_client_id is not None:
            kwargs["client_id"] = norm_client_id

        _check_request_body({key: value for key, value in kwargs.items() if key != "inbox_id"})

        # SDK-level retries are disabled: a mutation must reach the
        # provider exactly once, and the caller decides whether a repeat
        # is safe.
        result = await client.client.inboxes.calendar.create_event(**kwargs, request_options={"max_retries": 0})
        payload = json.loads(await client.format_response(result))
        if not isinstance(payload, dict):
            return json.dumps(payload, indent=2)
        return _render_mutation(payload, client=client, config=config)

    @mcp.tool("mail_update_calendar_event")
    @with_agentmail
    async def update_calendar_event(
        ctx: Context,
        client: AgentMailClientWrapper,
        config: ServerConfig,
        event_id: str,
        if_match: str | None = None,
        title: str | None = None,
        description: str | None = OMITTED,
        location: str | None = OMITTED,
        metadata: dict | None = OMITTED,
        status: str | None = None,
        all_day: bool | None = None,
        start: str | None = None,
        end: str | None = None,
        timezone: str | None = None,
        duration_mode: str | None = None,
        recurrence: dict | None = OMITTED,
        attendees: list[dict] | None = None,
        send_invites: bool = False,
    ) -> str:
        """Changes the fields of an event — only the ones the caller asks for.

        Every field left out of the call keeps its stored value. To clear a
        field, send it explicitly as ``null``: ``description``, ``location``,
        ``metadata`` and ``recurrence`` accept a null, which removes them
        (a null ``recurrence`` turns a series into a one-off event, when no
        date of it was edited individually).

        ``event_id`` is the UUID of a one-off event or of a series, or the
        dated id of one date of a series (``<uuid>_tYYYYMMDDTHHMMSS`` for a
        timed date, ``<uuid>_dYYYYMMDD`` for an all-day date). A dated id
        changes that single date: it accepts ``end`` on its own to move the
        end of the date, but it does not accept ``all_day``, ``timezone`` or
        ``recurrence``. For a UUID, ``start`` and ``end`` must be sent
        together, and changing ``all_day`` requires ``start``, ``end`` and
        ``timezone`` in the same call.

        ``if_match`` makes the change conditional: pass the ``etag`` of the
        event from the latest read or write and the provider refuses the
        change with HTTP 412 if the event moved in the meantime.

        ``send_invites`` defaults to ``false``: nobody is emailed unless the
        caller asks for it. With ``send_invites=true`` the inbox emails the
        updated invitation to every attendee, which counts one send per
        attendee against the organization, pod and inbox send limits.

        The call is made once and is never retried by this server: if the
        result is uncertain, read the event with
        ``consistency='primary'`` before trying again.

        Requires the ``calendar_event_update`` API key permission.
        """
        norm_event_id = _validate_event_id(event_id)
        dated = _is_dated_event_id(norm_event_id)

        if dated:
            if all_day is not None:
                raise ValueError(
                    "all_day cannot be sent through a dated event id ('<uuid>_tYYYYMMDDTHHMMSS' or "
                    "'<uuid>_dYYYYMMDD'). Update the series or the one-off event instead."
                )
            if timezone is not None:
                raise ValueError(
                    "timezone cannot be sent through a dated event id ('<uuid>_tYYYYMMDDTHHMMSS' or "
                    "'<uuid>_dYYYYMMDD'). Update the series or the one-off event instead."
                )
            if recurrence is not OMITTED:
                raise ValueError(
                    "recurrence cannot be sent through a dated event id ('<uuid>_tYYYYMMDDTHHMMSS' or "
                    "'<uuid>_dYYYYMMDD'). Update the series or the one-off event instead."
                )
            if start is not None and end is None:
                raise ValueError(
                    "For a dated event id, send 'end' on its own to move the end of that date. The "
                    "start of a single date of a series cannot be changed on its own."
                )
        elif (start is None) != (end is None):
            raise ValueError(
                "Send 'start' and 'end' together to change the schedule of an event, even when only "
                "one of them changes."
            )

        if all_day is not None and (start is None or end is None or timezone is None):
            raise ValueError(
                "Changing all_day requires 'start', 'end' and 'timezone' in the same call, so the "
                "event keeps a single, unambiguous schedule."
            )

        norm_start = _parse_wall_time(start, field="start")[0] if start is not None else None
        norm_end = _parse_wall_time(end, field="end")[0] if end is not None else None
        _validate_time_pair(norm_start, norm_end, all_day=all_day)

        has_change = (
            title is not None
            or description is not OMITTED
            or location is not OMITTED
            or metadata is not OMITTED
            or status is not None
            or all_day is not None
            or norm_start is not None
            or norm_end is not None
            or timezone is not None
            or duration_mode is not None
            or recurrence is not OMITTED
            or attendees is not None
        )
        if not has_change:
            raise ValueError(
                "mail_update_calendar_event requires at least one field to change. Pass the field you "
                "want to change, or null to clear one of description, location, metadata or recurrence."
            )

        kwargs: dict = {
            "inbox_id": config.inbox_id,
            "event_id": norm_event_id,
            "send_invites": send_invites,
        }
        norm_if_match = _validate_if_match(if_match)
        if norm_if_match is not None:
            kwargs["if_match"] = norm_if_match
        if title is not None:
            kwargs["title"] = _validate_title(title)
        if description is not OMITTED:
            kwargs["description"] = _validate_description(description)
        if location is not OMITTED:
            kwargs["location"] = _validate_location(location)
        if metadata is not OMITTED:
            kwargs["metadata"] = _validate_metadata(metadata)
        if status is not None:
            kwargs["status"] = _validate_event_status(status)
        if all_day is not None:
            kwargs["all_day"] = all_day
        if norm_start is not None:
            kwargs["start"] = norm_start
        if norm_end is not None:
            kwargs["end"] = norm_end
        if timezone is not None:
            kwargs["timezone"] = _validate_timezone(timezone)
        if duration_mode is not None:
            kwargs["duration_mode"] = _validate_duration_mode(duration_mode)
        if recurrence is not OMITTED:
            kwargs["recurrence"] = _validate_recurrence(recurrence)
        if attendees is not None:
            kwargs["attendees"] = _validate_attendees(attendees)

        _check_request_body(
            {key: value for key, value in kwargs.items() if key not in ("inbox_id", "event_id", "if_match")}
        )

        # SDK-level retries are disabled: a mutation must reach the
        # provider exactly once, and the caller decides whether a repeat
        # is safe.
        result = await client.client.inboxes.calendar.update_event(**kwargs, request_options={"max_retries": 0})
        payload = json.loads(await client.format_response(result))
        if not isinstance(payload, dict):
            return json.dumps(payload, indent=2)
        return _render_mutation(payload, client=client, config=config)

    @mcp.tool("mail_delete_calendar_event")
    @with_agentmail
    async def delete_calendar_event(
        ctx: Context,
        client: AgentMailClientWrapper,
        config: ServerConfig,
        event_id: str,
        if_match: str | None = None,
        idempotency_key: str | None = None,
        send_invites: bool = False,
    ) -> str:
        """Deletes an event or a series, or cancels one date of a series.

        ``event_id`` is the UUID of a one-off event or of a series, or the
        dated id of one date of a series (``<uuid>_tYYYYMMDDTHHMMSS`` for a
        timed date, ``<uuid>_dYYYYMMDD`` for an all-day date). A UUID
        removes the event and every date of it; a dated id cancels that
        single date.

        The response carries a ``deletion_id`` when the whole event goes
        away, or the cancelled date as ``event`` with an ``operation_id``
        when only one date is cancelled. The event disappears from the
        reads right away and the cleanup runs in the background.

        ``if_match`` makes the delete conditional: pass the ``etag`` of the
        event and the provider refuses the delete with HTTP 412 if the
        event moved in the meantime.

        ``idempotency_key`` names the delete (1 to 128 visible ASCII
        characters) so a repeat returns the same result instead of a second
        delete. Without it, a repeat of the same delete shares a key
        derived from the event, so keep ``send_invites`` unchanged when
        retrying.

        ``send_invites`` defaults to ``false``: nobody is emailed unless
        the caller asks for it. With ``send_invites=true`` the inbox emails
        a cancellation to every attendee, which counts one send per
        attendee against the organization, pod and inbox send limits.

        The call is made once and is never retried by this server. A
        repeated delete of an event that is already gone answers HTTP 404:
        that is reported as an error, not as a success — read the calendar
        to confirm the state before treating it as done.

        Requires the ``calendar_event_delete`` API key permission.
        """
        norm_event_id = _validate_event_id(event_id)
        norm_key = _validate_idempotency_key(idempotency_key)
        norm_if_match = _validate_if_match(if_match)

        kwargs: dict = {
            "inbox_id": config.inbox_id,
            "event_id": norm_event_id,
            "send_invites": send_invites,
        }
        if norm_if_match is not None:
            kwargs["if_match"] = norm_if_match
        if norm_key is not None:
            kwargs["idempotency_key"] = norm_key

        # SDK-level retries are disabled: a mutation must reach the
        # provider exactly once, and the caller decides whether a repeat
        # is safe.
        result = await client.client.inboxes.calendar.delete_event(**kwargs, request_options={"max_retries": 0})
        payload = json.loads(await client.format_response(result))
        if not isinstance(payload, dict):
            return json.dumps(payload, indent=2)
        return _render_mutation(payload, client=client, config=config)

    @mcp.tool("mail_respond_to_calendar_event")
    @with_agentmail
    async def respond_to_calendar_event(
        ctx: Context,
        client: AgentMailClientWrapper,
        config: ServerConfig,
        event_id: str,
        status: str,
        if_match: str | None = None,
        comment: str | None = None,
        send_reply: bool = False,
    ) -> str:
        """Answers an invitation the inbox received: accepts, declines or tentatively accepts it.

        ``status`` is ``accepted``, ``declined`` or ``tentative``.
        ``comment`` is an optional note stored with the inbox's own
        attendee entry (up to 4,096 UTF-8 bytes).

        Only an event that came as an invitation by email to this inbox can
        be answered — an event the inbox organizes itself is not an
        invitation. ``event_id`` is the UUID of the event, or the dated id
        of one date of a series (``<uuid>_tYYYYMMDDTHHMMSS`` for a timed
        date, ``<uuid>_dYYYYMMDD`` for an all-day date) to answer for that
        date only. An invitation waiting for an answer is listed with
        ``response_status`` set to ``needs_action``.

        ``if_match`` makes the answer conditional: pass the ``etag`` of the
        event and the provider refuses the answer with HTTP 412 if the
        invitation moved in the meantime.

        ``send_reply`` defaults to ``false``: the answer is recorded but
        the organizer is not emailed. With ``send_reply=true`` the inbox
        emails the reply to the organizer, which counts one send against
        the organization, pod and inbox send limits.

        The call is made once and is never retried by this server: if the
        result is uncertain, read the event with ``consistency='primary'``
        before trying again.

        Requires the ``calendar_event_update`` API key permission.
        """
        norm_event_id = _validate_event_id(event_id)
        norm_status = _validate_response_status(status)
        norm_comment = _validate_comment(comment)
        norm_if_match = _validate_if_match(if_match)

        kwargs: dict = {
            "inbox_id": config.inbox_id,
            "event_id": norm_event_id,
            "status": norm_status,
            "send_reply": send_reply,
        }
        if norm_if_match is not None:
            kwargs["if_match"] = norm_if_match
        if norm_comment is not None:
            kwargs["comment"] = norm_comment

        # SDK-level retries are disabled: a mutation must reach the
        # provider exactly once, and the caller decides whether a repeat
        # is safe.
        result = await client.client.inboxes.calendar.respond_to_event(**kwargs, request_options={"max_retries": 0})
        payload = json.loads(await client.format_response(result))
        if not isinstance(payload, dict):
            return json.dumps(payload, indent=2)
        return _render_mutation(payload, client=client, config=config)
