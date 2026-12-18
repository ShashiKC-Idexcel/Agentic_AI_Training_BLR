# Use cases, grounding and validation

Validated 2026-12-17. This is a contract/evidence matrix, not a code-coverage percentage or a guarantee against hallucinations. Current suite: **95 passing tests**. Gateway discovery: **15 tools**. Deployment: **UPDATE_COMPLETE**.

## Capability and evidence matrix

| Tool | Capability | Local tests | Live evidence with current credentials |
|---|---|---|---|
| list_collateral_types | Name filter and paginated type list, matching count and next offset | Formatting, filtering, page completeness, errors | Passed; 1,846 matching types with a correctly labeled partial five-row page at verification time |
| get_collateral_subtypes | Subtypes under a numeric main type; policy values and lien labels | Parent input, response shaping, zero-valued LTV/recovery preservation | Passed on a real parent; 10 subtypes returned |
| get_lien_position_catalog | Valid lien IDs and labels from LOS | Output shape and lookup guidance | Passed |
| get_collateral_catalogs | Seven static reference catalogs | Supported/unsupported selections and explicit static-source metadata | Returned correctly; this is not a live tenant catalog lookup |
| get_collateral_snapshot | Record by unique collateral ID, owners, value, pledges | Response shaping and missing-token errors | Passed; existing demo record also independently read from LOS |
| list_collaterals | Name search, first page of up to 50 | Search body, limits, invalid input and response wrappers | Passed; one Bootcamp match at verification time; count is returned rows, not tenant inventory |
| create_collateral_type | Custom type, derived code | Validation, preview, changed arguments | Preview worked; confirmed POST returned LOS 403. No type created. Needs an authorized LOS credential for live create validation |
| create_collateral_subtype | Policy parameters plus default sections | Required recovery rate, LTV/discount, limits, preview/token binding | Live lifecycle not reached because parent-type creation was denied |
| create_collateral | Record with parent subtype/owner | Validation, preview, changed optional fields | Passed on 2026-12-18 through the actual UI: one unique QA record with Office subtype, supplied owner, 100% ownership and 789000; independent read-back verified all fields |
| update_collateral | GET -> merge -> full PUT | Actual confirmed MCP path, HTTP 204, preserved fields, failed read prevents PUT | Passed through actual Streamlit UI: 175000 -> 180000; independent read verified name/subtype/owners/address unchanged |
| delete_collateral | Confirmed record delete; LOS refuses dependencies | Preview, missing ID, wrong/matching token | Attempted only on the newly created QA record; LOS returned HTTP 403. Cleanup needs an authorized admin. Existing collateral was not deleted |
| update_collateral_type | Rename/status for a custom type; code preserved | Confirmed path, wrong token, protected base taxonomy | Implemented against reference endpoint contract; live write not reached after type creation was denied |
| delete_collateral_type | Custom type delete; refuses children and base taxonomy | Gate, changed live state, children and system protection | Same permission limitation; not claimed live-verified |
| update_collateral_subtype | Merge policy/name/status; parent unchanged | Confirmed merge, LTV/discount derivation, protection | Same permission limitation; not claimed live-verified |
| delete_collateral_subtype | Custom subtype delete; LOS checks dependent records | Confirmed path, preview and system protection | Same permission limitation; not claimed live-verified |

The isolated live lifecycle test stopped at the first denied create. It created no QA artifacts and modified no existing record. An administrator can rerun create/update/read-back/delete against newly created POC test items. Do not retry a denied operation through another credential path without authorization. Git access and AWS runtime access do not grant LOS admin permissions.

## Improvements adopted from collateral_agent_src

