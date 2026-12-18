from bedrock_agentcore.runtime import BedrockAgentCoreApp

app = BedrockAgentCoreApp()

@app.entrypoint
async def agent_invocation(payload, context):
    prompt = payload.get("prompt", "")

    mid = len(prompt) // 2                          # middle of the string

    yield {"type": "thinking"}                      # 1. "I'm thinking."
    yield {"type": "chunk", "text": prompt[:mid]}   # 2. first half  (check field name in docs/05)
    yield {"type": "chunk", "text": prompt[mid:]}   # 3. second half
    yield {"type": "done"}                          # 4. "I'm done."

if __name__ == "__main__":
    app.run()                                       # local: POST http://localhost:8080/invocations