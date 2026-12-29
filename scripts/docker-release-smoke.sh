#!/usr/bin/env bash
# Release checks shared by the build runner and the anonymous pull runner.
set -euo pipefail
image=${1:?usage: docker-release-smoke.sh IMAGE VERSION}
version=${2:?usage: docker-release-smoke.sh IMAGE VERSION}

output=$(docker run --rm "$image" --version)
printf '%s\n' "$output"
grep -Fq "Percival AgentMail MCP Server version $version" <<< "$output"

python3 scripts/docker-ci-conformance.py \
  --image "$image" \
  --mock-agentmail \
  --secret-file AGENTMAIL_API_KEY=ci-synthetic-api-key \
  --secret-file AGENTMAIL_INBOX_ID=ci-agent@agentmail.to \
  --expected-tool mail_get_status \
  --expected-tool mail_get_calendar \
  --expected-tool mail_list_calendar_events \
  --expected-tool mail_list_calendar_agenda \
  --expected-tool mail_get_calendar_event \
  --expected-tool mail_create_calendar_event \
  --expected-tool mail_update_calendar_event \
  --expected-tool mail_delete_calendar_event \
  --expected-tool mail_respond_to_calendar_event \
  --safe-tool mail_get_status \
  --expected-uid 1000 \
  --compose-service server

if output=$(docker run --rm "$image" 2>&1); then
  echo "Expected non-zero exit when configuration is missing." >&2
  exit 1
fi
grep -Fq 'Missing or invalid AgentMail configuration' <<< "$output"

test "$(docker run --rm --network=none --entrypoint id "$image" -g)" = 1000
test "$(docker image inspect "$image" --format '{{json .Config.ExposedPorts}}')" = null
test "$(docker image inspect "$image" --format '{{json .Config.Healthcheck}}')" = null
