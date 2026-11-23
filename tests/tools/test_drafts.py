"""Tests for draft tools (5 tools)."""

import json
from unittest.mock import AsyncMock

import pytest
from agentmail.core.api_error import ApiError

from tests.tools._fixtures import *

# --- mail_create_draft ---


@pytest.mark.asyncio
async def test_create_draft_minimal(get_tool, fake_ctx, mock_wrapper, mock_config) -> None:
    mock_wrapper.client.inboxes.drafts.create = AsyncMock(return_value={"id": "d_1"})
    await get_tool("mail_create_draft")(
        fake_ctx,
        to=["a@example.com"],
        subject="Hi",
        text="Body",
    )
    mock_wrapper.client.inboxes.drafts.create.assert_awaited_once_with(
        inbox_id=mock_config.inbox_id,
        to=["a@example.com"],
        subject="Hi",
        text="Body",
    )


@pytest.mark.asyncio
async def test_create_draft_with_html_and_send_at(get_tool, fake_ctx, mock_wrapper) -> None:
    mock_wrapper.client.inboxes.drafts.create = AsyncMock(return_value={"id": "d_1"})
    await get_tool("mail_create_draft")(
        fake_ctx,
        to=["a@example.com"],
        subject="Hi",
        text="Body",
        html="<p>x</p>",
        send_at="2026-12-01T10:00:00Z",
    )
    _, kwargs = mock_wrapper.client.inboxes.drafts.create.call_args
    assert kwargs["html"] == "<p>x</p>"
    assert kwargs["send_at"] == "2026-12-01T10:00:00Z"


@pytest.mark.asyncio
async def test_create_draft_normalizes_to(get_tool, fake_ctx, mock_wrapper) -> None:
    mock_wrapper.client.inboxes.drafts.create = AsyncMock(return_value={"id": "d_1"})
    await get_tool("mail_create_draft")(
        fake_ctx,
        to="a@example.com, b@example.com",
        subject="Hi",
        text="Body",
    )
    _, kwargs = mock_wrapper.client.inboxes.drafts.create.call_args
    assert kwargs["to"] == ["a@example.com", "b@example.com"]


# --- mail_list_drafts ---


@pytest.mark.asyncio
async def test_list_drafts_default(get_tool, fake_ctx, mock_wrapper, mock_config) -> None:
    mock_wrapper.client.inboxes.drafts.list = AsyncMock(return_value={"drafts": []})
    await get_tool("mail_list_drafts")(fake_ctx)
    mock_wrapper.client.inboxes.drafts.list.assert_awaited_once_with(
        inbox_id=mock_config.inbox_id,
        limit=mock_config.max_results,
    )


@pytest.mark.asyncio
async def test_list_drafts_with_pagination(get_tool, fake_ctx, mock_wrapper) -> None:
    mock_wrapper.client.inboxes.drafts.list = AsyncMock(return_value={"drafts": []})
    await get_tool("mail_list_drafts")(fake_ctx, limit=5, page_token="tok")
    _, kwargs = mock_wrapper.client.inboxes.drafts.list.call_args
    assert kwargs["page_token"] == "tok"
    assert kwargs["limit"] == 5


@pytest.mark.asyncio
async def test_list_drafts_caps_limit(get_tool, fake_ctx, mock_wrapper) -> None:
    mock_wrapper.client.inboxes.drafts.list = AsyncMock(return_value={"drafts": []})
    await get_tool("mail_list_drafts")(fake_ctx, limit=99999)
    _, kwargs = mock_wrapper.client.inboxes.drafts.list.call_args
    assert kwargs["limit"] == 50


# --- mail_get_draft ---


@pytest.mark.asyncio
async def test_get_draft_success(get_tool, fake_ctx, mock_wrapper, mock_config) -> None:
    mock_wrapper.client.inboxes.drafts.get = AsyncMock(return_value={"id": "d_1"})
    await get_tool("mail_get_draft")(fake_ctx, draft_id="d_1")
    mock_wrapper.client.inboxes.drafts.get.assert_awaited_once_with(inbox_id=mock_config.inbox_id, draft_id="d_1")


