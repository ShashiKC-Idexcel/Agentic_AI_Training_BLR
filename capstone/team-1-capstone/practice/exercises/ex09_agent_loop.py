"""Exercise 09 - a hand-written agent loop (Day 1 homework, 🚫 Claude Code Off).

Strands runs this loop for you. Write it once so you know what's inside.
The "model" here is a fake that returns scripted replies, so no AWS is needed.

Run the checks:  pytest practice/tests/test_ex09.py -q
"""


def run_agent(model, tools: dict, question: str, max_steps: int = 5):
    """Run the agent loop and return (final_text, messages).

    model(messages) returns one of:
      {"stop_reason": "tool_use", "tool": {"id": "t1", "name": "get_loan", "input": {"loan_id": "L-1"}}}
      {"stop_reason": "end_turn", "text": "The loan is open."}

    Loop:
      1. messages starts as [{"role": "user", "content": question}]
      2. reply = model(messages)
      3. end_turn  -> append {"role": "assistant", "content": text} and return (text, messages)
      4. tool_use  -> append {"role": "assistant", "tool_use": reply["tool"]}
                      run tools[name](**input); if the tool name is unknown, the result is
                      {"error": "unknown tool <name>"} (tell the model - don't crash)
                      append {"role": "tool", "tool_use_id": id, "content": result}
                      go back to 2
      5. More than max_steps model calls -> raise RuntimeError("max steps reached")
    """
    raise NotImplementedError("TODO - see the docstring above")
