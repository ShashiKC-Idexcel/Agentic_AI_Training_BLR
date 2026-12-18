#!/usr/bin/env bash
# Start the capstone locally: MCP server on :8000, agent on :8080. Ctrl+C stops both.
# Needs: aws sso login --profile poc-agents (for Bedrock) and a fresh TENANT_TOKEN in the bootcamp .env.
set -euo pipefail
CAP="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BOOT="$(cd "${CAP}/../../.." && pwd)"
PY="${BOOT}/.venv/bin/python"
set -a; source "${CAP}/config.env"; set +a                       # LOS_API_BASE_URL for the MCP tools
export MCP_PORT="${MCP_PORT:-8000}" AGENT_PORT="${AGENT_PORT:-8080}"   # override if a port is busy

for port in ${MCP_PORT} ${AGENT_PORT}; do
  if lsof -nP -iTCP:${port} -sTCP:LISTEN >/dev/null 2>&1; then echo "port ${port} is busy - stop that process first" >&2; exit 1; fi
done

cleanup() { kill "${MCP_PID:-}" "${AGENT_PID:-}" 2>/dev/null || true; }
trap cleanup EXIT INT TERM

echo "==> MCP server   http://localhost:${MCP_PORT}/mcp   (log: /tmp/team4_mcp.log)"
(cd "${CAP}/mcp" && exec "${PY}" server.py) > /tmp/team4_mcp.log 2>&1 &
MCP_PID=$!
for _ in $(seq 1 30); do lsof -nP -iTCP:${MCP_PORT} -sTCP:LISTEN >/dev/null 2>&1 && break; sleep 1; done

echo "==> Agent        http://localhost:${AGENT_PORT}/invocations   (log: /tmp/team4_agent.log)"
(cd "${CAP}" && exec "${PY}" local/local_agent.py) > /tmp/team4_agent.log 2>&1 &
AGENT_PID=$!
for _ in $(seq 1 60); do lsof -nP -iTCP:${AGENT_PORT} -sTCP:LISTEN >/dev/null 2>&1 && break; sleep 1; done
lsof -nP -iTCP:${AGENT_PORT} -sTCP:LISTEN >/dev/null 2>&1 || { echo "agent did not start - see /tmp/team4_agent.log" >&2; tail -20 /tmp/team4_agent.log >&2; exit 1; }

echo "==> Ready. In another terminal:"
echo "    LOCAL_AGENT_URL=http://localhost:${AGENT_PORT}/invocations python local/local_invoke.py \"List the covenants for entity XYZ0119427C\""
wait
