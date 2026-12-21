#!/usr/bin/env bash
# Build both zip packages for Linux ARM64, upload them under versioned keys, deploy the stack.
#
#   ./build_and_deploy.sh              build + upload + deploy
#   ./build_and_deploy.sh --no-deploy  build + upload only
#   ./build_and_deploy.sh --build-only build the zips into .build/ (no AWS calls)
#
# Adapted from cync-los-ai-agents-service/poc/build_and_deploy.sh. Read it before you run it.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BUILD="${BUILD_DIR:-/tmp/team-6-build}"

[[ -f "${HERE}/config.env" ]] || { echo "config.env missing: cp config.env.example config.env and fill it in" >&2; exit 1; }
set -a; source "${HERE}/config.env"; set +a

# Shared settings (role, model, guardrail, bucket, URLs) come from bootcamp.env at the bootcamp root;
# a value set in config.env wins. The file is optional; missing required values are reported below.
BOOT_ENV=""; d="${HERE}"
while [[ "${d}" != "/" ]]; do [[ -f "${d}/bootcamp.env" ]] && { BOOT_ENV="${d}/bootcamp.env"; break; }; d="$(dirname "${d}")"; done
if [[ -n "${BOOT_ENV}" ]]; then
  while IFS='=' read -r key value; do
    [[ "${key}" =~ ^[A-Z_][A-Z0-9_]*$ ]] || continue
    [[ -n "${!key:-}" ]] || export "${key}=${value}"
  done < "${BOOT_ENV}"
else
  echo "bootcamp.env not found above ${HERE} - using config.env and the environment only" >&2
fi

# Default: the cync-los-ai-agents-service checkout that contains cync-agent-bootcamp/
if [[ -z "${SERVICE_REPO:-}" ]]; then
  SERVICE_REPO="$(git -C "${HERE}" rev-parse --show-toplevel 2>/dev/null || true)"
fi
for v in TEAM_PREFIX AWS_REGION SERVICE_REPO; do
  [[ -n "${!v:-}" ]] || { echo "${v} is empty (config.env or bootcamp.env)" >&2; exit 1; }
done
COMMON="${SERVICE_REPO}/shared/python/los_agents_common"
[[ -d "${COMMON}" ]] || { echo "los_agents_common not found at ${COMMON} - check SERVICE_REPO" >&2; exit 1; }

RUNTIME_PREFIX="${TEAM_PREFIX//-/_}"
STACK="${TEAM_PREFIX}-capstone"
VERSION="$(date +%Y%m%d-%H%M%S)"
KEY_PREFIX="bootcamp/${TEAM_PREFIX}"
AGENT_KEY="${KEY_PREFIX}/agent_package-${VERSION}.zip"
MCP_KEY="${KEY_PREFIX}/mcp_package-${VERSION}.zip"

# AgentCore Runtime is PYTHON_3_13 on Linux ARM64. Without these flags pip builds macOS/x86 wheels,
# the zip uploads fine, and the runtime fails to start (CloudFormation NotStabilized).
PIP_ARGS=(--python-version 3.13 --only-binary=:all: --platform manylinux2014_aarch64)

rm -rf "${BUILD}"
mkdir -p "${BUILD}/mcp" "${BUILD}/agent"

echo "==> Building the MCP package"
pip install -q -r "${HERE}/mcp/requirements.txt" --target "${BUILD}/mcp" "${PIP_ARGS[@]}"
cp "${HERE}/mcp/"*.py "${BUILD}/mcp/"
cp -r "${HERE}/mcp/tools" "${BUILD}/mcp/"
find "${BUILD}/mcp" -name '__pycache__' -type d -prune -exec rm -rf {} +
(cd "${BUILD}/mcp" && zip -qr "${BUILD}/mcp_package.zip" .)

echo "==> Building the agent package"
pip install -q -r "${HERE}/agent/requirements.txt" --target "${BUILD}/agent" "${PIP_ARGS[@]}"
# Install from a copy so pip doesn't write build/ or egg-info files into the service repo
rm -rf "${BUILD}/common-src" && cp -R "${COMMON}" "${BUILD}/common-src"
pip install -q "${BUILD}/common-src" --target "${BUILD}/agent" --no-deps --upgrade
cp "${HERE}/agent/"*.py "${BUILD}/agent/"
cp -r "${HERE}/agent/prompts" "${BUILD}/agent/"
find "${BUILD}/agent" -name '__pycache__' -type d -prune -exec rm -rf {} +
(cd "${BUILD}/agent" && zip -qr "${BUILD}/agent_package.zip" .)

ls -lh "${BUILD}"/*.zip
[[ "${1:-}" == "--build-only" ]] && { echo "==> Built (no upload)."; exit 0; }

for v in ARTIFACT_BUCKET RUNTIME_ROLE_ARN CROSS_ACCOUNT_ROLE LOS_API_BASE_URL; do
  [[ -n "${!v:-}" ]] || { echo "${v} is empty - the trainer fills it in bootcamp.env" >&2; exit 1; }
done
[[ "${CROSS_ACCOUNT_ROLE}" != *"<"* ]] || { echo "config.env: CROSS_ACCOUNT_ROLE still has the placeholder" >&2; exit 1; }

echo "==> Uploading (versioned keys - a reused key would deploy nothing)"
aws s3 cp "${BUILD}/mcp_package.zip"   "s3://${ARTIFACT_BUCKET}/${MCP_KEY}"   --region "${AWS_REGION}" --only-show-errors
aws s3 cp "${BUILD}/agent_package.zip" "s3://${ARTIFACT_BUCKET}/${AGENT_KEY}" --region "${AWS_REGION}" --only-show-errors
echo "     s3://${ARTIFACT_BUCKET}/${MCP_KEY}"
echo "     s3://${ARTIFACT_BUCKET}/${AGENT_KEY}"

[[ "${1:-}" == "--no-deploy" ]] && { echo "==> Uploaded. Skipping deploy."; exit 0; }

echo "==> Deploying ${STACK}"
sam deploy \
  --template-file "${HERE}/template.yml" \
  --stack-name "${STACK}" \
  --region "${AWS_REGION}" \
  --no-confirm-changeset \
  --no-fail-on-empty-changeset \
  --resolve-s3 \
  --parameter-overrides \
    "TeamPrefix=${TEAM_PREFIX}" \
    "RuntimePrefix=${RUNTIME_PREFIX}" \
    "RuntimeRoleArn=${RUNTIME_ROLE_ARN}" \
    "CrossAccountRoleArn=${CROSS_ACCOUNT_ROLE}" \
    "ModelId=${MODEL_ID:-us.anthropic.claude-sonnet-4-6}" \
    "GuardrailId=${GUARDRAIL_ID:-wikiohcy36my}" \
    "GuardrailVersion=${GUARDRAIL_VERSION:-16}" \
    "ArtifactBucket=${ARTIFACT_BUCKET}" \
    "AgentPackageKey=${AGENT_KEY}" \
    "McpPackageKey=${MCP_KEY}" \
    "LosApiBaseUrl=${LOS_API_BASE_URL}" \
    "EnableReasoning=${ENABLE_REASONING:-false}"

echo "==> Stack outputs"
aws cloudformation describe-stacks --stack-name "${STACK}" --region "${AWS_REGION}" \
  --query 'Stacks[0].Outputs[].{Key:OutputKey,Value:OutputValue}' --output table
echo "Next: python invoke.py \"<your question>\""
