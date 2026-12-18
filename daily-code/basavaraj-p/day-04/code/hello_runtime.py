"""Lab 7 Part A - a bare AgentCore Runtime entrypoint that streams events.

    python hello_runtime.py        # leave it running, then in a second terminal:
    curl -N -X POST http://localhost:8080/invocations -H "Content-Type: application/json" -d '{"prompt": "hi"}'
"""

from bedrock_agentcore.runtime import BedrockAgentCoreApp

app = BedrockAgentCoreApp()


@app.entrypoint
async def agent_invocation(payload, context):
    prompt = payload.get("prompt", "")
    yield {"type": "thinking"}
    # Echo the prompt back in two chunks, split in the middle.
    middle = len(prompt) // 2
    yield {"type": "chunk", "content": prompt[:middle]}
    yield {"type": "chunk", "content": prompt[middle:]}
    yield {"type": "done"}


if __name__ == "__main__":
    app.run()
