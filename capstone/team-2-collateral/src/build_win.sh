#!/usr/bin/env bash
# Windows-compatible build script for Team 2 capstone.
# Uses uv for ARM64 cross-compilation (matches production buildspec.yml).
# Uses Python zipfile instead of zip.exe (avoids Windows binary issues).
#
# Usage:
#   bash build_win.sh                 # build + upload + deploy
#   bash build_win.sh --no-deploy     # build + upload only
#   bash build_win.sh --build-only    # build zips only (no AWS)
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BUILD="${HERE}/.build"

[[ -f "${HERE}/config.env" ]] || { echo "config.env missing: cp config.env.example config.env" >&2; exit 1; }
set -a; source "${HERE}/config.env"; set +a

BOOT_ENV=""; d="${HERE}"
while [[ "${d}" != "/" ]]; do [[ -f "${d}/bootcamp.env" ]] && { BOOT_ENV="${d}/bootcamp.env"; break; }; d="$(dirname "${d}")"; done
[[ -n "${BOOT_ENV}" ]] || { echo "bootcamp.env not found" >&2; exit 1; }
while IFS='=' read -r key value; do
  [[ "${key}" =~ ^[A-Z_][A-Z0-9_]*$ ]] || continue
  [[ -n "${!key:-}" ]] || export "${key}=${value}"
done < "${BOOT_ENV}"

# Python from the bootcamp venv (avoids Microsoft Store python3 alias)
PYTHON="${BOOT_ENV%/*}/.venv/Scripts/python.exe"
[[ -f "$PYTHON" ]] || PYTHON="python"

if [[ -z "${SERVICE_REPO:-}" ]]; then
  SERVICE_REPO="$(git -C "${HERE}" rev-parse --show-toplevel 2>/dev/null || true)"
fi
COMMON="${SERVICE_REPO}/shared/python/los_agents_common"
[[ -d "${COMMON}" ]] || { echo "los_agents_common not found at ${COMMON}" >&2; exit 1; }

RUNTIME_PREFIX="${TEAM_PREFIX//-/_}"
STACK="${TEAM_PREFIX}-capstone"
VERSION="$(date +%Y%m%d-%H%M%S)"
KEY_PREFIX="bootcamp/${TEAM_PREFIX}"
AGENT_KEY="${KEY_PREFIX}/agent_package-${VERSION}.zip"
MCP_KEY="${KEY_PREFIX}/mcp_package-${VERSION}.zip"

rm -rf "${BUILD}"
mkdir -p "${BUILD}/mcp" "${BUILD}/agent"

# ── MCP package — uv with aarch64-manylinux_2_28 (matches production buildspec.yml) ──
echo "==> Building the MCP package"
uv pip install \
    -r "${HERE}/mcp/requirements.txt" \
    --python-version 3.13 \
    --python-platform aarch64-manylinux_2_28 \
    --only-binary :all: \
    --target "${BUILD}/mcp" \
    --quiet
cp "${HERE}/mcp/"*.py "${BUILD}/mcp/"
cp -r "${HERE}/mcp/tools" "${BUILD}/mcp/"
cp -r "${HERE}/mcp/services" "${BUILD}/mcp/"
find "${BUILD}/mcp" -name '__pycache__' -type d -prune -exec rm -rf {} +
"$PYTHON" -c "
import zipfile, pathlib
build = pathlib.Path('$(cygpath -m "${BUILD}/mcp")')
out = pathlib.Path('$(cygpath -m "${BUILD}/mcp_package.zip")')
with zipfile.ZipFile(str(out), 'w', zipfile.ZIP_DEFLATED) as z:
    for f in build.rglob('*'):
        if f.is_file() and '__pycache__' not in str(f):
            z.write(str(f), str(f.relative_to(build)))
print('MCP zip:', out)
"
echo "   MCP package built."

# ── Agent package — uv with aarch64-manylinux_2_28 ──
echo "==> Building the agent package"
uv pip install \
    -r "${HERE}/agent/requirements.txt" \
    --python-version 3.13 \
    --python-platform aarch64-manylinux_2_28 \
    --only-binary :all: \
    --target "${BUILD}/agent" \
    --quiet
rm -rf "${BUILD}/common-src" && cp -R "${COMMON}" "${BUILD}/common-src"
pip install -q "${BUILD}/common-src" --target "${BUILD}/agent" --no-deps --upgrade
cp "${HERE}/agent/"*.py "${BUILD}/agent/"
cp -r "${HERE}/agent/prompts" "${BUILD}/agent/"
find "${BUILD}/agent" -name '__pycache__' -type d -prune -exec rm -rf {} +
"$PYTHON" -c "
import zipfile, pathlib
build = pathlib.Path('$(cygpath -m "${BUILD}/agent")')
out = pathlib.Path('$(cygpath -m "${BUILD}/agent_package.zip")')
with zipfile.ZipFile(str(out), 'w', zipfile.ZIP_DEFLATED) as z:
    for f in build.rglob('*'):
        if f.is_file() and '__pycache__' not in str(f):
            z.write(str(f), str(f.relative_to(build)))
print('Agent zip:', out)
"
echo "   Agent package built."

ls -lh "${BUILD}"/*.zip
[[ "${1:-}" == "--build-only" ]] && { echo "==> Built (no upload)."; exit 0; }

for v in ARTIFACT_BUCKET RUNTIME_ROLE_ARN CROSS_ACCOUNT_ROLE LOS_API_BASE_URL; do
  [[ -n "${!v:-}" ]] || { echo "${v} is empty" >&2; exit 1; }
done

echo "==> Uploading (versioned keys)"
aws s3 cp "${BUILD}/mcp_package.zip"   "s3://${ARTIFACT_BUCKET}/${MCP_KEY}"   --region "${AWS_REGION}" --only-show-errors
aws s3 cp "${BUILD}/agent_package.zip" "s3://${ARTIFACT_BUCKET}/${AGENT_KEY}" --region "${AWS_REGION}" --only-show-errors
echo "   s3://${ARTIFACT_BUCKET}/${MCP_KEY}"
echo "   s3://${ARTIFACT_BUCKET}/${AGENT_KEY}"

[[ "${1:-}" == "--no-deploy" ]] && { echo "==> Uploaded. Skipping deploy."; exit 0; }

echo "==> Deploying ${STACK}"
cmd //c sam deploy \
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
    "LosApiBaseUrl=${LOS_API_BASE_URL}"

echo "==> Stack outputs"
cmd //c aws cloudformation describe-stacks --stack-name "${STACK}" --region "${AWS_REGION}" \
  --query 'Stacks[0].Outputs[].{Key:OutputKey,Value:OutputValue}' --output table
echo "Next: python invoke.py \"Show me all collateral types\""
