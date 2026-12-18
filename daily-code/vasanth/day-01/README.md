# Day 01 – Calling the model

**Date:** 2026-12-14

## What I covered
- Lab 1: assume the cross-account role and call Sonnet 4.6 in the model account through the guardrail.
- Lab 1b: stream the answer, with optional adaptive thinking (`--think`).
- [errors.md](errors.md): the mistakes I hit (wrong role ARN, wrong region, wrong model id) and what AWS answered.

## How to run
```bash
cd code
python lab1_model.py
python lab1b_stream.py "Compare a term loan and a revolver in 3 bullets"
python lab1b_stream.py --think "Which is riskier for a seasonal business, and why?"
```

## Key learnings / questions
- The model is in another AWS account, so every call goes through an assumed role and a guardrail.
