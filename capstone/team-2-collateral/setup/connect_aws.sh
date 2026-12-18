#!/usr/bin/env bash
# One-step AWS connection for the bootcamp.
#
#   bash setup/connect_aws.sh
#
# Writes the `poc-agents` profile (account 614414489128, permission set
# CYNC-LOS-POC-Dev-PS, us-east-1), opens the browser sign-in, then checks
# that you landed in the right account. Safe to re-run.
#
# Optional: pass a different SSO start URL as an argument to override the default.
# Optional: --with-bedrock also adds and signs in `poc-bedrock` (read-only look at the
# model account: model access page, invocation logs; its own portal). Agents never use it.
# Testing: --no-login writes the config and stops.

set -euo pipefail

SSO_START_URL="${SSO_START_URL:-https://d-90678fc6b1.awsapps.com/start}"
SSO_REGION="${SSO_REGION:-us-east-1}"
BEDROCK_SSO_START_URL="${BEDROCK_SSO_START_URL:-https://aws-bedrock.awsapps.com/start}"
WITH_BEDROCK=0
DO_LOGIN=1

for arg in "$@"; do
  case "$arg" in
    --with-bedrock) WITH_BEDROCK=1 ;;
    --no-login) DO_LOGIN=0 ;;
    -h|--help) sed -n '2,15p' "$0"; exit 0 ;;
    http*) SSO_START_URL="$arg" ;;
    *) echo "Unknown argument: $arg" >&2; exit 2 ;;
  esac
done

command -v aws >/dev/null || { echo "AWS CLI not found. It should be preinstalled on bootcamp laptops." >&2; exit 1; }

CONFIG="${AWS_CONFIG_FILE:-$HOME/.aws/config}"
mkdir -p "$(dirname "$CONFIG")"
touch "$CONFIG"

add_session() {  # session-name start-url
  if ! grep -q "^\[sso-session $1\]" "$CONFIG"; then
    cat >> "$CONFIG" <<EOF

[sso-session $1]
sso_start_url = $2
sso_region = $SSO_REGION
sso_registration_scopes = sso:account:access
EOF
    echo "Added sso-session $1"
  fi
}

add_profile() {  # name session account role
  if grep -q "^\[profile $1\]" "$CONFIG"; then
    echo "Profile $1 already exists - leaving it as is"
  else
    cat >> "$CONFIG" <<EOF

[profile $1]
sso_session = $2
sso_account_id = $3
sso_role_name = $4
region = us-east-1
output = json
EOF
    echo "Added profile $1"
  fi
}

add_session cync-poc "$SSO_START_URL"
add_profile poc-agents cync-poc 614414489128 CYNC-LOS-POC-Dev-PS
if [ "$WITH_BEDROCK" -eq 1 ]; then
  add_session cync-bedrock "$BEDROCK_SSO_START_URL"
  add_profile poc-bedrock cync-bedrock 382773571874 Los-Poc-Bedrock-PrmSet
fi

[ "$DO_LOGIN" -eq 1 ] || { echo "Config written (--no-login)."; exit 0; }

echo "Opening the browser to sign in..."
aws sso login --profile poc-agents
if [ "$WITH_BEDROCK" -eq 1 ]; then
  echo "Now the model account (separate sign-in)..."
  aws sso login --profile poc-bedrock
fi

ACCOUNT="$(aws sts get-caller-identity --profile poc-agents --query Account --output text)"
if [ "$ACCOUNT" = "614414489128" ]; then
  echo "Connected: account $ACCOUNT. Next: python setup/check_setup.py"
else
  echo "Signed in, but account is $ACCOUNT (expected 614414489128). Tell the trainer." >&2
  exit 1
fi
