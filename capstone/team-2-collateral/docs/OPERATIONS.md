# Team 2 operation and troubleshooting

The source checkout is `cync-agent-bootcamp/teams/team-2/capstone`; the training submission is a mirror.

## Verify connections before a demo

1. Run `aws sts get-caller-identity --profile poc-agents`.
2. Run `python gateway_check.py`. Expect 15 tools including `update_collateral`. This performs MCP initialization and discovery without invoking LOS tools. Stack `UPDATE_COMPLETE` alone does not prove tool connectivity.
3. Start `streamlit run ui.py`, then ask to view a collateral record.
4. Ask for an update, review its preview, then explicitly confirm. Verify the result with a new read.

## Gateway execution role credentials error

On 2026-12-17, discovery failed with `Failed to obtain execution role credentials`. The gateway and runtimes share `team-2-capstone-runtime-role`, but its trust policy allowed only `runtime/*` source ARNs.

The role was repaired by adding a separate `sts:AssumeRole` statement for service principal `bedrock-agentcore.amazonaws.com`, restricted to source account `614414489128` and exact source ARN `arn:aws:bedrock-agentcore:us-east-1:614414489128:gateway/team-2-capstone-gw-3rtwiwi7z4`. Existing runtime trust was preserved. This role is externally managed, not created by the SAM template; retain this gateway statement if replacing its trust policy. A recreated gateway needs its new exact ARN.

## Packaging and runtime recovery

Both build scripts must include `mcp/services/`. Windows uses `bash build_win.sh` for ARM64 Python 3.13 wheels and versioned S3 ZIPs. The runtime retries empty/failed discovery and retries again on later invocations when no tools were loaded. It returns an explicit unavailable error rather than answering with an empty toolbox.

## Update semantics

LOS PUT replaces the entire editable record. The update tool GETs `/collateral/records/{id}`, copies the full result, overlays changed fields, and PUTs `/collateral/records`. Do not replace this with a partial PUT. HTTP 204 is a successful empty response. The tests exercise the actual confirmed tool and assert that unrelated fields are preserved.

## Conversation state

Streamlit retains recent conversation text in session state. The CLI stores recent conversation text under `%LOCALAPPDATA%/CyncCollateralAgent/sessions/`; reuse the printed `--session` identifier to confirm a pending write. Stored text includes the preview confirmation token, but not the tenant JWT. Start a new session to discard pending context.

Confirmation tokens bind all exposed create fields and update changes. They remain deterministic and are not an expiring, user-bound approval system. Enforcing approval outside the model and adding concurrency/version checks for full-record updates remain production hardening work.

## MCP session termination after idle

The gateway session timeout is 900 seconds. On 2026-12-17 at 17:02:58 UTC the runtime logged `McpError: Session terminated`; the model incorrectly called that an expired LOS login. A direct authenticated LOS read still returned 200 and showed the record unchanged at 175000.

The agent now opens a new MCP client for every invocation and closes it in a finally block. Discovery retries occur only before execution; an executed mutation is never automatically replayed. A transport-error hook prevents known MCP session errors from being presented as LOS authentication failures. Only a tool's actual LOS authentication failure establishes a LOS login problem. The chat UI does not display SSE event counters.

Use the actual UI confirmation controls during rehearsal; a CLI-only test does not establish that UI history and buttons work.

## Current taxonomy and chat release

The chat-only UI includes a local logo and no demo/architecture pages. The current registry is 15 tools: six read and nine gated write tools, adding custom type/subtype update and deletion. Types return filtered, paginated results with completeness metadata; static catalogs explicitly identify their source. See USE_CASES.md for live versus mocked coverage and the training README for teammate setup.

The 15-tool release has 95 passing local tests and live success for all six read tools. Confirmed type creation with the current token returned LOS HTTP 403, so live taxonomy CRUD validation remains permission-blocked. This is separate from AWS access and MCP connectivity; use an authorized LOS admin credential rather than bypassing the denial.

## Create errors and stable confirmation

A LOS HTTP 500 does not establish that no record was saved. POST errors now carry outcome_unknown=true and retry_allowed=false. The UI/CLI consume the old pending action and enter a read-only recovery flow. The normal model path cannot execute mutations by re-supplying a token: a hook removes model-supplied confirmation tokens and returns structured preview events. The UI/CLI stores the exact tool arguments plus preview token separately from chat text and sends them through the explicit confirmation path. Tokens do not expire; never explain a mismatch as expiry.

The create request now resolves mainTypeCode from the real subtype and includes the normalized address/rManager/numberOfCopies fields used by the production reference contract. Missing returned collateral IDs are treated as unknown outcomes, not success. The model must not select owner IDs from examples.

Create confirmation/read-back passed in a real UI test on 2026-12-18 after aligning the payload and LOS timeout with the reference client. The QA delete was refused with HTTP 403 and needs authorized cleanup. For demo use the explicit Confirm reviewed change control. After 5xx/timeout, select Check whether the record was saved; do not keep confirming. Runtime client read timeout is 180 seconds, LOS HTTP timeout is 30 seconds, and automatic runtime-invocation retries are disabled.
