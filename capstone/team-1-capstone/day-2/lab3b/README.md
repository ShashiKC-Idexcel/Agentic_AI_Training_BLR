# Lab 3b (stretch / homework) - Embed and retrieve

How Global Assist answers help-doc and policy questions: embed documents once, embed the question,
rank by cosine similarity, and answer from the top chunks.

**Goal:** give your agent a `search_docs(query)` tool over a small set of documents, using Titan v2 embeddings
from the model account.

## Part A - embed and rank by hand - Claude Code: 💡 Tutor

1. Read [docs/08-global-assist-patterns.md](../../docs/08-global-assist-patterns.md#embed-and-retrieve).
2. Do practice `ex11_chunk_and_rank.py` (🚫 Off) - chunking and cosine ranking without AWS.
3. Put 3-5 short text files in `participants/<YOUR_NAME>/docs/` (product notes, a policy excerpt - **no customer data**).
4. Write `embed(text) -> list[float]` yourself: `invoke_model` on `EMBED_MODEL_ID` with the Lab 1 cross-account session.
   Compare with `get_embedding` in `globalassist_agent_src/agent/src/service/embed_service.py` afterwards.
5. Embed every chunk once, embed a question, rank with your `ex11` functions, print the top 3 with scores.

## Part B - make it a tool - Claude Code: 🛠 Builder

Brief Claude Code to wrap Part A as `search_docs(query, top_k=3)` returning chunk text, source file and score,
and to add a prompt rule: "answer from retrieved text and name the source; say so if nothing relevant was found".

## Done when

- [ ] Your hand-written ranking returns relevant chunks
- [ ] The agent answers from retrieved text and names the source
- [ ] For a question the docs don't cover, it says so instead of inventing
- [ ] Checkpoint answered

## Checkpoint (no Claude Code)

1. Why must documents and questions use the same embedding model?
2. What happens to retrieval quality if a chunk is a whole 20-page file?
3. Why is retrieval a *tool* rather than always stuffed into the prompt?

## Hints

<details><summary>Embedding call shape</summary>

```python
body = json.dumps({"inputText": text})
resp = client.invoke_model(modelId=EMBED_MODEL_ID, body=body, contentType="application/json", accept="application/json")
vector = json.loads(resp["body"].read())["embedding"]
```
</details>

<details><summary>AccessDenied / model not found for the embedding model</summary>

The cross-account role must also allow the embedding model, and it must be enabled in Los_Poc_Bedrock. Tell the trainer.
</details>

<details><summary>Results look random</summary>

Same model for docs and question? Chunks too large?
</details>
