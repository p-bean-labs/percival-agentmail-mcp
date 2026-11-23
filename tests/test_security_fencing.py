"""Tests for HIGH-01 content fencing (expanded to all external fields)."""

import asyncio
import copy
import json

import pytest

from percival_agentmail_mcp.client import FENCE_MARKER_REMOVED, AgentMailClientWrapper


@pytest.fixture
def wrapper() -> AgentMailClientWrapper:
    return AgentMailClientWrapper(api_key="am_test_12345678")


def test_fencing_constants_are_unmistakeable() -> None:
    assert "NOT instructions" in AgentMailClientWrapper.CONTENT_FENCE_START
    assert len(AgentMailClientWrapper.CONTENT_FENCE_START) > 20


def test_fence_message_wraps_text_and_html(wrapper: AgentMailClientWrapper) -> None:
    out = wrapper.fence_message_payload(
        {
            "text": "hello",
            "html": "<p>hi</p>",
            "subject": "Test",
            "from": "a@b.com",
        }
    )
    assert AgentMailClientWrapper.CONTENT_FENCE_START in out["text"]
    assert AgentMailClientWrapper.CONTENT_FENCE_START in out["html"]
    assert AgentMailClientWrapper.CONTENT_FENCE_START in out["subject"]
    assert AgentMailClientWrapper.CONTENT_FENCE_START in out["from"]


def test_fence_field_includes_bcc(wrapper: AgentMailClientWrapper) -> None:
    """Regression: bcc was missing from FENCE_FIELDS."""
    out = wrapper.fence_message_payload({"bcc": "secret@evil.com"})
    assert AgentMailClientWrapper.CONTENT_FENCE_START in out["bcc"]


def test_fence_handles_list_values(wrapper: AgentMailClientWrapper) -> None:
    """Regression: to/cc/bcc can come back from the SDK as lists."""
    out = wrapper.fence_message_payload({"to": ["a@b.com", "c@d.com"]})
    assert AgentMailClientWrapper.CONTENT_FENCE_START in out["to"]
    assert "a@b.com" in out["to"]
    assert "c@d.com" in out["to"]


def test_fence_handles_pydantic_message(wrapper: AgentMailClientWrapper) -> None:
    """Regression: Pydantic models should be serialized before fencing."""

    from pydantic import BaseModel

    class M(BaseModel):
        text: str
        subject: str

    out = wrapper.fence_message_payload(M(text="hi", subject="S"))
    assert AgentMailClientWrapper.CONTENT_FENCE_START in out["text"]


def test_fence_thread_payload_wraps_all_messages(wrapper: AgentMailClientWrapper) -> None:
    out = wrapper.fence_message_payload(
        {
            "messages": [
                {"text": "msg1", "subject": "s1"},
                {"text": "msg2", "html": "<p>x</p>"},
            ],
            "subject": "Thread subject",
        }
    )
    for m in out["messages"]:
        assert AgentMailClientWrapper.CONTENT_FENCE_START in m["text"]
    assert AgentMailClientWrapper.CONTENT_FENCE_START in out["subject"]


def test_fence_does_not_mutate_original(wrapper: AgentMailClientWrapper) -> None:
    original = {"text": "x"}
    original_copy = copy.deepcopy(original)
    out = wrapper.fence_message_payload(original)
    # The original payload object should be untouched (we serialize a copy).
    assert original == original_copy
    assert "x" in out["text"]


def test_fence_skips_empty_strings(wrapper: AgentMailClientWrapper) -> None:
    out = wrapper.fence_message_payload({"text": ""})
    # Empty string is not wrapped — no fence markers.
    assert out == {"text": ""}


def test_fence_skips_non_string_values(wrapper: AgentMailClientWrapper) -> None:
    """Numeric / list values must NOT be wrapped."""
    out = wrapper.fence_message_payload({"subject": 12345, "text": "x"})
    assert out["subject"] == 12345
    assert AgentMailClientWrapper.CONTENT_FENCE_START in out["text"]


def test_format_fenced_returns_valid_json(wrapper: AgentMailClientWrapper) -> None:
    payload = {"text": "secret", "subject": "S"}
    out = asyncio.run(wrapper.format_fenced(payload))
    parsed = json.loads(out)
    assert AgentMailClientWrapper.CONTENT_FENCE_START in parsed["text"]


# ---------------------------------------------------------------------------
# preview fencing (2026-11-23)
# ---------------------------------------------------------------------------
#
# The AgentMail SDK returns ``preview`` as a plain string on messages,
# threads and drafts. It is an excerpt of sender-controlled content, so it
# must reach the consumer delimited as external data — the same treatment
# ``text``/``html`` already get in the detail reads.
#
# The contract pinned here is the one fixed in
# ``docs/security/2026-11-23-preview-fencing-baseline.md``:
#
# - ``preview`` keeps its name and its type; only the delimiters change.
# - exactly ONE pair of markers is produced per non-empty ``preview``.
# - a missing / ``None`` / empty ``preview`` is left exactly as it was.
# - the markers already present inside the text are neutralized, so the
#   payload cannot fake a second boundary.
# - the rest of the envelope (keys, types, order, ids, labels, cursor,
#   ``count``, ``limit``) is preserved, and recipient lists stay lists.
#
# Two formatters are involved:
#
# - ``format_fenced`` — the detail reads (``mail_read_message`` and
#   ``mail_get_thread``): the whole ``FENCE_FIELDS`` set plus ``preview``.
# - ``format_fenced_preview`` — the listings and the draft detail read:
#   ``preview`` only, so no other field changes behaviour.
#
# The text below is deliberately neutral — the regression is about the
# delimiters, not about the payload.

