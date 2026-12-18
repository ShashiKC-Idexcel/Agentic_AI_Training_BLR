"""Lab 7 Part A - bare BedrockAgentCoreApp streaming entrypoint."""

from bedrock_agentcore.runtime import BedrockAgentCoreApp

app = BedrockAgentCoreApp()


@app.entrypoint
async def agent_invocation(payload, context):
    prompt = payload.get("prompt", "") if isinstance(payload, dict) else ""
    yield {"type": "thinking", "content": "Thinking...\n"}
    mid = max(1, len(prompt) // 2)
    yield {"type": "chunk", "content": prompt[:mid]}
    yield {"type": "chunk", "content": prompt[mid:]}
    yield {"type": "done"}


if __name__ == "__main__":
    app.run()
