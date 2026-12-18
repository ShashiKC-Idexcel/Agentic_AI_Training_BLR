"""Lab 7 Part A - bare BedrockAgentCoreApp entrypoint that streams events.

    cd daily-code/abhishek/day-04/code
    python hello_runtime.py

    # In a second terminal (PowerShell on Windows):
    Invoke-WebRequest -Method POST http://localhost:8080/invocations `
      -Headers @{"Content-Type"="application/json"} `
      -Body '{"prompt": "hi"}' `
      -UseBasicParsing

    # Or curl on Linux/Mac:
    curl -N -X POST http://localhost:8080/invocations \
      -H "Content-Type: application/json" \
      -d '{"prompt": "hi"}'
"""

from bedrock_agentcore.runtime import BedrockAgentCoreApp

app = BedrockAgentCoreApp()


@app.entrypoint
async def agent_invocation(payload, context):
    prompt = payload.get("prompt", "")
    yield {"type": "thinking"}
    yield {"type": "chunk", "text": prompt}
    yield {"type": "chunk", "text": " (echo)"}
    yield {"type": "done"}


if __name__ == "__main__":
    app.run()
