"""Tests for ``metadata`` support in ``mail_update_inbox``.

The AgentMail SDK pinned in ``uv.lock`` (2.0.26) exposes the ``metadata``
kwarg on ``inboxes.update``. These tests drive the **real** SDK against a
simulated HTTP endpoint and assert the JSON body that actually reaches the
wire.

The suite used to carry a compatibility shim that translated a
``TypeError: got an unexpected keyword argument 'metadata'`` (raised by
0.5.x wheels) into an actionable ``ValueError``. That shim is gone, so the
assertions here are strict: the PATCH must succeed and must carry exactly
the requested fields.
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

# A complete, provider-shaped inbox. ``Inbox`` requires ``pod_id``,
# ``inbox_id``, ``email``, ``created_at`` and ``updated_at``; the SDK
# parses the response strictly, so a partial payload would fail
# validation instead of exercising the success path.
INBOX_PAYLOAD = {
    "pod_id": "pod_1",
    "inbox_id": "agent@agentmail.to",
    "email": "agent@agentmail.to",
    "display_name": "Test Agent",
    "metadata": {"team": "ops"},
    "created_at": "2026-01-01T00:00:00Z",
    "updated_at": "2026-01-02T00:00:00Z",
}


def _make_fake_lifespan_context() -> LifespanContext:
    """Build a LifespanContext with a real wrapper (real underlying SDK)."""
    wrapper = AgentMailClientWrapper(api_key="am_test_12345678")
    config = ServerConfig(api_key="am_test_12345678", inbox_id="agent@agentmail.to")
    return LifespanContext(client=wrapper, config=config)


def _tool_fn() -> Callable[..., Awaitable[str]]:
    """Return the ``mail_update_inbox`` handler from a real FastMCP server."""
    server = FastMCP("test-metadata-passthrough")
    register_tools(server)
    return server._tool_manager._tools["mail_update_inbox"].fn


@pytest.mark.asyncio
async def test_metadata_passthrough_when_sdk_supports_it() -> None:
    """The installed SDK forwards ``metadata`` in the PATCH body.

    Verified against the real SDK through respx: the request must reach
    the upstream and the body must contain exactly ``metadata``.
    """
    wrapper = _make_fake_lifespan_context()
    mock_ctx = _FakeMCPContext(wrapper)

    with respx.mock(base_url="https://api.agentmail.to") as rmock:
        route = rmock.patch(url__regex=r"/v0/inboxes/[^/]+$").respond(200, json=INBOX_PAYLOAD)

        tool = _tool_fn()
        result = await tool(mock_ctx, metadata={"team": "ops"})

        assert route.call_count == 1
        request = route.calls[0].request
        assert request.method == "PATCH"
        body = json.loads(request.content.decode())
        assert body == {"metadata": {"team": "ops"}}

    parsed = json.loads(result)
    assert parsed["inbox_id"] == "agent@agentmail.to"
    assert parsed["metadata"] == {"team": "ops"}


@pytest.mark.asyncio
async def test_metadata_is_sent_alongside_display_name() -> None:
    """``display_name`` and ``metadata`` travel in the same PATCH."""
    wrapper = _make_fake_lifespan_context()
    mock_ctx = _FakeMCPContext(wrapper)

    with respx.mock(base_url="https://api.agentmail.to") as rmock:
        route = rmock.patch(url__regex=r"/v0/inboxes/[^/]+$").respond(200, json=INBOX_PAYLOAD)

        tool = _tool_fn()
        await tool(mock_ctx, display_name="New Name", metadata={"team": "ops"})

        assert route.call_count == 1
        body = json.loads(route.calls[0].request.content.decode())
        assert body == {"display_name": "New Name", "metadata": {"team": "ops"}}


@pytest.mark.asyncio
async def test_metadata_patch_is_sent_once() -> None:
    """A successful PATCH must not be retried or duplicated.

    The SDK retries 408/409/429/5xx by default; a 200 must produce
    exactly one upstream request.
    """
    wrapper = _make_fake_lifespan_context()
    mock_ctx = _FakeMCPContext(wrapper)

    with respx.mock(base_url="https://api.agentmail.to") as rmock:
        route = rmock.patch(url__regex=r"/v0/inboxes/[^/]+$").respond(200, json=INBOX_PAYLOAD)

        tool = _tool_fn()
        await tool(mock_ctx, metadata={"team": "ops"})

        assert route.call_count == 1


@pytest.mark.asyncio
async def test_upstream_failure_carries_tool_name_and_stays_sanitized() -> None:
    """An upstream failure must surface as a sanitized error envelope.

    The envelope keeps the HTTP code and the tool name so the LLM can
    react, and never echoes the raw upstream body verbatim.
    """
    wrapper = _make_fake_lifespan_context()
    mock_ctx = _FakeMCPContext(wrapper)

    with respx.mock(base_url="https://api.agentmail.to") as rmock:
        rmock.patch(url__regex=r"/v0/inboxes/[^/]+$").respond(400, json={"message": "synthetic upstream rejection"})

        tool = _tool_fn()
        result = await tool(mock_ctx, metadata={"team": "ops"})

    parsed = json.loads(result)
    assert parsed["status"] == "error"
    assert parsed["code"] == 400
    assert parsed.get("tool") == "update_inbox"
    # The API key must never leak into the envelope.
    assert "am_test_12345678" not in json.dumps(parsed)
