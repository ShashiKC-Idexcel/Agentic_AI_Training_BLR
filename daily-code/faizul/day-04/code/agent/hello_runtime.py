"""Lab 7A - the smallest AgentCore Runtime entrypoint: streams thinking, two chunks, done.

    cd participants/faizul/agent && python hello_runtime.py
    curl -N -X POST http://localhost:8080/invocations -H "Content-Type: application/json" -d '{"prompt": "hi"}'
"""

from bedrock_agentcore.runtime import BedrockAgentCoreApp

app = BedrockAgentCoreApp()


@app.entrypoint
async def agent_invocation(payload, context):
    # payload = the request body; context = runtime info (session id, request headers)
    prompt = payload.get("prompt", "")
    yield {"type": "thinking", "content": "Echoing the prompt back"}
    half = len(prompt) // 2
    yield {"type": "chunk", "content": prompt[:half]}
    yield {"type": "chunk", "content": prompt[half:]}
    yield {"type": "done", "result": prompt}


if __name__ == "__main__":
    app.run()   # local: POST http://localhost:8080/invocations
