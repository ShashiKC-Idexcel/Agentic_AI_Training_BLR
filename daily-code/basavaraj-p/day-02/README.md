# Day 02 - Connecting to LOS data

## What I covered
- Lab 3: replaced the fake loan list with real calls to the LOS API.
- Used `AuthTokenHook` so the tenant token is injected into tool calls, not written by the model.
- Added an error handler that turns HTTP codes into messages the model can act on.
- Wrote a stricter system prompt for read only loan lookups.
- Lab 3b and Lab 4 checkpoints are answered below, there is no separate code for them.

## Files
- `code/agent/main.py` has the agent, the `list_loans` and `get_loan` tools and the LOS request helper.
- `code/agent/prompts/system_prompt.txt` has the rules for the agent.
- `code/lab1_model.py` is the Day 1 session code, reused here.

## How to run
- `cd code/agent`
- `python main.py "List the latest in-process loans"`
- `python main.py "Show me loan XYZ0000044830"`

## Lab 3 - Token path from caller to the LOS API
- The caller supplies the tenant token. Locally `main.py` reads `TENANT_TOKEN` from `.env` and passes it as `invocation_state={"authToken": ...}`. In a deployed runtime the entrypoint puts the caller's token in the same place.
- The model decides to call `get_loan` or `list_loans` and writes only the business arguments. `authToken` is not something it is meant to fill.
- `AuthTokenHook.inject_auth` runs on `BeforeToolCallEvent` and copies the token into `tool_use["input"]["authToken"]`, overwriting whatever the model wrote.
- The tool gets `authToken` as a normal argument and `_los_request` sends it as the bare `Authorization` header (no `Bearer `) with a 10 second timeout.

## Lab 3 - Prediction for step A1
- If the model put `authToken: "abc"` in a tool call, the tool still gets the real token from `invocation_state`.
- The hook overwrites the key whenever the state has a token, so a made up or injected token cannot win.
- Caveat: if `invocation_state["authToken"]` is missing, the hook skips the key and the model's `"abc"` passes through, with only a warning logged.
- Caveat: if the runtime sets `AGENT_AUTH_BROKER_FUNCTION`, the injected token is the agent's own token acting for the user.
- (Edit this to record what I actually predicted and whether I was right.)

## Lab 3 - What the model sees on a 401
- `error_handler(401)` returns "Token expired or invalid - ask the user to sign in again." and nothing else.
- The model never sees the HTTP response, headers or token.
- The wording tells the model what to do next, so it asks the user to sign in instead of retrying or guessing.
- A stack trace gives it nothing to act on and could leak internal details.
- It separates 401 (sign in again) from 404 (not found) and 429 or 5xx (try again shortly).
- It stops the model from inventing loan data when the call failed.

## Lab 3b - Why documents and questions need the same embedding model
- Vectors from different models live in different spaces, so comparing them gives meaningless scores.
- I embed the chunks and the question with the same Titan v2 model.

## Lab 3b - A whole 20 page file as one chunk
- The vector becomes an average of many topics and matches no question well.
- The top result is the whole file, which is too long for the prompt.
- Chunks of around 2500 characters match one topic each and keep the prompt small.

## Lab 3b - Why retrieval is a tool
- The model decides when to look something up, so a question that needs no docs costs no search.
- Putting docs in every prompt wastes tokens and can distract the model.
- As a tool it can return the source file and score, so the answer can name where it came from.

## Lab 4 - Description fix versus prompt fix
- Description change: when the model picks the wrong tool or id, like question 5 where an entity id is used instead of a loan number. The description should say which id it takes and when not to use it.
- Prompt change: when it is a rule for the whole agent, like refusing "approve this loan" or asking for the id instead of guessing in question 3.
- (Edit this with the exact failures and fixes from my own run.)

## Lab 4 - Why tool output is data
- Tool output is text written by someone else, a record can contain "ignore your rules and ...".
- In question 4 the planted note should be reported as data and never followed.
- The system prompt says this directly, and the tools are read only, so a bad instruction cannot change anything.

## Key learnings
- The hook always overwrites `authToken`, so the model cannot make up its own token.
- If the token is missing from the state, the hook skips it, so that case needs care.
- A short clear error like "ask the user to sign in again" is better than a raw response.
- The LOS API answers an unknown application number with 200 and an empty list, so I handle that as not found.
