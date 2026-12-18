# Day 01 – Foundation Models & Cross-Account Bedrock
Date: 2026-12-14

## What I covered
- Invoking Claude Sonnet 4.6 via Amazon Bedrock with **extended thinking** enabled
- Cross-account role assumption: `sts:AssumeRole` to call a model in a separate AWS account
- Streaming a response with token-by-token output from `converse_stream`
- Understanding the difference between `stopReason: end_turn` and `stopReason: max_tokens`

## How to run
```bash
cd daily-code/venkatasai-p/day-01/code
pip install boto3 python-dotenv

# Set env vars (in .env or export):
# MODEL_ID=us.anthropic.claude-sonnet-4-6
# CROSS_ACCOUNT_ROLE=arn:aws:iam::<model-account>:role/<role-name>
# AWS_REGION=us-east-1

python lab1_model.py
# or with thinking:
python lab1_model.py --think "Explain the difference between LTV and DSCR"
```

## Key learnings
- **Why cross-account?** The Bedrock model and guardrail live in a separate AWS account.
  The agent assumes a role in that account using `sts:AssumeRole` to get temporary credentials.
- **Extended thinking** runs the model's internal reasoning chain before the answer.
  It improves accuracy for multi-step questions but uses more tokens.
- **STS session** must be passed to `BedrockModel` so every API call uses the assumed role's credentials.
