"""Server entry point for Percival AgentMail MCP.

Manages the AgentMail client lifecycle via FastMCP's lifespan hook:

- On startup: build the client, run a health check (HIGH-03), yield a
  ``LifespanContext``.
- On shutdown: close the underlying ``httpx.AsyncClient`` to drain
  connections cleanly (HIGH-03).

Two invariants are enforced for the managed stdio profile:

- stdout carries JSON-RPC only, and every startup failure is sanitized:
  no provider body, no request URL and therefore no inbox identifier
  reaches stderr.
- A startup failure, SIGINT and SIGTERM end the process even while the
  MCP client keeps stdin open (see ``_StdinLines``).
"""

import argparse
import logging
import os
import signal
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import anyio
from agentmail.core.api_error import ApiError
from mcp.server.fastmcp import FastMCP
from mcp.server.stdio import stdio_server

from percival_agentmail_mcp import __version__
from percival_agentmail_mcp.client import AgentMailClientWrapper, with_retry
from percival_agentmail_mcp.config import load_config
from percival_agentmail_mcp.lifespan import LifespanContext
from percival_agentmail_mcp.prompts import register_prompts
from percival_agentmail_mcp.tools import register_tools

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
# HTTP client logs can include URLs with the inbox ID in the path.
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)
logger = logging.getLogger("percival_agentmail_mcp")
SIGNAL_DRAIN_SECONDS = 2
SHUTDOWN_TIMEOUT_SECONDS = 5

# Worst-case shutdown bound: the in-flight drain window plus the bounded
# pool close. A launcher must give the container more than this before
# escalating to SIGKILL.
SHUTDOWN_BOUND_SECONDS = SIGNAL_DRAIN_SECONDS + SHUTDOWN_TIMEOUT_SECONDS

# Startup hints by HTTP status. They classify the failure for the
# launcher without naming any configured value.
STARTUP_STATUS_HINTS: dict[int, str] = {
    401: "The API key was refused by the provider.",
    403: "The API key is not allowed to read the configured inbox.",
    404: "The configured inbox was not found.",
    429: "The provider rate-limited the startup check.",
}


def _startup_failure(status: int | None, *, transport: bool = False) -> RuntimeError:
    """Build the sanitized startup failure.

    The original exception is deliberately not chained: its message and
    traceback carry the request URL (which contains the inbox
    identifier) and the provider body, and stderr is collected by the
    container owner.
    """
    if transport:
        return RuntimeError(
            "Cannot reach AgentMail API at startup. Verify the network egress and the AgentMail configuration."
        )
    detail = f" (HTTP {status})" if status is not None else ""
    hint = STARTUP_STATUS_HINTS.get(status or 0, "")
    message = f"Cannot reach AgentMail API at startup{detail}."
    if hint:
        message = f"{message} {hint}"
    return RuntimeError(f"{message} Verify AGENTMAIL_API_KEY and AGENTMAIL_INBOX_ID.")


class _StdinLines:
    """Cancellation-safe async line reader for the process stdin.

    ``stdio_server`` defaults to ``anyio.wrap_file``, which reads in a
    worker thread without ``abandon_on_cancel``. Cancelling the transport
    while the MCP client keeps stdin open then blocks until that pending
    read returns, which never happens: a startup failure or a SIGTERM
    leaves the container running instead of exiting. Reading the
    descriptor directly keeps the transport cancellable, keeps stdout
    exclusive to the protocol and avoids a thread that outlives the
    process.
    """

    def __init__(self, fd: int = 0) -> None:
        self._fd = fd
        self._buffer = b""
        self._stop = anyio.Event()

    def stop(self) -> None:
        """End the reader so the transport can exit while stdin stays open."""
        self._stop.set()

    async def _read_chunk(self) -> bytes:
        if self._stop.is_set():
            return b""
        read_fd = True
        try:
            async with anyio.create_task_group() as task_group:

                async def watch_stop() -> None:
                    await self._stop.wait()
                    task_group.cancel_scope.cancel()

                async def watch_fd() -> None:
                    nonlocal read_fd
                    try:
                        await anyio.wait_readable(self._fd)
                    except (OSError, NotImplementedError):
                        read_fd = False
                    task_group.cancel_scope.cancel()

                task_group.start_soon(watch_stop)
                task_group.start_soon(watch_fd)
        except BaseException:
            if self._stop.is_set():
                return b""
            raise
        if self._stop.is_set() or not read_fd:
            if not read_fd and not self._stop.is_set():
                try:
                    return os.read(self._fd, 65536)
                except OSError:
                    return b""
            return b""
        try:
            return os.read(self._fd, 65536)
        except OSError:
            return b""

    async def __aiter__(self) -> AsyncIterator[str]:
        while True:
            while b"\n" not in self._buffer:
                chunk = await self._read_chunk()
                if not chunk:
                    if self._buffer:
                        line, self._buffer = self._buffer, b""
                        yield line.decode("utf-8", errors="replace")
                    return
                self._buffer += chunk
            line, _, self._buffer = self._buffer.partition(b"\n")
            yield (line + b"\n").decode("utf-8", errors="replace")


