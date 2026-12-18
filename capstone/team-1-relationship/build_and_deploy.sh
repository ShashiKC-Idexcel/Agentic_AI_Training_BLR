#!/usr/bin/env bash
# Build both zip packages for Linux ARM64, upload them under versioned keys, deploy the stack.
# Run from this folder (capstone/team-1-relationship), Git Bash on Windows or bash on macOS/Linux.
#
#   ./build_and_deploy.sh              build + upload + deploy
#   ./build_and_deploy.sh --no-deploy  build + upload only
#   ./build_and_deploy.sh --build-only build the zips into .build/ (no AWS calls)
#
# Adapted from the bootcamp capstone starter (cync-los-ai-agents-service/poc/build_and_deploy.sh).
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BUILD="${HERE}/.build"
SRC="${HERE}/src"   # agent/ and mcp/ live in src/

# Team values (TEAM_PREFIX, optional SERVICE_REPO / ENABLE_REASONING): config.env if you have one,
# otherwise the .env copied from .env.example.
if [[ -f "${HERE}/config.env" ]]; then TEAM_ENV="${HERE}/config.env"
elif [[ -f "${HERE}/.env" ]]; then TEAM_ENV="${HERE}/.env"
else echo "No config.env or .env in ${HERE}: cp .env.example .env and fill it in" >&2; exit 1; fi
set -a; source <(sed 's/\r$//' "${TEAM_ENV}"); set +a   # sed: tolerate Windows line endings

# Shared settings (role, model, guardrail, bucket, LOS URL) come from bootcamp.env (from the trainer),
# in this folder or above it; a value already set in config.env / .env wins.
BOOT_ENV=""; d="${HERE}"
while [[ "${d}" != "/" ]]; do [[ -f "${d}/bootcamp.env" ]] && { BOOT_ENV="${d}/bootcamp.env"; break; }; d="$(dirname "${d}")"; done
[[ -n "${BOOT_ENV}" ]] || { echo "bootcamp.env not found in or above ${HERE} - get it from the trainer" >&2; exit 1; }
while IFS='=' read -r key value; do
  value="${value%$'\r'}"
  [[ "${key}" =~ ^[A-Z_][A-Z0-9_]*$ ]] || continue
  [[ -n "${!key:-}" ]] || export "${key}=${value}"
done < "${BOOT_ENV}"
ARTIFACT_BUCKET="${ARTIFACT_BUCKET:-}"; ARTIFACT_BUCKET="${ARTIFACT_BUCKET#s3://}"   # a bucket NAME, not a URL

# los_agents_common comes from cync-los-ai-agents-service, cloned next to Agentic_AI_Training_BLR by default.
# Set SERVICE_REPO in config.env / .env to override.
if [[ -z "${SERVICE_REPO:-}" ]]; then
  GIT_ROOT="$(git -C "${HERE}" rev-parse --show-toplevel 2>/dev/null || true)"
  if [[ -d "${GIT_ROOT}/shared/python/los_agents_common" ]]; then SERVICE_REPO="${GIT_ROOT}"
  else SERVICE_REPO="$(cd "${GIT_ROOT}/.." 2>/dev/null && pwd)/cync-los-ai-agents-service"; fi
fi
for v in TEAM_PREFIX AWS_REGION SERVICE_REPO; do
  [[ -n "${!v:-}" ]] || { echo "${v} is empty (.env / config.env or bootcamp.env)" >&2; exit 1; }
done
COMMON="${SERVICE_REPO}/shared/python/los_agents_common"
[[ -d "${COMMON}" ]] || { echo "los_agents_common not found at ${COMMON} - check SERVICE_REPO" >&2; exit 1; }

