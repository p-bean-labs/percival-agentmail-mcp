"""Tests for inbox tools (3 tools)."""

import json
from unittest.mock import AsyncMock

import pytest
from agentmail.core.api_error import ApiError

from tests.conftest import _FakeMCPContext


@pytest.fixture
def mcp_server():
    from mcp.server.fastmcp import FastMCP

    from percival_agentmail_mcp.tools import register_tools

    server = FastMCP("percival-agentmail-test")
    register_tools(server)
    return server


@pytest.fixture
def get_tool(mcp_server):
    """Return a callable for a specific get_tool by name."""

    def _factory(name: str):
        return mcp_server._tool_manager._tools[name].fn

    return _factory


@pytest.fixture
def fake_ctx(mock_context):
    return _FakeMCPContext(mock_context)


# --- mail_get_inbox_info ---


@pytest.mark.asyncio
async def test_get_inbox_info_returns_inbox_data(get_tool, fake_ctx, mock_wrapper, mock_config) -> None:
    expected = {
        "id": mock_config.inbox_id,
        "email": mock_config.inbox_id,
        "client_id": "synthetic-client",
        "pod_id": "synthetic-pod",
        "metadata": {"private_note": "synthetic-only"},
        "display_name": "agent",
        "created_at": "2026-10-31T12:00:00Z",
    }
    mock_wrapper.client.inboxes.get = AsyncMock(return_value=expected)

    result = await get_tool("mail_get_inbox_info")(fake_ctx)

    parsed = json.loads(result)
    # The projection stays restricted: status is added, identifiers and
    # arbitrary metadata are not.
    assert parsed == {
        "display_name": "agent",
        "created_at": "2026-10-31T12:00:00Z",
        "status": "active",
    }
    for sensitive in (mock_config.inbox_id, "synthetic-client", "synthetic-pod", "synthetic-only"):
        assert sensitive not in result
    mock_wrapper.client.inboxes.get.assert_awaited_once_with(inbox_id=mock_config.inbox_id)


@pytest.mark.asyncio
async def test_get_inbox_info_reports_deactivated_status(get_tool, fake_ctx, mock_wrapper, mock_config) -> None:
    """A deactivated inbox is reported as such in the restricted projection."""
    mock_wrapper.client.inboxes.get = AsyncMock(
        return_value={
            "inbox_id": mock_config.inbox_id,
            "display_name": "agent",
            "status": "deactivated",
            "created_at": "2026-10-31T12:00:00Z",
            "updated_at": "2026-11-01T12:00:00Z",
        }
    )

    result = await get_tool("mail_get_inbox_info")(fake_ctx)

    parsed = json.loads(result)
    assert parsed["status"] == "deactivated"
    assert "email" not in parsed
    assert "inbox_id" not in parsed


@pytest.mark.asyncio
async def test_get_inbox_info_returns_error_on_exception(get_tool, fake_ctx, mock_wrapper) -> None:
    mock_wrapper.client.inboxes.get = AsyncMock(side_effect=ApiError(status_code=404, body="missing"))
    result = await get_tool("mail_get_inbox_info")(fake_ctx)
    parsed = json.loads(result)
    assert parsed["status"] == "error"
    assert parsed["code"] == 404


# --- mail_update_inbox ---


@pytest.mark.asyncio
async def test_update_inbox_with_display_name(get_tool, fake_ctx, mock_wrapper, mock_config) -> None:
    mock_wrapper.client.inboxes.update = AsyncMock(return_value={"id": mock_config.inbox_id})
    result = await get_tool("mail_update_inbox")(fake_ctx, display_name="Agent Bot")
    # SDK-level retries are disabled: a PATCH has no idempotency key.
    mock_wrapper.client.inboxes.update.assert_awaited_once_with(
        inbox_id=mock_config.inbox_id,
        display_name="Agent Bot",
        request_options={"max_retries": 0},
    )
    # The response is projected: unknown extras are dropped.
    assert json.loads(result) == {"status": "active"}


@pytest.mark.asyncio
async def test_update_inbox_without_display_name_or_metadata(get_tool, fake_ctx, mock_wrapper) -> None:
    """Bug D: empty-body update must be rejected locally with a clear error."""
    mock_wrapper.client.inboxes.update = AsyncMock(return_value={"id": "x"})
    result = await get_tool("mail_update_inbox")(fake_ctx)
    parsed = json.loads(result)
    assert parsed["status"] == "error"
    assert "display_name" in parsed["message"]
    assert "metadata" in parsed["message"]
    # The API must NOT be called with an empty body.
    mock_wrapper.client.inboxes.update.assert_not_called()


