# Day 4 Checkpoints - abhishek

## Lab 7 - Part A: hello_runtime.py

Wrote a bare `BedrockAgentCoreApp` entrypoint from scratch (~15 lines).

Tested with PowerShell (Windows):
```powershell
Invoke-WebRequest -Method POST http://localhost:8080/invocations `
  -Headers @{"Content-Type"="application/json"} `
  -Body '{"prompt": "hi"}' `
  -UseBasicParsing
```

Response streamed back:
```
data: {"type": "thinking"}
data: {"type": "chunk", "text": "hi"}
data: {"type": "chunk", "text": " (echo)"}
data: {"type": "done"}
```

## Lab 7 Checkpoint

### 1. What's in `payload` and what's in `context`?

- **`payload`** = the request body - everything the caller sends: `prompt`, `authToken`, `sessionId`, `realm`
- **`context`** = runtime metadata provided by AgentCore - session info, request headers, invocation context

### 2. Line in `main.py` where the token enters invocation state

```python
async for event in stream_model_events(agent, parsed["user_message"], {"authToken": parsed["auth_token"]}):
```
`inject_snake_case=True` tells the hook to inject BOTH `authToken` AND `auth_token` into every tool call.

### 3. Why must the entrypoint be an async generator?

AgentCore Runtime expects streaming responses - it sends events back one by one as they are produced.
An async generator uses `yield` to push each event (`thinking`, `chunk`, `done`) as soon as it's ready.
A regular function returning a list would make the caller wait for the entire response before seeing anything.