RUNTIME_PREFIX="${TEAM_PREFIX//-/_}"
STACK="${TEAM_PREFIX}-capstone"
VERSION="$(date +%Y%m%d-%H%M%S)"
KEY_PREFIX="bootcamp/${TEAM_PREFIX}"
AGENT_KEY="${KEY_PREFIX}/agent_package-${VERSION}.zip"
MCP_KEY="${KEY_PREFIX}/mcp_package-${VERSION}.zip"

# AgentCore Runtime is PYTHON_3_13 on Linux ARM64. Without these flags pip builds Windows/macOS/x86 wheels,
# the zip uploads fine, and the runtime fails to start (CloudFormation NotStabilized).
PIP_ARGS=(--python-version 3.13 --only-binary=:all: --platform manylinux2014_aarch64)
PYTHON="$(command -v python3 || command -v python)"

rm -rf "${BUILD}"
mkdir -p "${BUILD}/mcp" "${BUILD}/agent"

# Windows only: pip applies the Windows-only `pywin32` requirement of newer `mcp` to the Linux build.
# An empty placeholder wheel satisfies it (see setup/make_pywin32_stub.py).
case "$(uname -s)" in
  MINGW*|MSYS*|CYGWIN*)
    "${PYTHON}" "${HERE}/setup/make_pywin32_stub.py" "${BUILD}/stubwheels" >/dev/null
    export PIP_FIND_LINKS="${BUILD}/stubwheels" ;;
esac

# zip the contents of a folder; falls back to Python where the zip command is not installed (Git Bash).
zip_dir() {
  local dir="$1" out="$2"
  if command -v zip >/dev/null 2>&1; then (cd "${dir}" && zip -qr "${out}" .)
  else "${PYTHON}" - "${dir}" "${out}" <<'PY'
import pathlib, sys, zipfile
src, out = pathlib.Path(sys.argv[1]), sys.argv[2]
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
    for f in sorted(src.rglob("*")):
        if f.is_file():
            z.write(f, f.relative_to(src).as_posix())
PY
  fi
}

echo "==> Building the MCP package"
pip install -q -r "${SRC}/mcp/requirements.txt" --target "${BUILD}/mcp" "${PIP_ARGS[@]}"
cp "${SRC}/mcp/"*.py "${BUILD}/mcp/"
cp -r "${SRC}/mcp/tools" "${BUILD}/mcp/"
find "${BUILD}/mcp" -name '__pycache__' -type d -prune -exec rm -rf {} +
zip_dir "${BUILD}/mcp" "${BUILD}/mcp_package.zip"

echo "==> Building the agent package"
pip install -q -r "${SRC}/agent/requirements.txt" --target "${BUILD}/agent" "${PIP_ARGS[@]}"
# Install from a copy so pip doesn't write build/ or egg-info files into the service repo
rm -rf "${BUILD}/common-src" && cp -R "${COMMON}" "${BUILD}/common-src"
pip install -q "${BUILD}/common-src" --target "${BUILD}/agent" --no-deps --upgrade
cp "${SRC}/agent/"*.py "${BUILD}/agent/"
cp -r "${SRC}/agent/prompts" "${BUILD}/agent/"
find "${BUILD}/agent" -name '__pycache__' -type d -prune -exec rm -rf {} +
zip_dir "${BUILD}/agent" "${BUILD}/agent_package.zip"

ls -lh "${BUILD}"/*.zip
[[ "${1:-}" == "--build-only" ]] && { echo "==> Built (no upload)."; exit 0; }

for v in ARTIFACT_BUCKET RUNTIME_ROLE_ARN CROSS_ACCOUNT_ROLE LOS_API_BASE_URL; do
  [[ -n "${!v:-}" ]] || { echo "${v} is empty - the trainer fills it in bootcamp.env" >&2; exit 1; }
done
[[ "${CROSS_ACCOUNT_ROLE}" != *"<"* ]] || { echo "CROSS_ACCOUNT_ROLE still has the placeholder" >&2; exit 1; }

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
echo "Next: python src/invoke.py \"Show me the details for relationship XYZ0000254C\""