@pytest.mark.asyncio
async def test_get_draft_returns_error(get_tool, fake_ctx, mock_wrapper) -> None:
    mock_wrapper.client.inboxes.drafts.get = AsyncMock(side_effect=ApiError(status_code=404, body="missing"))
    result = await get_tool("mail_get_draft")(fake_ctx, draft_id="d_1")
    parsed = json.loads(result)
    assert parsed["code"] == 404


# --- mail_update_draft ---


@pytest.mark.asyncio
async def test_update_draft_all_fields(get_tool, fake_ctx, mock_wrapper, mock_config) -> None:
    mock_wrapper.client.inboxes.drafts.update = AsyncMock(return_value={"id": "d_1"})
    await get_tool("mail_update_draft")(
        fake_ctx,
        draft_id="d_1",
        to=["a@example.com"],
        subject="New",
        text="Body",
        html="<p>x</p>",
        send_at="2026-12-01T10:00:00Z",
    )
    _, kwargs = mock_wrapper.client.inboxes.drafts.update.call_args
    assert kwargs["inbox_id"] == mock_config.inbox_id
    assert kwargs["to"] == ["a@example.com"]
    assert kwargs["subject"] == "New"
    assert kwargs["html"] == "<p>x</p>"
    assert kwargs["send_at"] == "2026-12-01T10:00:00Z"


@pytest.mark.asyncio
async def test_update_draft_partial(get_tool, fake_ctx, mock_wrapper) -> None:
    mock_wrapper.client.inboxes.drafts.update = AsyncMock(return_value={"id": "d_1"})
    await get_tool("mail_update_draft")(fake_ctx, draft_id="d_1", subject="Only subject")
    _, kwargs = mock_wrapper.client.inboxes.drafts.update.call_args
    assert kwargs["subject"] == "Only subject"
    assert "to" not in kwargs
    assert "text" not in kwargs


# --- mail_send_draft ---


@pytest.mark.asyncio
async def test_send_draft_success(get_tool, fake_ctx, mock_wrapper, mock_config) -> None:
    """Default: passing no labels uses the 'mcp-sent' sentinel so the
    upstream is not sent an empty body. System label 'sent' is rejected
    by the AgentMail upstream with HTTP 400.
    """
    mock_wrapper.client.inboxes.drafts.send = AsyncMock(return_value={"id": "msg_x"})
    await get_tool("mail_send_draft")(fake_ctx, draft_id="d_1")
    mock_wrapper.client.inboxes.drafts.send.assert_awaited_once_with(
        inbox_id=mock_config.inbox_id,
        draft_id="d_1",
        add_labels=["mcp-sent"],
    )


@pytest.mark.asyncio
async def test_send_draft_with_custom_labels(get_tool, fake_ctx, mock_wrapper, mock_config) -> None:
    """Caller-provided add_labels override the default sentinel."""
    mock_wrapper.client.inboxes.drafts.send = AsyncMock(return_value={"id": "msg_x"})
    await get_tool("mail_send_draft")(
        fake_ctx,
        draft_id="d_1",
        add_labels=["urgent", "customer-x"],
    )
    mock_wrapper.client.inboxes.drafts.send.assert_awaited_once_with(
        inbox_id=mock_config.inbox_id,
        draft_id="d_1",
        add_labels=["urgent", "customer-x"],
    )


@pytest.mark.asyncio
async def test_send_draft_with_remove_labels(get_tool, fake_ctx, mock_wrapper, mock_config) -> None:
    """remove_labels accepted without forcing the sentinel."""
    mock_wrapper.client.inboxes.drafts.send = AsyncMock(return_value={"id": "msg_x"})
    await get_tool("mail_send_draft")(
        fake_ctx,
        draft_id="d_1",
        remove_labels=["stale"],
    )
    mock_wrapper.client.inboxes.drafts.send.assert_awaited_once_with(
        inbox_id=mock_config.inbox_id,
        draft_id="d_1",
        remove_labels=["stale"],
    )


