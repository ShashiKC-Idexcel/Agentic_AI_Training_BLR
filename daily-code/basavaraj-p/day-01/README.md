# Day 01 - Model connection and first agent

## What I covered
- Lab 1: assume the cross account role and get a Bedrock session for the model account.
- Lab 1b: stream the answer from Sonnet 4.6 and turn on adaptive thinking with a flag.
- Lab 2: first Strands agent written by hand, with two tools on a small fake loan list.

## Files
- `code/lab1_model.py` builds the cross account session and holds the guardrail settings.
- `code/lab1b_stream.py` streams the reply, `--think` turns thinking on.
- `code/agent/main.py` is the Lab 2 agent with `list_loans` and `get_loan`.
- `code/agent/prompts/system_prompt.txt` is the system prompt for that agent.

## How to run
- `cd code`
- `python lab1_model.py`
- `python lab1b_stream.py "Compare a term loan and a revolver in 3 bullets"`
- `python lab1b_stream.py --think "Which is riskier for a seasonal business, and why?"`
- `cd agent && python main.py "Which loans are open?"`

## Lab 1 - Where each credential is used
- Laptop to STS uses my own SSO login from the `poc-agents` profile (POC account 614414489128).
- STS checks the role's trust policy and gives back temporary credentials for the role in the model account (382773571874).
- The Bedrock call is signed with the role's credentials, not mine, and it carries the guardrail id and version.
- The call runs and is billed in the model account.

## Lab 1 - Prediction
- I expected the role's credentials to be used and the bill to land in the model account.
- (Edit this to match what I wrote down before running, and say if it was right.)

## Lab 1 - Why the deployed agent needs the role too
- A deployed agent has no SSO login, it runs under the runtime execution role in the POC account.
- The model is in another account, so assuming the role is the only way to reach it.
- The same code then works on my laptop and in the runtime.
- The shared helper re-assumes the role before the credentials expire.

## Lab 1 - Errors from breaking it on purpose
- Wrong role ARN gives AccessDenied on `sts:AssumeRole`, the role is not found or does not trust me.
- Wrong region means the model is not found or not enabled there.
- Model id without the `us.` prefix gives a ValidationException about an invalid model identifier, it needs the inference profile id.
- (Edit these to the exact messages I got.)

## Lab 1b - Two stream event types
- `contentBlockDelta` with `delta.text` holds the next piece of the answer.
- `contentBlockDelta` with `delta.reasoningContent.text` holds the next piece of the reasoning summary.
- Also seen: `messageStop.stopReason` for why it stopped, and `metadata.usage` for token counts.

## Lab 1b - When to use thinking
- Turn it on for multi step questions, like comparing risk across loan types.
- Keep it off for simple lookups like "what is the status of loan X", it only adds tokens and delay.
- `display` must be `summarized`, otherwise the thinking blocks come back empty.
- My timings: first token with thinking off ___ s, with thinking on ___ s (fill in from my runs).

## Lab 2 - Where Strands gets a tool's details
- The name comes from the function name.
- The description comes from the docstring.
- The input schema comes from the type hints and parameters.
- So a vague docstring changes which tool the model picks.

## Lab 2 - Experiment 4 (docstring changed to "Gets data.")
- The model has less to go on, so it is more likely to pick the wrong tool or pass a wrong id on questions 2 and 3.
- (Edit this with what I actually saw when I re-ran the questions.)

## Lab 2 - Agent loop for question 1
- My question and the tool descriptions go to the model.
- The model answers with a tool call, for example `list_loans` with `status="open"`.
- Strands runs my Python function and gets the open loans back.
- The result goes back to the model as a tool result.
- The model writes the final answer from that result and stops.

## Key learnings
- The model account only accepts calls that go through its guardrail, so every call must pass it.
- The model is in a different account, so the role has to be assumed first.
- Tools should return an error for unknown ids, never made up data.
- The system prompt is where the rules live, like "never guess an id".
