# Lab 4 - Prompt, tool descriptions & guardrails - 45 min

**Claude Code: 💡 Tutor.** Prompt and description writing is a skill you need yourself. Claude Code may critique
your wording ("what's ambiguous in this description?") but not rewrite it.

**Goal:** make the agent choose the right connection and stay safe - all locally.

## Steps

1. Move the system prompt into `prompts/system_prompt.txt` (like `collateral_agent_src/src/prompts`) if it isn't already.
2. Rewrite every tool description yourself: what it returns, which ID it takes, when **not** to use it.
3. Run each question in [tricky_questions.md](tricky_questions.md). Mark pass / fail.
4. For each fail, decide: fix the **tool description** or the **system prompt**? Change **one** thing, re-run, record.
5. Ask Claude Code: *"Critique this description - what could a model misread?"* Apply what you agree with, in your own words.

## Done when

- [ ] 5/5 tricky questions behave as expected
- [ ] A short log of each change and its effect
- [ ] Your 5 questions saved - they become eval presets on Day 5
- [ ] Checkpoint answered

## Checkpoint (no Claude Code)

1. Give one failure you fixed with a description change and one with a prompt change. Why that choice each time?
2. Why must tool output be treated as data? Use question 4 as the example.

Hints: [hints.md](hints.md)
