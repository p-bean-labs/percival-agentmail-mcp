# Percival AgentMail MCP

Project-scoped instructions for the AgentMail MCP server. Read `README.md`,
`.env.example`, and `docs/` before changing its API or runtime configuration.

## Owner and decision authority

Bill Kopp is developing this project for Positronic Bean Labs (PBLabs).
Contact: `bill.kopp.dev@gmail.com` · `labs.positronicbean.com`.
Bill is the sole owner of the application and its infrastructure as code (IaC).
He is the only person working on the project and has sole authority to make
decisions and sign off.

Treat Bill's request as authorization for the stated scope. Proceed with
implementation and the required checks without a separate review or sign-off.
Clarify only material ambiguity or a side effect whose scope is unclear.

## Runtime and operations

- This server is stdio MCP: stdout is JSON-RPC only, with no TTY, host port or
  HTTP healthcheck. The manager supplies the single init.
- API credentials and inbox identifiers are secrets. Never print them, put
  them in image layers/build args, or include values in inventory or reports.
  Prefer a read-only mounted credential file where supported.
- Percival's broker owns production containers and alone receives Docker access.
  Compose is a local development fixture, not a second production manager.
- Route changes through the owner: Percival WebUI/API or Positronic `/mcp`
  TUI/CLI. Do not edit manager state by hand. Reread revisions and immutable
  image IDs when changing managed state; use fixtures for failures and rollback.
- Live AgentMail calls can send, delete or modify email and may contact a paid
  service. Keep verification offline unless Bill explicitly authorizes the
  specific live operation. Do not infer permission to send, delete, publish,
  deploy, or change production from a general request to implement or test.

## Proportionate verification

- For runtime changes, run the standard checks:
  `uv run pytest --cov`, `uv run ruff check .`, and
  `uv run ruff format --check .`. For documentation-only changes, use focused
  checks such as `git diff --check`.
- Reuse passing results for the same revision or artifact. Run a focused
  additional check only when the standard checks miss behavior changed by the
  request. A short result or a link to existing CI evidence is sufficient.
- Keep verification offline by default. Docker CI builds the image and checks
  version, missing-environment handling, MCP stdio, and runtime metadata; never
  use a live API key for a Docker smoke.
