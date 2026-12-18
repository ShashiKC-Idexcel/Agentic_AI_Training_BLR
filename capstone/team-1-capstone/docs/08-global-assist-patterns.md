# 08 - Patterns Global Assist uses every day

These are the things the production assistant does on every request. Each one has a stretch lab and a practice exercise.

| Pattern | What it is | Where Global Assist / shared code does it | Stretch lab | Practice |
|---|---|---|---|---|
| Streaming | Send the answer token by token instead of waiting | `los_agents_common/agentcore/streaming.py` (`stream_model_events`, events `thinking` / `chunk` / `done`) | [Day 1 - Lab 1b](../day-1/lab1b/README.md) | `ex12_stream_events.py` |
| Adaptive thinking | Let the model reason before answering; show a summary | `los_agents_common/agentcore/reasoning_config.py` | [Day 1 - Lab 1b](../day-1/lab1b/README.md) | `ex12_stream_events.py` |
| Embed | Turn text into a vector | `globalassist_agent_src/agent/src/service/embed_service.py` (`get_embedding`, `chunk_text`) | [Day 2 - Lab 3b](../day-2/lab3b/README.md) | `ex11_chunk_and_rank.py` |
| Retrieve | Find the chunks closest to a question | `globalassist_agent_src/agent/src/utils/helpdoc_dynamodb_service.py` (`retrieve_help_docs`, cosine ranking) | [Day 2 - Lab 3b](../day-2/lab3b/README.md) | `ex11_chunk_and_rank.py` |
| Guardrails | Bedrock guardrail on every model call | `GUARDRAIL_ID` / `GUARDRAIL_VERSION` env vars; `session.py` | Day 5 (discussion) | - |
| Invocation logs & monitoring | Who called the model, with what, how long | `session.py` `_RealmInjectingClient` adds `requestMetadata` (realm, user) to every call | [Day 5 - debug clinic](../day-5/debug/README.md) | - |

## Streaming

`converse_stream` returns events. The ones you care about:

| Event | Contains |
|---|---|
| `contentBlockDelta.delta.text` | Next piece of the answer |
| `contentBlockDelta.delta.reasoningContent.text` | Next piece of the (summarised) reasoning |
| `contentBlockDelta.delta.toolUse` | Tool-call arguments being streamed |
| `messageStop.stopReason` | `end_turn`, `tool_use`, `max_tokens`, `guardrail_intervened` ... |
| `metadata.usage` | Input / output tokens |

The shared code turns these into simple client events - `{"type": "thinking" | "chunk" | "done", ...}` - so every UI handles one shape.

## Adaptive thinking (Sonnet 4.6)

Sent as `additionalModelRequestFields` (Strands: `additional_request_fields`):

```python
{"thinking": {"type": "adaptive", "display": "summarized"},
 "output_config": {"effort": "medium"}}          # optional; sibling of "thinking", never nested
```

- `adaptive` = the model decides when and how much to think. The legacy `enabled` + `budget_tokens` mode is
  deprecated on Sonnet 4.6 - don't use it.
- Without `display: "summarized"` the thinking blocks come back **empty**.
- Thinking costs tokens and time - turn it on for multi-step questions, not for "what's the status of X".
- In the shared code it's opt-in with `ENABLE_REASONING_STREAM=true` (and optional `REASONING_EFFORT`).

## Embed and retrieve

```
document ──chunk (~2500 chars, split on whitespace)──► Titan v2 embedding per chunk ──► store (vector + text)
question ──Titan v2 embedding──► cosine similarity vs stored vectors ──► top-k chunks ──► model answers from them
```

- Embedding model: `amazon.titan-embed-text-v2:0` via `invoke_model` with body `{"inputText": ...}`; response has `embedding`.
- **Same model for documents and questions** - vectors from different models aren't comparable.
- Retrieval is a **tool** for the agent (`search_docs(query)`), so the model decides when to look things up.
- Redact sensitive data before embedding (Global Assist has `redact_sensitive_info`).

## Monitoring

- Bedrock **model invocation logs** (in the model account) record each call; Global Assist adds `requestMetadata`
  (`realm`, `userId`) so a call can be traced to a tenant and user.
- Runtime logs (POC agents account) show the agent side: tool calls, timings, errors.
- Watch: latency per call, input/output tokens, `stopReason` (especially `guardrail_intervened`, `max_tokens`), error rate.