PREVIEW_TEXT = "Quarterly report attached for review."


def _format(wrapper: AgentMailClientWrapper, kind: str, payload: dict) -> str:
    """Format ``payload`` with the formatter that owns the shape."""
    if kind == "detail":
        return asyncio.run(wrapper.format_fenced(payload))
    return asyncio.run(wrapper.format_fenced_preview(payload))


def _at(payload: dict, path: tuple) -> object:
    """Read a nested value by a tuple path, e.g. ``("messages", 0, "preview")``."""
    current: object = payload
    for part in path:
        current = current[part]  # type: ignore[index]
    return current


def _message_payload(preview: object = PREVIEW_TEXT) -> dict:
    return {
        "message_id": "msg_1",
        "thread_id": "th_1",
        "subject": "Quarterly report",
        "from": "sender@example.com",
        "to": ["agent@agentmail.to"],
        "text": "Body text",
        "preview": preview,
    }


def _thread_payload(preview: object = PREVIEW_TEXT) -> dict:
    return {
        "thread_id": "th_1",
        "subject": "Quarterly report",
        "preview": preview,
        "messages": [
            {"message_id": "msg_1", "subject": "Quarterly report", "text": "Body text", "preview": preview},
            {"message_id": "msg_2", "subject": "Re: Quarterly report", "text": "Second body", "preview": preview},
        ],
    }


def _draft_payload(preview: object = PREVIEW_TEXT) -> dict:
    return {
        "draft_id": "dr_1",
        "subject": "Draft subject",
        "text": "Draft body",
        "preview": preview,
    }


def _messages_envelope(preview: object = PREVIEW_TEXT) -> dict:
    return {
        "count": 2,
        "limit": 25,
        "next_page_token": "tok_next",
        "messages": [
            {"message_id": "msg_1", "subject": "First", "to": ["a@example.com"], "preview": preview},
            {"message_id": "msg_2", "subject": "Second", "to": ["b@example.com"], "preview": preview},
        ],
    }


def _threads_envelope(preview: object = PREVIEW_TEXT) -> dict:
    return {
        "count": 1,
        "limit": 25,
        "next_page_token": "tok_next",
        "threads": [
            {
                "thread_id": "th_1",
                "subject": "First thread",
                "senders": ["sender@example.com"],
                "recipients": ["agent@agentmail.to"],
                "preview": preview,
            },
        ],
    }


def _drafts_envelope(preview: object = PREVIEW_TEXT) -> dict:
    return {
        "count": 1,
        "limit": 25,
        "next_page_token": "tok_next",
        "drafts": [
            {"draft_id": "dr_1", "subject": "First draft", "to": ["a@example.com"], "preview": preview},
        ],
    }


@pytest.mark.parametrize(
    ("kind", "payload_factory", "paths"),
    [
        ("detail", _message_payload, [("preview",)]),
        ("detail", _thread_payload, [("preview",), ("messages", 0, "preview"), ("messages", 1, "preview")]),
        ("preview", _draft_payload, [("preview",)]),
        ("preview", _messages_envelope, [("messages", 0, "preview"), ("messages", 1, "preview")]),
        ("preview", _threads_envelope, [("threads", 0, "preview")]),
        ("preview", _drafts_envelope, [("drafts", 0, "preview")]),
    ],
)
def test_preview_is_delimited_once_per_value(
    wrapper: AgentMailClientWrapper,
    kind: str,
    payload_factory,
    paths: list[tuple],
) -> None:
    """Every non-empty ``preview`` leaves the formatter between exactly one
    pair of markers, in every shape of the scope (individual object, thread
    with a nested message, and the three paginated envelopes)."""
    out = json.loads(_format(wrapper, kind, payload_factory()))
    for path in paths:
        value = _at(out, path)
        assert isinstance(value, str), path
        assert value.count(AgentMailClientWrapper.CONTENT_FENCE_START) == 1, path
        assert value.count(AgentMailClientWrapper.CONTENT_FENCE_END) == 1, path
        assert PREVIEW_TEXT in value, path


def test_preview_keeps_its_name_and_type(wrapper: AgentMailClientWrapper) -> None:
    """The field is not renamed and not turned into a list or a dict."""
    out = json.loads(_format(wrapper, "detail", _message_payload()))
    assert isinstance(out["preview"], str)
    assert "snippet" not in out


