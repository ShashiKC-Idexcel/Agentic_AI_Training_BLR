# Lab 3 hints

<details><summary>Hint 1 - how the token gets in</summary>

The entrypoint puts the caller's token into the agent's **invocation state**; `AuthTokenHook` copies it into every
tool call's input as `authToken` (optionally `auth_token`), overwriting anything the model wrote.
See how `collateral_agent_src/src/agentcore/crud/cl_crud_agent_main.py` passes `{"authToken": ..., "userId": ...}`
as invocation state, and registers `AuthTokenHook(...)` in `hooks=[...]`. Locally, pass the token from
`TENANT_TOKEN` the same way. Check the hook's docstring for the snake_case option (`auth_token`).
</details>

<details><summary>Hint 2 - Bearer or bare?</summary>

The collateral handlers send the **bare** JWT as the `Authorization` header; the interceptor forwards
`Bearer <jwt>`. `collateral_agent_src/mcp/shared/core/auth.py` strips the prefix - follow the same rule.
</details>

<details><summary>Hint 3 - turn HTTP errors into model-friendly text</summary>

Practice `ex07_errors_retries.py` → `friendly_error(status)`. The model can act on
"Token expired - ask the user to sign in again"; it can't act on a stack trace.
</details>

<details><summary>Hint 4 - 401 straight away</summary>

Tokens expire within hours. Get a fresh one. If it's fresh and still 401, check you're calling the right
environment's base URL for that tenant.
</details>