class AgentMailFastMCP(FastMCP):
    """FastMCP stdio transport with graceful signal-driven lifespan shutdown."""

    async def run_stdio_async(self) -> None:
        # mcp 1.30.0's stdio_server waits for its stdin reader to finish on
        # context exit and does not cancel it. With the client still holding
        # stdin open, a startup failure or a signal would leave the container
        # running. Closing our read end unblocks that reader so the transport
        # can exit; the client's write end is unaffected.
        stdin = _StdinLines()
        async with stdio_server(stdin=stdin) as (read_stream, write_stream):
            try:
                await self._run_until_stopped(read_stream, write_stream)
            finally:
                stdin.stop()

    async def _run_until_stopped(self, read_stream: object, write_stream: object) -> None:
        async with anyio.create_task_group() as task_group:

            async def serve() -> None:
                try:
                    await self._mcp_server.run(
                        read_stream,
                        write_stream,
                        self._mcp_server.create_initialization_options(),
                    )
                finally:
                    task_group.cancel_scope.cancel()

            async def watch_termination_signals() -> None:
                with anyio.open_signal_receiver(signal.SIGINT, signal.SIGTERM) as signals:
                    logger.info("Termination signal handlers active")
                    async for received_signal in signals:
                        logger.info(
                            "Received %s; allowing up to %s seconds for in-flight work",
                            received_signal.name,
                            SIGNAL_DRAIN_SECONDS,
                        )
                        await anyio.sleep(SIGNAL_DRAIN_SECONDS)
                        logger.info("Shutdown grace window ended; cancelling remaining MCP work")
                        task_group.cancel_scope.cancel()
                        return

            task_group.start_soon(serve)
            task_group.start_soon(watch_termination_signals)


async def _close_client_bounded(wrapper: AgentMailClientWrapper) -> None:
    """Close the HTTP pool despite cancellation, with a hard upper bound."""
    with anyio.CancelScope(shield=True):
        with anyio.move_on_after(SHUTDOWN_TIMEOUT_SECONDS) as timeout_scope:
            try:
                await wrapper.aclose()
            except Exception as exc:
                logger.warning("Error while closing AgentMail client (%s)", type(exc).__name__)
        if timeout_scope.cancel_called:
            logger.warning("Timed out closing AgentMail client after %s seconds", SHUTDOWN_TIMEOUT_SECONDS)


@asynccontextmanager
async def server_lifespan(server: FastMCP) -> AsyncIterator[LifespanContext]:
    """Manage the AgentMail client lifecycle.

    - Validates connectivity on startup via ``mail_get_inbox_info``
      (with retry/backoff for transient failures).
    - Closes the underlying ``httpx.AsyncClient`` on shutdown (HIGH-03).
    """
    config = load_config()
    wrapper = AgentMailClientWrapper(api_key=config.api_key, timeout=config.timeout)
    logger.info("Initializing AgentMail MCP server")

    # LOW-08: validar saúde do cliente no startup, com retry/backoff para
    # tolerar instabilidades transitórias (429/5xx).
    try:
        await with_retry(
            lambda: wrapper.client.inboxes.get(inbox_id=config.inbox_id),
        )
        logger.info("AgentMail health check OK")
    except ApiError as e:
        status = e.status_code if isinstance(e.status_code, int) else None
        logger.error("AgentMail health check failed (HTTP %s)", status if status is not None else "unknown")
        await _close_client_bounded(wrapper)
        raise _startup_failure(status) from None
    except Exception as exc:
        logger.error("Unexpected error during AgentMail health check (%s)", type(exc).__name__)
        await _close_client_bounded(wrapper)
        raise _startup_failure(None, transport=True) from None

    try:
        yield LifespanContext(client=wrapper, config=config)
    finally:
        logger.info("Shutting down AgentMail MCP server...")
        # HIGH-03: fechar explicitamente para drenar conexões
        await _close_client_bounded(wrapper)


def create_server(debug: bool = False) -> FastMCP:
    """Create and configure the MCP server."""
    if debug:
        logger.setLevel(logging.DEBUG)

    server = AgentMailFastMCP(
        "percival-agentmail",
        lifespan=server_lifespan,
    )
    register_tools(server)
    register_prompts(server)
    return server


def main() -> None:
    """Run the AgentMail MCP server."""
    parser = argparse.ArgumentParser(description="Percival AgentMail MCP Server")
    parser.add_argument("--debug", action="store_true", help="Enable debug logging")
    parser.add_argument("--version", action="store_true", help="Show version and exit")
    args = parser.parse_args()

    if args.version:
        print(f"Percival AgentMail MCP Server version {__version__}")
        return

    server = create_server(args.debug)
    logger.info("Starting server...")
    try:
        server.run()
    except Exception as exc:
        logger.error("AgentMail MCP server stopped unexpectedly (%s)", type(exc).__name__)
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
