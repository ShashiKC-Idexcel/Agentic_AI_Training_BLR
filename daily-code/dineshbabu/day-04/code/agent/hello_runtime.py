"""Lab 7 Part A - the smallest AgentCore entrypoint: streams thinking, the prompt as two chunks, then done.

    python hello_runtime.py      # serves http://localhost:8080/invocations
    curl -N -X POST http://localhost:8080/invocations -H "Content-Type: application/json" -d '{"prompt": "hi"}'
"""

from bedrock_agentcore.runtime import BedrockAgentCoreApp

app = BedrockAgentCoreApp()


@app.entrypoint
async def agent_invocation(payload, context):
    prompt = payload.get("prompt", "")          # payload = the request body
    yield {"type": "thinking", "content": "Working on it...\n"}
    middle = len(prompt) // 2
    yield {"type": "chunk", "content": prompt[:middle]}
    yield {"type": "chunk", "content": prompt[middle:]}
    yield {"type": "done"}


if __name__ == "__main__":
    app.run()
