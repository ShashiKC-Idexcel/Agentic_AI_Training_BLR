"""Lab 7 Part A - a bare AgentCore Runtime entrypoint.

    cd participants/vasanth/agent
    python hello_runtime.py          # then, in a second terminal:
    curl -N -X POST http://localhost:8080/invocations -H "Content-Type: application/json" -d '{"prompt": "hi"}'
"""

from bedrock_agentcore.runtime import BedrockAgentCoreApp

app = BedrockAgentCoreApp()


@app.entrypoint
async def agent_invocation(payload, context):
    prompt = payload.get("prompt", "")
    yield {"type": "thinking"}
    # Echo the prompt back as two chunk events.
    midpoint = len(prompt) // 2
    yield {"type": "chunk", "content": prompt[:midpoint]}
    yield {"type": "chunk", "content": prompt[midpoint:]}
    yield {"type": "done"}


if __name__ == "__main__":
    app.run()
