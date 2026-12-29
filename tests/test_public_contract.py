"""The public contract of the 0.5.0 candidate: 32 tools, three prompts.

Phase 5 of the refactor plan turns the MCP surface into a *frozen*
contract rather than an emergent property of the code:

- the 24 tools that existed before the Calendar work keep their names,
  their descriptions and their input schemas byte for byte;
- the eight Calendar tools of this phase are pinned the same way;
- the three prompts keep their names, their descriptions and their
  arguments;
- the documentation, the version and the deployment metadata describe
  that same surface.

The fixture ``tests/fixtures/public_contract.json`` holds the frozen
surface. It is regenerated on purpose with
``uv run python scripts/write_public_contract.py``, and a regeneration
belongs in the same commit as the change that alters the surface.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from tests.tools._fixtures import *  # noqa: F401,F403

REPO_ROOT = Path(__file__).resolve().parent.parent
FIXTURE = REPO_ROOT / "tests" / "fixtures" / "public_contract.json"
README = REPO_ROOT / "README.md"
CHANGELOG = REPO_ROOT / "CHANGELOG.md"
PYPROJECT = REPO_ROOT / "pyproject.toml"
UV_LOCK = REPO_ROOT / "uv.lock"
SERVER_JSON = REPO_ROOT / "docs" / "mcp" / "percival-agentmail-mcp" / "server.json"
PBLABS_YAML = REPO_ROOT / "docs" / "mcp" / "percival-agentmail-mcp" / "pblabs.app.yaml"
CI_WORKFLOW = REPO_ROOT / ".github" / "workflows" / "ci.yml"

VERSION = "0.5.1"

# The eight Calendar tools of this phase (§4.2 of the refactor plan).
CALENDAR_TOOLS = (
    "mail_get_calendar",
    "mail_list_calendar_events",
    "mail_list_calendar_agenda",
    "mail_get_calendar_event",
    "mail_create_calendar_event",
    "mail_update_calendar_event",
    "mail_delete_calendar_event",
    "mail_respond_to_calendar_event",
)

# The parameters each Calendar tool must expose, and the ones that must
# be required. The mutation tools carry their opt-in flags with a
# ``false`` default: nobody is emailed unless the caller asks for it.
CALENDAR_REQUIRED = {
    "mail_get_calendar": (),
    "mail_list_calendar_events": (),
    "mail_list_calendar_agenda": (),
    "mail_get_calendar_event": ("event_id",),
    "mail_create_calendar_event": ("title", "start", "end"),
    "mail_update_calendar_event": ("event_id",),
    "mail_delete_calendar_event": ("event_id",),
    "mail_respond_to_calendar_event": ("event_id", "status"),
}

CALENDAR_FALSE_DEFAULTS = {
    "mail_create_calendar_event": ("send_invites",),
    "mail_update_calendar_event": ("send_invites",),
    "mail_delete_calendar_event": ("send_invites",),
    "mail_respond_to_calendar_event": ("send_reply",),
}


@pytest.fixture(scope="module")
def contract() -> dict:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def server():
    """A real server with the tools and the prompts registered.

    The fixture is synchronous on purpose: the test awaits
    ``list_tools()`` / ``list_prompts()`` in its own event loop, which
    keeps the fixture independent of the pytest-asyncio loop scope.
    """
    from mcp.server.fastmcp import FastMCP

    from percival_agentmail_mcp.prompts import register_prompts
    from percival_agentmail_mcp.tools import register_tools

    instance = FastMCP("percival-agentmail-contract")
    register_tools(instance)
    register_prompts(instance)
    return instance


# ---------------------------------------------------------------------------
# The frozen surface
# ---------------------------------------------------------------------------


async def test_the_surface_has_thirty_two_tools_and_three_prompts(server, contract) -> None:
    tools = await server.list_tools()
    prompts = await server.list_prompts()

    assert len(tools) == 32
    assert len(prompts) == 3
    assert sorted(tool.name for tool in tools) == contract["tool_names"]
    assert sorted(prompt.name for prompt in prompts) == contract["prompt_names"]


async def test_every_tool_keeps_its_frozen_description_and_schema(server, contract) -> None:
    """The 24 older tools and the 8 Calendar tools are both pinned."""
    tools = {tool.name: tool for tool in await server.list_tools()}

    assert set(tools) == set(contract["tools"])
    for name, frozen in contract["tools"].items():
        tool = tools[name]
        assert tool.description == frozen["description"], f"the description of {name} changed"
        assert tool.inputSchema == frozen["input_schema"], f"the input schema of {name} changed"


async def test_every_prompt_keeps_its_frozen_description_and_arguments(server, contract) -> None:
    prompts = {prompt.name: prompt for prompt in await server.list_prompts()}

    assert set(prompts) == set(contract["prompts"])
    for name, frozen in contract["prompts"].items():
        prompt = prompts[name]
        assert prompt.description == frozen["description"], f"the description of {name} changed"
        arguments = [
            {"name": argument.name, "required": argument.required, "description": argument.description}
            for argument in prompt.arguments
        ]
        assert arguments == frozen["arguments"], f"the arguments of {name} changed"


# ---------------------------------------------------------------------------
# The eight Calendar tools
# ---------------------------------------------------------------------------


async def test_the_eight_calendar_tools_are_exposed(server, contract) -> None:
    tools = {tool.name: tool for tool in await server.list_tools()}

    for name in CALENDAR_TOOLS:
        assert name in tools, f"{name} is missing from the public surface"

    # None of the Calendar names may shadow one of the 24 older tools.
    older = set(contract["tool_names"]) - set(CALENDAR_TOOLS)
    assert len(older) == 24
    assert not older & set(CALENDAR_TOOLS)


@pytest.mark.parametrize("tool_name", CALENDAR_TOOLS)
async def test_the_calendar_tools_keep_their_required_parameters(server, tool_name) -> None:
    tools = {tool.name: tool for tool in await server.list_tools()}
    schema = tools[tool_name].inputSchema

    assert sorted(schema.get("required", [])) == sorted(CALENDAR_REQUIRED[tool_name])


@pytest.mark.parametrize("tool_name", sorted(CALENDAR_FALSE_DEFAULTS))
async def test_the_email_opt_in_flags_default_to_false(server, tool_name) -> None:
    """Nobody is emailed unless the caller asks for it."""
    tools = {tool.name: tool for tool in await server.list_tools()}
    properties = tools[tool_name].inputSchema["properties"]

    for flag in CALENDAR_FALSE_DEFAULTS[tool_name]:
        assert flag in properties, f"{tool_name} must expose {flag}"
        assert properties[flag].get("default") is False, f"{tool_name}.{flag} must default to false"


async def test_the_calendar_tools_name_their_permission(server) -> None:
    """The description of each Calendar tool names the permission it needs."""
    tools = {tool.name: tool for tool in await server.list_tools()}
    expected = {
        "mail_get_calendar": "calendar_read",
        "mail_list_calendar_events": "calendar_event_read",
        "mail_list_calendar_agenda": "calendar_event_read",
        "mail_get_calendar_event": "calendar_event_read",
        "mail_create_calendar_event": "calendar_event_create",
        "mail_update_calendar_event": "calendar_event_update",
        "mail_delete_calendar_event": "calendar_event_delete",
        "mail_respond_to_calendar_event": "calendar_event_update",
    }

    for name, permission in expected.items():
        assert permission in tools[name].description, f"{name} must name the {permission} permission"


# ---------------------------------------------------------------------------
# The documentation and the metadata describe the same candidate
# ---------------------------------------------------------------------------


def test_the_readme_documents_every_tool(contract) -> None:
    readme = README.read_text(encoding="utf-8")

    for name in contract["tool_names"]:
        assert name in readme, f"the README must document {name}"


def test_the_readme_states_the_version() -> None:
    readme = README.read_text(encoding="utf-8")

    assert f"**Version {VERSION}**" in readme


def test_the_changelog_has_the_release() -> None:
    changelog = CHANGELOG.read_text(encoding="utf-8")

    assert f"## [{VERSION}]" in changelog


def test_the_version_is_aligned_everywhere() -> None:
    pyproject = PYPROJECT.read_text(encoding="utf-8")
    assert f'version = "{VERSION}"' in pyproject

    lock = UV_LOCK.read_text(encoding="utf-8")
    project_block = re.search(
        r'\[\[package\]\]\nname = "percival-agentmail-mcp"\nversion = "([^"]+)"',
        lock,
    )
    assert project_block, "the lock must carry the project entry"
    assert project_block.group(1) == VERSION

    # ``docs/mcp`` holds operator-only catalog drafts that the public
    # checkout does not carry (see .gitignore). The copy that ships is
    # validated in pblabs-mcp-index, so this half of the alignment only
    # runs where the drafts exist.
    if not (SERVER_JSON.exists() and PBLABS_YAML.exists()):
        pytest.skip("operator-only distribution metadata is absent from this checkout")

    server_json = json.loads(SERVER_JSON.read_text(encoding="utf-8"))
    assert server_json["version"] == VERSION
    package = server_json["packages"][0]
    assert package["version"] == VERSION
    assert package["identifier"].endswith(f":{VERSION}")

    pblabs = PBLABS_YAML.read_text(encoding="utf-8")
    assert re.search(rf'^version: "{re.escape(VERSION)}"$', pblabs, re.MULTILINE)


def test_the_ci_smoke_requires_the_calendar_tools() -> None:
    """The container smoke must fail if a Calendar tool disappears."""
    workflow = CI_WORKFLOW.read_text(encoding="utf-8")

    for name in CALENDAR_TOOLS:
        assert f"--expected-tool {name}" in workflow, f"the CI smoke must require {name}"
    assert "--safe-tool mail_get_status" in workflow


def test_the_sdk_version_is_pinned() -> None:
    pyproject = PYPROJECT.read_text(encoding="utf-8")

    assert "agentmail>=2.0.26,<3.0.0" in pyproject
    lock = UV_LOCK.read_text(encoding="utf-8")
    assert re.search(r'name = "agentmail"\nversion = "2\.0\.26"', lock)


def test_the_plan_inventory_agrees_with_the_code() -> None:
    """The §4.2 table of the plan and the code name the same permissions."""
    from percival_agentmail_mcp.client import CALENDAR_TOOL_PERMISSIONS

    # The refactor plan is operator-only: the public checkout does not
    # carry ``docs/plans``, and the closed copy lives under ``closed/``.
    plan_path = next(
        (
            path
            for path in (
                REPO_ROOT / "docs" / "plans" / "2026-11-23-agentmail-2.0.26-refactor-plan.md",
                REPO_ROOT / "docs" / "plans" / "closed" / "2026-11-23-agentmail-2.0.26-refactor-plan.md",
            )
            if path.exists()
        ),
        None,
    )
    if plan_path is None:
        pytest.skip("the refactor plan is operator-only and absent from this checkout")

    plan = plan_path.read_text(encoding="utf-8")
    section = plan.split("### 4.2 Calendar", 1)[1].split("### 5.", 1)[0]

    rows = re.findall(r"^\|\s*`(mail_\w+)`\s*\|.*?\|\s*`(calendar[\w_]+)`\s*\|", section, re.MULTILINE)
    assert rows, "the plan must carry the §4.2 table of the Calendar tools"

    # The plan names the MCP tool; the code keys the permission by the
    # internal handler name.
    for mcp_name, permission in rows:
        handler = mcp_name.removeprefix("mail_")
        assert CALENDAR_TOOL_PERMISSIONS[handler] == permission, (
            f"the plan says {mcp_name} needs {permission}, the code says {CALENDAR_TOOL_PERMISSIONS[handler]}"
        )
    assert {f"mail_{name}" for name in CALENDAR_TOOL_PERMISSIONS} == set(CALENDAR_TOOLS)


@pytest.mark.asyncio
async def test_mail_get_version_reports_the_candidate_version(get_tool, fake_ctx) -> None:
    """The installed metadata and the tool agree with the declared version."""
    result = await get_tool("mail_get_version")(fake_ctx)
    payload = json.loads(result)

    assert payload["package_version"] == VERSION
    assert payload["server_name"] == "percival-agentmail-mcp"
