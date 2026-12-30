"""Contract tests for the destination guard of the shared publish workflow.

The guard decides whether a release may publish a version tag into a
Docker Hub repository. Every MCP publisher calls the same workflow, so its
verdict has to be unambiguous: an error from the registry is never read as
the absence of a tag.

The registry answers a manifest request for a public repository with
MANIFEST_UNKNOWN when the tag is absent, and with UNAUTHORIZED when the
repository is private or missing. Only the first proves an absence.

The tests drive the very script the workflow hands to the interpreter.
The script is extracted from the workflow file, so the tested artifact is
the deployed one.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import textwrap
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = REPO_ROOT / ".github/workflows/publish-mcp-dockerhub.yml"
GUARD_STEP = "Guard the destination registry"
PUSH_STEP = "Push the gated candidate"


def _workflow_text() -> str:
    return WORKFLOW.read_text(encoding="utf-8")


def _step_block(text: str, name: str) -> str:
    """Return the YAML block of one named step."""
    marker = f"      - name: {name}\n"
    assert marker in text, f"the workflow must define the step {name!r}"
    start = text.index(marker)
    rest = text[start + len(marker) :]
    end = rest.find("\n      - name: ")
    return rest[:end] if end != -1 else rest


def _guard_source() -> str:
    """Extract the guard script the workflow hands to the interpreter."""
    block = _step_block(_workflow_text(), GUARD_STEP)
    lines = block.splitlines()
    begin = next(index for index, line in enumerate(lines) if line.strip() == "python3 - <<'PYTHON'")
    end = next(index for index, line in enumerate(lines[begin + 1 :], begin + 1) if line.strip() == "PYTHON")
    return textwrap.dedent("\n".join(lines[begin + 1 : end]))


def _scenario(
    *,
    token_status: int = 200,
    auth_manifest: int = 404,
    auth_code: str = "MANIFEST_UNKNOWN",
    anonymous_manifest: int = 404,
    anonymous_code: str = "MANIFEST_UNKNOWN",
) -> dict[str, Any]:
    """Describe the answers a registry gives for one test."""
    return {
        "token_status": token_status,
        "auth_manifest": auth_manifest,
        "auth_code": auth_code,
        "anonymous_manifest": anonymous_manifest,
        "anonymous_code": anonymous_code,
    }


@pytest.fixture
def registry() -> Iterator[dict[str, Any]]:
    """Serve a registry that answers exactly what a scenario prescribes."""
    state: dict[str, Any] = {"scenario": _scenario()}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args: Any) -> None:
            """Keep the test output clean."""

        def _reply(self, status: int, payload: dict[str, Any]) -> None:
            body = json.dumps(payload).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:  # noqa: N802 - the name comes from the base class
            scenario = state["scenario"]
            path = self.path.split("?", 1)[0]
            if path == "/token":
                if scenario["token_status"] != 200:
                    self._reply(scenario["token_status"], {"message": "denied"})
                    return
                authorized = "Authorization" in self.headers
                self._reply(200, {"access_token": "auth-token" if authorized else "anonymous-token"})
                return
            if "/manifests/" in path:
                header = self.headers.get("Authorization", "")
                authenticated = header.endswith("auth-token")
                status = scenario["auth_manifest"] if authenticated else scenario["anonymous_manifest"]
                code = scenario["auth_code"] if authenticated else scenario["anonymous_code"]
                if status == 200:
                    self._reply(200, {"schemaVersion": 2})
                    return
                self._reply(status, {"errors": [{"code": code, "message": "unknown manifest"}]})
                return
            self._reply(404, {"errors": [{"code": "UNSUPPORTED", "message": "unexpected path"}]})

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address[0], server.server_address[1]
    state["base_url"] = f"http://{host}:{port}"
    try:
        yield state
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=10)


def _run_guard(
    tmp_path: Path,
    registry: dict[str, Any],
    *,
    repository: str = "docker.io/pbeanlabs/percival",
    version: str = "1.2.3",
) -> subprocess.CompletedProcess[str]:
    """Run the guard exactly as the workflow runs it."""
    script = tmp_path / "guard.py"
    script.write_text(_guard_source() + "\n", encoding="utf-8")
    env = dict(os.environ)
    env.update(
        {
            "IMAGE_REPO": repository,
            "VERSION": version,
            "DOCKERHUB_USERNAME": "pbeanlabs",
            "DOCKERHUB_TOKEN": "a-token",
            "REGISTRY_BASE_URL": registry["base_url"],
            "REGISTRY_TOKEN_URL": f"{registry['base_url']}/token",
            "REGISTRY_RETRY_SECONDS": "0",
        }
    )
    return subprocess.run(
        [sys.executable, str(script)],
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )


def test_guard_passes_on_a_public_repository_without_the_tag(tmp_path: Path, registry: dict[str, Any]) -> None:
    """The ordinary case: a public repository and a version tag nobody published."""
    result = _run_guard(tmp_path, registry)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "registry guard passed" in result.stdout


def test_guard_refuses_a_tag_that_already_exists(tmp_path: Path, registry: dict[str, Any]) -> None:
    """Published bytes are never overwritten by a second release."""
    registry["scenario"] = _scenario(auth_manifest=200)
    result = _run_guard(tmp_path, registry)
    assert result.returncode == 1
    assert "already exists" in result.stdout


def test_guard_refuses_a_tag_that_appears_between_the_two_probes(tmp_path: Path, registry: dict[str, Any]) -> None:
    """A tag published while the guard reads the destination is still refused."""
    registry["scenario"] = _scenario(anonymous_manifest=200)
    result = _run_guard(tmp_path, registry)
    assert result.returncode == 1
    assert "already exists" in result.stdout


def test_guard_refuses_a_repository_that_is_missing_or_private(tmp_path: Path, registry: dict[str, Any]) -> None:
    """An anonymous reader gets no manifest scope when the repository is not public."""
    registry["scenario"] = _scenario(anonymous_manifest=401, anonymous_code="UNAUTHORIZED")
    result = _run_guard(tmp_path, registry)
    assert result.returncode == 1
    assert "not readable without credentials" in result.stdout


def test_guard_refuses_credentials_that_cannot_read(tmp_path: Path, registry: dict[str, Any]) -> None:
    """Credentials that the registry refuses stop the release."""
    registry["scenario"] = _scenario(auth_manifest=401, auth_code="UNAUTHORIZED")
    result = _run_guard(tmp_path, registry)
    assert result.returncode == 1
    assert "credentials cannot read" in result.stdout


def test_guard_refuses_an_inconclusive_registry_answer(tmp_path: Path, registry: dict[str, Any]) -> None:
    """A server error is not an absence."""
    registry["scenario"] = _scenario(anonymous_manifest=500, anonymous_code="INTERNAL_ERROR")
    result = _run_guard(tmp_path, registry)
    assert result.returncode == 1
    assert "inconclusive" in result.stdout


def test_guard_refuses_a_missing_code_that_is_not_manifest_unknown(tmp_path: Path, registry: dict[str, Any]) -> None:
    """Only MANIFEST_UNKNOWN proves that the tag is absent."""
    registry["scenario"] = _scenario(anonymous_manifest=404, anonymous_code="NAME_UNKNOWN")
    result = _run_guard(tmp_path, registry)
    assert result.returncode == 1
    assert "inconclusive" in result.stdout


def test_guard_refuses_rejected_credentials(tmp_path: Path, registry: dict[str, Any]) -> None:
    """Credentials that the registry refuses to exchange for a token stop the release."""
    registry["scenario"] = _scenario(token_status=401)
    result = _run_guard(tmp_path, registry)
    assert result.returncode == 1
    assert "refused the token request" in result.stdout


def test_guard_runs_before_the_push_inside_the_serialized_workflow() -> None:
    """The check and the push share one serialized window per image."""
    text = _workflow_text()
    assert "group: mcp-dockerhub-${{ inputs.image }}" in text
    assert "cancel-in-progress: false" in text
    assert text.index(GUARD_STEP) < text.index(PUSH_STEP)


def test_guard_only_accepts_an_explicit_manifest_unknown() -> None:
    """The deployed script keeps the unambiguous verdict it was written for."""
    source = _guard_source()
    assert "MANIFEST_UNKNOWN" in source
    assert "GuardError" in source
    assert "raise SystemExit(1)" in source


def test_guard_does_not_rely_on_the_tag_listing() -> None:
    """An empty repository answers NAME_UNKNOWN on the listing, like a missing one."""
    source = _guard_source()
    assert "tags/list" not in source