@pytest.mark.asyncio
async def test_update_inbox_with_metadata_only(get_tool, fake_ctx, mock_wrapper, mock_config) -> None:
    mock_wrapper.client.inboxes.update = AsyncMock(return_value={"id": mock_config.inbox_id})
    await get_tool("mail_update_inbox")(fake_ctx, metadata={"team": "ops"})
    mock_wrapper.client.inboxes.update.assert_awaited_once_with(
        inbox_id=mock_config.inbox_id,
        metadata={"team": "ops"},
        request_options={"max_retries": 0},
    )


@pytest.mark.asyncio
async def test_update_inbox_normalizes_display_name_whitespace(get_tool, fake_ctx, mock_wrapper, mock_config) -> None:
    """S3 suggestion: whitespace is trimmed/compressed before sending."""
    mock_wrapper.client.inboxes.update = AsyncMock(return_value={"id": mock_config.inbox_id})
    await get_tool("mail_update_inbox")(fake_ctx, display_name="  Nano   v2   MCP   ")
    mock_wrapper.client.inboxes.update.assert_awaited_once_with(
        inbox_id=mock_config.inbox_id,
        display_name="Nano v2 MCP",
        request_options={"max_retries": 0},
    )


# --- mail_list_inbox_events ---


@pytest.mark.asyncio
async def test_list_inbox_events_default_limit(get_tool, fake_ctx, mock_wrapper, mock_config) -> None:
    mock_wrapper.client.inboxes.events.list = AsyncMock(return_value={"events": []})
    await get_tool("mail_list_inbox_events")(fake_ctx)
    mock_wrapper.client.inboxes.events.list.assert_awaited_once_with(
        inbox_id=mock_config.inbox_id,
        limit=mock_config.max_results,
    )


@pytest.mark.asyncio
async def test_list_inbox_events_caps_limit(get_tool, fake_ctx, mock_wrapper, mock_config) -> None:
    mock_wrapper.client.inboxes.events.list = AsyncMock(return_value={"events": []})
    await get_tool("mail_list_inbox_events")(fake_ctx, limit=99999)
    _, kwargs = mock_wrapper.client.inboxes.events.list.call_args
    assert kwargs["limit"] == 50  # MAX_RESULTS_CAP


@pytest.mark.asyncio
async def test_list_inbox_events_returns_error(get_tool, fake_ctx, mock_wrapper) -> None:
    mock_wrapper.client.inboxes.events.list = AsyncMock(side_effect=ApiError(status_code=429, body="slow"))
    result = await get_tool("mail_list_inbox_events")(fake_ctx)
    parsed = json.loads(result)
    assert parsed["status"] == "error"


# --- Hardening: metadata type-check ----------------------------------------


@pytest.mark.asyncio
async def test_update_inbox_rejects_non_dict_metadata(get_tool, fake_ctx, mock_wrapper) -> None:
    """``metadata`` must be a JSON object (dict); reject scalars and
    other shapes client-side so the LLM gets a clear hint instead of
    an opaque Pydantic ValidationError from the SDK.
    """
    mock_wrapper.client.inboxes.update = AsyncMock()
    result = await get_tool("mail_update_inbox")(fake_ctx, metadata="ops")
    parsed = json.loads(result)
    assert parsed["status"] == "error"
    assert "metadata" in parsed["message"].lower()
    assert "dict" in parsed["message"].lower() or "json object" in parsed["message"].lower()
    mock_wrapper.client.inboxes.update.assert_not_called()


@pytest.mark.asyncio
async def test_update_inbox_rejects_list_metadata(get_tool, fake_ctx, mock_wrapper) -> None:
    mock_wrapper.client.inboxes.update = AsyncMock()
    result = await get_tool("mail_update_inbox")(fake_ctx, metadata=["team", "ops"])
    parsed = json.loads(result)
    assert parsed["status"] == "error"
    mock_wrapper.client.inboxes.update.assert_not_called()


@pytest.mark.asyncio
async def test_update_inbox_accepts_dict_metadata(get_tool, fake_ctx, mock_wrapper, mock_config) -> None:
    """Happy path: a dict metadata passes the type check and reaches the SDK."""
    mock_wrapper.client.inboxes.update = AsyncMock(return_value={"id": mock_config.inbox_id})
    await get_tool("mail_update_inbox")(fake_ctx, metadata={"team": "ops"})
    mock_wrapper.client.inboxes.update.assert_awaited_once_with(
        inbox_id=mock_config.inbox_id,
        metadata={"team": "ops"},
        request_options={"max_retries": 0},
    )
