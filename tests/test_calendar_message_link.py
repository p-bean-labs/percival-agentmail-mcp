"""The link between an invitation and its calendar event (Fase 3).

§2.2 of the refactor plan: an invitation received by e-mail links to the
calendar event it created through the ``calendar_event_id`` of the message.
The link has to survive ``mail_list_messages`` and ``mail_read_message`` so
the caller can read the event afterwards — and the existing format of the
e-mail fencing must not change.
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

FENCE_START = AgentMailClientWrapper.CONTENT_FENCE_START
FENCE_END = AgentMailClientWrapper.CONTENT_FENCE_END

EVENT_ID = "3f8a2c1e-6b4d-4e9f-a7c2-5d1b8e0f9a36"

# A provider-shaped message that carries the link with an invitation.
MESSAGE_PAYLOAD = {
    "inbox_id": INBOX_ID,
    "thread_id": "thread_1",
    "message_id": "msg_invite_1",
    "labels": ["received"],
    "timestamp": "2026-10-01T09:00:00Z",
    "from": "someone@example.com",
    "to": [INBOX_ID],
    "subject": "Invitation: Weekly sync",
    "text": "You are invited to Weekly sync.",
    "calendar_event_id": EVENT_ID,
    "size": 128,
    "updated_at": "2026-10-01T09:00:00Z",
    "created_at": "2026-10-01T09:00:00Z",
}

MESSAGE_LIST_PAYLOAD = {
    "messages": [MESSAGE_PAYLOAD],
    "limit": 25,
    "count": 1,
    "has_more": False,
}


def _make_context() -> _FakeMCPContext:
    wrapper = AgentMailClientWrapper(api_key=API_KEY)
    config = ServerConfig(api_key=API_KEY, inbox_id=INBOX_ID)
    return _FakeMCPContext(LifespanContext(client=wrapper, config=config))


def _tool_fn(name: str) -> Callable[..., Awaitable[str]]:
    server = FastMCP("test-calendar-message-link")
    register_tools(server)
    return server._tool_manager._tools[name].fn


@pytest.mark.asyncio
async def test_list_messages_keeps_the_calendar_event_id() -> None:
    """The listing exposes the link so the event can be read afterwards."""
    ctx = _make_context()

    with respx.mock(base_url="https://api.agentmail.to") as rmock:
        route = rmock.get(path__regex=r"/v0/inboxes/[^/]+/messages$").respond(200, json=MESSAGE_LIST_PAYLOAD)
        result = await _tool_fn("mail_list_messages")(ctx)

        assert route.call_count == 1

    parsed = json.loads(result)
    message = parsed["messages"][0]
    assert message["calendar_event_id"] == EVENT_ID
    assert message["message_id"] == "msg_invite_1"


@pytest.mark.asyncio
async def test_read_message_keeps_the_calendar_event_id() -> None:
    """Reading the invitation keeps the link."""
    ctx = _make_context()

    with respx.mock(base_url="https://api.agentmail.to") as rmock:
        route = rmock.get(path__regex=r"/v0/inboxes/[^/]+/messages/[^/]+$").respond(200, json=MESSAGE_PAYLOAD)
        result = await _tool_fn("mail_read_message")(ctx, message_id="msg_invite_1")

        assert route.call_count == 1

    parsed = json.loads(result)
    assert parsed["calendar_event_id"] == EVENT_ID


@pytest.mark.asyncio
async def test_the_email_fencing_format_is_unchanged() -> None:
    """The Calendar work does not change how an e-mail body is fenced."""
    ctx = _make_context()

    with respx.mock(base_url="https://api.agentmail.to") as rmock:
        rmock.get(path__regex=r"/v0/inboxes/[^/]+/messages/[^/]+$").respond(200, json=MESSAGE_PAYLOAD)
        result = await _tool_fn("mail_read_message")(ctx, message_id="msg_invite_1")

    parsed = json.loads(result)
    body = parsed["text"]
    assert body.startswith(f"\n{FENCE_START}\n")
    assert body.endswith(f"\n{FENCE_END}\n")
    assert "You are invited to Weekly sync." in body
    # The link is an identifier: it is not fenced.
    assert parsed["calendar_event_id"] == EVENT_ID