@pytest.mark.asyncio
async def test_update_draft_rejects_empty_body(get_tool, fake_ctx, mock_wrapper) -> None:
    """Update with no field must fail clearly without hitting the API."""
    mock_wrapper.client.inboxes.drafts.update = AsyncMock()
    result = await get_tool("mail_update_draft")(fake_ctx, draft_id="d_1")
    parsed = json.loads(result)
    assert parsed["status"] == "error"
    assert "at least one field" in parsed["message"].lower()
    mock_wrapper.client.inboxes.drafts.update.assert_not_called()


@pytest.mark.asyncio
async def test_update_draft_with_subject_only(
    get_tool,
    fake_ctx,
    mock_wrapper,
    mock_config,
) -> None:
    mock_wrapper.client.inboxes.drafts.update = AsyncMock(return_value={"id": "d_1"})
    await get_tool("mail_update_draft")(fake_ctx, draft_id="d_1", subject="New S")
    mock_wrapper.client.inboxes.drafts.update.assert_awaited_once_with(
        inbox_id=mock_config.inbox_id,
        draft_id="d_1",
        subject="New S",
    )


@pytest.mark.asyncio
async def test_send_draft_returns_error(get_tool, fake_ctx, mock_wrapper) -> None:
    mock_wrapper.client.inboxes.drafts.send = AsyncMock(side_effect=ApiError(status_code=429, body="slow"))
    result = await get_tool("mail_send_draft")(fake_ctx, draft_id="d_1")
    parsed = json.loads(result)
    assert parsed["code"] == 429


@pytest.mark.asyncio
async def test_send_draft_does_not_retry_on_503(get_tool, fake_ctx, mock_wrapper) -> None:
    """Regression: dispatching a draft must NOT auto-retry on 5xx — the SDK
    has no idempotency key, so a retry after a transient error could
    dispatch the same draft twice."""
    mock_wrapper.client.inboxes.drafts.send = AsyncMock(side_effect=ApiError(status_code=503, body="down"))
    await get_tool("mail_send_draft")(fake_ctx, draft_id="d_1")
    assert mock_wrapper.client.inboxes.drafts.send.await_count == 1


@pytest.mark.asyncio
async def test_create_draft_does_not_retry_on_503(get_tool, fake_ctx, mock_wrapper) -> None:
    """Regression: creating a draft must NOT auto-retry — a retry after a
    transient error could create a duplicate draft."""
    mock_wrapper.client.inboxes.drafts.create = AsyncMock(side_effect=ApiError(status_code=503, body="down"))
    await get_tool("mail_create_draft")(fake_ctx, to=["a@example.com"], subject="Hi", text="Body")
    assert mock_wrapper.client.inboxes.drafts.create.await_count == 1


# --- Hardening: system-label blocklist & recipient non-empty ---------------


@pytest.mark.asyncio
async def test_send_draft_rejects_system_labels(get_tool, fake_ctx, mock_wrapper) -> None:
    """System labels like 'sent', 'read', 'unread' are rejected by the
    AgentMail upstream with HTTP 400 'Cannot use system label'. The
    handler must translate this into a clear client-side error BEFORE
    paying a round-trip to the API.
    """
    mock_wrapper.client.inboxes.drafts.send = AsyncMock()
    result = await get_tool("mail_send_draft")(fake_ctx, draft_id="d_1", add_labels=["sent", "important"])
    parsed = json.loads(result)
    assert parsed["status"] == "error"
    assert "'sent'" in parsed["message"]
    assert "Cannot use system label" in parsed["message"]
    mock_wrapper.client.inboxes.drafts.send.assert_not_called()


@pytest.mark.asyncio
async def test_update_draft_rejects_system_labels(get_tool, fake_ctx, mock_wrapper) -> None:
    mock_wrapper.client.inboxes.drafts.update = AsyncMock()
    result = await get_tool("mail_update_draft")(fake_ctx, draft_id="d_1", add_labels=["draft"])
    parsed = json.loads(result)
    assert parsed["status"] == "error"
    assert "'draft'" in parsed["message"]
    mock_wrapper.client.inboxes.drafts.update.assert_not_called()


