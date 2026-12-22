# Day 1 checkpoints

## Lab 1
1. The call: laptop -> STS -> role -> Bedrock. Credentials at each arrow:
   - laptop -> STS: my SSO credentials from the `poc-agents` profile (POC agents account <POC_AGENTS_ACCOUNT>). `sts.assume_role` is called with `CROSS_ACCOUNT_ROLE` and a session name `bootcamp-<participant>`.
   - STS -> laptop: temporary AccessKeyId, SecretAccessKey and SessionToken for the role in the model account (<BEDROCK_ACCOUNT>). They expire.
   - laptop -> Bedrock: a boto3 Session built from those temporary credentials calls `bedrock-runtime` `converse` with the model id and the guardrail config. Bedrock sees the assumed role, not my SSO user.

2. My prediction vs what happened:
   - Prediction: the raw Converse call and the Strands call both return a short one-sentence answer through the same role and guardrail.
   - What happened: both worked. (Write here anything that surprised you.)

3. Why the deployed agent needs the role too:
   The model lives in a different AWS account from where the agent runs. The runtime's own identity has no permission to call Bedrock there, so the code must assume the cross-account role and use those credentials. The model account also only allows calls that carry the guardrail.

Break-it results (expected, confirm against what you saw when you ran each one):
- Wrong role ARN: `assume_role` fails with AccessDenied / invalid role, before any model call.
- AWS_REGION=us-west-2: the call fails or the model is not found, because the inference profile and setup are for us-east-1.
- MODEL_ID without "us.": Bedrock rejects it, because Sonnet 4.6 must be called through the US cross-region inference profile, not the bare model id.

## Lab 2
1. Where Strands gets each tool's name, description and schema:
   From the `@tool` decorator. The name is the function name, the description is the docstring, and the input schema is built from the type hints and the Args part of the docstring.

2. What happened with the docstring "Gets data.", and why:
   The model had nothing to tell it when to use the tool or what the input means, so tool choice becomes unreliable (wrong tool, or no tool). The docstring is the only instruction the model sees about the tool. (Add what you actually saw.)

3. The agent loop for "Which loans are open?":
   1. Strands sends the question, system prompt and tool specs to the model.
   2. The model replies with a tool call: `list_loans(status="open")`.
   3. Strands runs the Python function and gets the open loans.
   4. Strands sends the tool result back to the model.
   5. The model has what it needs and writes the final answer. The loop stops.

## Lab 1b
1. Two stream event types and what each contains:
   - `contentBlockDelta`: a piece of output. `delta.text` is answer text, `delta.reasoningContent.text` is thinking text.
   - `messageStop`: the end of the message, with `stopReason` (for example `end_turn`).
   - (`metadata` also carries token usage: `inputTokens`, `outputTokens`.)

2. When I'd turn thinking on and off (my timing: 2.41 s to first token with --think):
   - On: multi-step or analytical questions where a better answer is worth waiting for.
   - Off: simple lookups and chat replies where speed matters, since thinking delays the first answer token and costs more output tokens.
