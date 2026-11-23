"""Generate the frozen public-contract fixture for the MCP surface.

Run from the repository root:

    uv run python scripts/write_public_contract.py

The fixture pins the 32 tools and the three prompts that the 0.5.0
candidate exposes. It is a *contract*, not a snapshot of an accident:
regenerating it is a deliberate act that belongs in the same commit as
the change that alters the public surface.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import pathlib

from percival_agentmail_mcp.server import create_server


async def collect() -> dict:
    server = create_server()
    tools = await server.list_tools()
    prompts = await server.list_prompts()
    return {
        "tool_names": sorted(tool.name for tool in tools),
        "prompt_names": sorted(prompt.name for prompt in prompts),
        "tools": {
            tool.name: {
                "description": tool.description,
                "input_schema": tool.inputSchema,
            }
            for tool in tools
        },
        "prompts": {
            prompt.name: {
                "description": prompt.description,
                "arguments": [
                    {
                        "name": argument.name,
                        "required": argument.required,
                        "description": argument.description,
                    }
                    for argument in prompt.arguments
                ],
            }
            for prompt in prompts
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        default="tests/fixtures/public_contract.json",
        help="path of the fixture to write",
    )
    args = parser.parse_args()

    payload = asyncio.run(collect())
    target = pathlib.Path(args.output)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {target} ({len(payload['tool_names'])} tools, {len(payload['prompt_names'])} prompts)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
