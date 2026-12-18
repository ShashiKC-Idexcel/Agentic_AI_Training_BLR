"""Lab 7 Part A — bare AgentCore entrypoint written by hand.

A minimal BedrockAgentCoreApp that shows the streaming event shape:
  thinking → chunk → chunk → done

No model call, no tools — just the scaffolding to understand what
the full main.py is building on top of.

Run:
    cd participants/venkatasai/agent
    python hello_runtime.py                 # starts on :8080

Test (second terminal):
    curl -N -X POST http://localhost:8080/invocations \
         -H "Content-Type: application/json" \
         -d '{"prompt": "hi there"}'

Expected output:
    data: {"type": "thinking", "content": "Processing..."}
    data: {"type": "chunk", "content": "You said: "}
    data: {"type": "chunk", "content": "hi there"}
    data: {"type": "done"}
"""

from bedrock_agentcore.runtime import BedrockAgentCoreApp

app = BedrockAgentCoreApp()


@app.entrypoint
async def hello_invocation(payload, context):
    # payload contains: {"prompt": "...", "authToken": "...", "sessionId": "..."}
    prompt = payload.get("prompt", "")

    # 1. thinking event — signals the agent is working
    yield {"type": "thinking", "content": "Processing...\n"}

    # 2. chunk events — the actual answer (streamed token by token in real agents)
    yield {"type": "chunk", "content": f"You said: "}
    yield {"type": "chunk", "content": prompt}

    # 3. done event — signals the response is complete
    yield {"type": "done"}


app.run()  # listens on 0.0.0.0:8080/invocations by default