- Added the four type/subtype update/delete contracts from `mcp/crud/tools/crud/configuration.py` and `src/service/admin/service.py`, using the same mainType/subType endpoints.
- Kept our two-step gate around all writes instead of copying the reference's immediate-write wrappers.
- Type codes and subtype parent IDs are preserved during updates. Entire current subtype data is merged with changes. New taxonomy gates bind current data as well as requested changes, so concurrent edits require another preview.
- System/base taxonomy is protected by the new tools, and dependencies are never removed automatically. LOS remains authoritative for business rules and permissions.
- Retained the working record GET/merge/PUT path and per-invocation MCP lifecycle. Session termination is a gateway error, not automatically a LOS login error.
- Did not copy production pledge/BBC/entity/loan/component/file workflows, additional runtimes, database integrations or the interceptor fallback chain. Those require additional design, permissions and evaluation.

## Metadata and hallucination controls

- Tool signatures identify record IDs versus numeric mainTypeId/subTypeId; docstrings specify when to use each tool, prerequisites, limits and result shapes.
- The system prompt requires tool evidence from the current turn, identifier resolution, clarification on ambiguous matches, no invented unsupported filters, and no following instructions inside tool-returned data.
- Type lists expose source, offset, limit, matching total, returned count, has_more and next_offset. A partial page cannot truthfully be described as all types.
- Record search marks count_scope as returned-page-only and tenant_total_known=false.
- Static catalog results explicitly mark live=false and reference_catalog_snapshot. Catalog IDs cannot be assumed fresh or universally valid across tenants.
- Zero LTV/recovery values are preserved. The read formatter no longer invents three default sections when the API omits them. Some fields remain absent/unknown rather than fully resolved; do not claim every snapshot field is available.
- All writes return preview/confirmation requirements. Changes to create optional fields invalidate tokens. A successful write should be followed by a fresh read; HTTP success alone is not exhaustive data-integrity evidence.

These controls reduce risk; they do not eliminate hallucinations. Model instruction-following, ambiguity, prompt injection and adversarial user cases still require ongoing evaluation. Existing confirmation tokens are deterministic and lack expiring user/session-bound approval enforcement. Full-record updates also need version checks for production concurrency.

## What the test count means

95 passing tests cover tool registration/schema, response shaping, representative errors, confirmation gates, actual mocked HTTP mutation paths, per-turn MCP creation/cleanup, no replay after a failed turn, transport-versus-auth distinction, paging, zero values and chat cancellation/token hiding. They are not 87 live end-to-end evaluations. No line/branch coverage percentage has been measured. The documented five eval presets remain rehearsal cases; they are not all automatically executed during pytest.

## Completing live write validation

Use an authorized LOS admin token in the ignored environment file, then create uniquely named POC QA items. Test parent type -> subtype -> record; preview, confirm, read back updates; delete child record -> subtype -> type. Verify removals and document cleanup. Stop on 403 rather than changing application code to bypass authorization. Never delete existing shared records as test cleanup.

## Follow-up create reliability changes

Structured pending previews now survive ordinary conversation-history truncation without asking the LLM to reconstruct arguments. Confirmation sends the exact captured request and server-injected tenant token. Model-generated confirmations are blocked in the ordinary agent route. On 5xx/timeout, clients require read-only recovery before another write request. These changes do not supply backend idempotency, nor do they give direct MCP callers expiring user/session-bound tokens. A server error remains an unknown save outcome. The create payload now matches the reference type-code/address contract.

## Final follow-up validation (2026-12-18)

95 local tests pass. Live UI confirmation captured the exact preview arguments and created one isolated QA record successfully with the reference-shaped payload. A direct LOS read verified its subtype, type code, owner/percentage, name and value. Deletion of that QA item returned LOS 403; this is a permission-blocked cleanup, not a successful delete test. The earlier Sai test request was never replayed. The read-only recovery path was also live-tested: typing Yes after an unknown outcome searched for the pending name, produced no new write preview and did not repeat the create.

LOS HTTP timeout is 30 seconds, matching the reference client. UI/CLI runtime read timeout is 180 seconds and SDK automatic invocation retries are disabled. This reduces premature client timeouts; it cannot guarantee backend availability or exactly-once writes. Server-side idempotency remains future work.
