from bedrock_agentcore.runtime import BedrockAgentCoreApp

app = BedrockAgentCoreApp()

@app.entrypoint
async def agent_invocation(payload, context):
    prompt = payload.get("prompt", "")

    # 1. Yield thinking event
    yield {"type": "thinking"}

    # 2. Echo prompt back as two chunks
    yield {"type": "chunk", "text": prompt[:len(prompt)//2]}
    yield {"type": "chunk", "text": prompt[len(prompt)//2:]}

    # 3. Done event
    yield {"type": "done"}

if __name__ == "__main__":
    app.run()