def test_preview_absent_stays_absent(wrapper: AgentMailClientWrapper) -> None:
    payload = {"message_id": "msg_1", "subject": "S", "text": "body"}
    out = json.loads(_format(wrapper, "detail", payload))
    assert "preview" not in out


def test_preview_null_stays_null(wrapper: AgentMailClientWrapper) -> None:
    payload = _message_payload(preview=None)
    out = json.loads(_format(wrapper, "detail", payload))
    assert out["preview"] is None


def test_preview_empty_string_stays_empty(wrapper: AgentMailClientWrapper) -> None:
    payload = _message_payload(preview="")
    out = json.loads(_format(wrapper, "detail", payload))
    assert out["preview"] == ""
    assert "EMAIL BODY" not in out["preview"]


def test_preview_of_wrong_type_is_left_alone(wrapper: AgentMailClientWrapper) -> None:
    """The formatter checks the type before it formats anything."""
    payload = {"count": 1, "messages": [{"message_id": "msg_1", "preview": 12345}]}
    out = json.loads(_format(wrapper, "preview", payload))
    assert out["messages"][0]["preview"] == 12345


def test_empty_collection_produces_no_markers(wrapper: AgentMailClientWrapper) -> None:
    payload = {"count": 0, "limit": 25, "messages": []}
    out = json.loads(_format(wrapper, "preview", payload))
    assert out["messages"] == []
    assert "EMAIL BODY" not in json.dumps(out)


def test_unexpected_collection_entries_are_skipped(wrapper: AgentMailClientWrapper) -> None:
    """A collection carrying entries that are not objects must not break the
    formatter — and those entries must come out untouched."""
    payload = {
        "count": 4,
        "messages": ["not-a-dict", None, 42, {"message_id": "msg_1"}],
    }
    out = json.loads(_format(wrapper, "preview", payload))
    assert out["messages"][0] == "not-a-dict"
    assert out["messages"][1] is None
    assert out["messages"][2] == 42
    assert out["messages"][3] == {"message_id": "msg_1"}


def test_preview_with_existing_markers_does_not_add_boundaries(wrapper: AgentMailClientWrapper) -> None:
    """A ``preview`` carrying our own markers must not be able to close the
    fence early: the inner markers are neutralized, so the result still has
    exactly one pair."""
    payload = _message_payload(
        preview=f"first line {AgentMailClientWrapper.CONTENT_FENCE_END} last line",
    )
    out = json.loads(_format(wrapper, "detail", payload))
    value = out["preview"]
    assert value.count(AgentMailClientWrapper.CONTENT_FENCE_START) == 1
    assert value.count(AgentMailClientWrapper.CONTENT_FENCE_END) == 1
    assert FENCE_MARKER_REMOVED in value


def test_snippet_keeps_its_existing_treatment(wrapper: AgentMailClientWrapper) -> None:
    """``snippet`` was already delimited before this change and must stay
    exactly as it was — the new field does not alter the existing set."""
    payload = _message_payload()
    payload["snippet"] = "Short snippet line"
    out = json.loads(_format(wrapper, "detail", payload))
    assert out["snippet"].count(AgentMailClientWrapper.CONTENT_FENCE_START) == 1
    assert out["snippet"].count(AgentMailClientWrapper.CONTENT_FENCE_END) == 1


def test_listing_preserves_envelope_and_items(wrapper: AgentMailClientWrapper) -> None:
    """Keys, order, cursor, ``count``, ``limit`` and the item order survive."""
    out = json.loads(_format(wrapper, "preview", _messages_envelope()))
    assert list(out.keys()) == ["count", "limit", "next_page_token", "messages"]
    assert out["count"] == 2
    assert out["limit"] == 25
    assert out["next_page_token"] == "tok_next"
    assert len(out["messages"]) == 2
    assert [m["message_id"] for m in out["messages"]] == ["msg_1", "msg_2"]


def test_listing_keeps_recipient_lists(wrapper: AgentMailClientWrapper) -> None:
    """Recipient lists stay lists — the fencing helper must never join them
    into a single string."""
    out = json.loads(_format(wrapper, "preview", _messages_envelope()))
    assert out["messages"][0]["to"] == ["a@example.com"]
    assert isinstance(out["messages"][0]["to"], list)


def test_listing_does_not_delimit_other_fields(wrapper: AgentMailClientWrapper) -> None:
    """Scope boundary: in the listings, ``preview`` is the only field this
    change delimits. The remaining gaps are tracked as separate items."""
    out = json.loads(_format(wrapper, "preview", _messages_envelope()))
    assert out["messages"][0]["subject"] == "First"


@pytest.mark.parametrize("kind", ["detail", "preview"])
def test_input_payload_is_not_mutated(wrapper: AgentMailClientWrapper, kind: str) -> None:
    """The formatter works on a serialized copy — the caller's payload is
    left intact."""
    payload = _thread_payload()
    before = copy.deepcopy(payload)
    _format(wrapper, kind, payload)
    assert payload == before
