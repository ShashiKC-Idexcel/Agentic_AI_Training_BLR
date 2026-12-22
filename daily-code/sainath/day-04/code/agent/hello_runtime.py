"""Lab 7 Part A - the smallest AgentCore Runtime entrypoint: streams thinking, two chunks, done.

    python hello_runtime.py      # serves on http://localhost:8080
"""

from bedrock_agentcore.runtime import BedrockAgentCoreApp

app = BedrockAgentCoreApp()


@app.entrypoint
async def agent_invocation(payload, context):
    # payload: {"prompt": ..., "authToken": ..., "sessionId": ..., "realm": ...}
    prompt = payload.get("prompt", "")
    mid = len(prompt) // 2
    yield {"type": "thinking"}
    yield {"type": "chunk", "text": prompt[:mid]}
    yield {"type": "chunk", "text": prompt[mid:]}
    yield {"type": "done"}


if __name__ == "__main__":
    app.run()