@pytest.mark.asyncio
async def test_create_draft_rejects_empty_to(get_tool, fake_ctx, mock_wrapper) -> None:
    """Empty recipients list is rejected client-side instead of being
    passed to the SDK (which might accept it and send to nobody).
    """
    mock_wrapper.client.inboxes.drafts.create = AsyncMock()
    result = await get_tool("mail_create_draft")(fake_ctx, to=[], subject="Hi", text="Body")
    parsed = json.loads(result)
    assert parsed["status"] == "error"
    assert "to" in parsed["message"].lower()
    mock_wrapper.client.inboxes.drafts.create.assert_not_called()


@pytest.mark.asyncio
async def test_create_draft_rejects_empty_string_to(get_tool, fake_ctx, mock_wrapper) -> None:
    mock_wrapper.client.inboxes.drafts.create = AsyncMock()
    result = await get_tool("mail_create_draft")(fake_ctx, to="   ", subject="Hi", text="Body")
    parsed = json.loads(result)
    assert parsed["status"] == "error"
    mock_wrapper.client.inboxes.drafts.create.assert_not_called()


@pytest.mark.asyncio
async def test_create_draft_rejects_empty_subject(get_tool, fake_ctx, mock_wrapper) -> None:
    mock_wrapper.client.inboxes.drafts.create = AsyncMock()
    result = await get_tool("mail_create_draft")(fake_ctx, to=["a@example.com"], subject="   ", text="Body")
    parsed = json.loads(result)
    assert parsed["status"] == "error"
    mock_wrapper.client.inboxes.drafts.create.assert_not_called()


@pytest.mark.asyncio
async def test_create_draft_rejects_empty_text(get_tool, fake_ctx, mock_wrapper) -> None:
    mock_wrapper.client.inboxes.drafts.create = AsyncMock()
    result = await get_tool("mail_create_draft")(fake_ctx, to=["a@example.com"], subject="Hi", text="")
    parsed = json.loads(result)
    assert parsed["status"] == "error"
    mock_wrapper.client.inboxes.drafts.create.assert_not_called()


# --- preview fencing (2026-11-23) -----------------------------------------
#
# A draft carries a ``preview`` too. It is delimited like the other
# external fields, and the rest of the draft response is left alone: the
# draft body is written by this inbox, so the change here is limited to
# the excerpt.


@pytest.mark.asyncio
async def test_get_draft_fences_preview(get_tool, fake_ctx, mock_wrapper) -> None:
    payload = {
        "draft_id": "d_1",
        "subject": "Draft subject",
        "text": "Draft body",
        "to": ["a@example.com"],
        "preview": "Draft preview line.",
    }
    mock_wrapper.client.inboxes.drafts.get = AsyncMock(return_value=payload)
    result = await get_tool("mail_get_draft")(fake_ctx, draft_id="d_1")
    parsed = json.loads(result)

    assert parsed["preview"].count("EMAIL BODY START") == 1
    assert parsed["preview"].count("EMAIL BODY END") == 1
    assert "Draft preview line." in parsed["preview"]

    # Scope boundary: the other fields keep their current treatment and
    # their types.
    assert parsed["subject"] == "Draft subject"
    assert parsed["text"] == "Draft body"
    assert parsed["to"] == ["a@example.com"]


@pytest.mark.asyncio
async def test_list_drafts_fences_preview_and_keeps_pagination(get_tool, fake_ctx, mock_wrapper) -> None:
    payload = {
        "count": 1,
        "limit": 25,
        "next_page_token": "tok_next",
        "drafts": [
            {
                "draft_id": "d_1",
                "subject": "First draft",
                "to": ["a@example.com"],
                "preview": "Draft preview line.",
            },
        ],
    }
    mock_wrapper.client.inboxes.drafts.list = AsyncMock(return_value=payload)
    result = await get_tool("mail_list_drafts")(fake_ctx)
    parsed = json.loads(result)

    assert parsed["count"] == 1
    assert parsed["limit"] == 25
    assert parsed["next_page_token"] == "tok_next"
    assert len(parsed["drafts"]) == 1
    assert parsed["drafts"][0]["draft_id"] == "d_1"
    assert parsed["drafts"][0]["preview"].count("EMAIL BODY START") == 1
    assert parsed["drafts"][0]["preview"].count("EMAIL BODY END") == 1
    assert parsed["drafts"][0]["to"] == ["a@example.com"]
