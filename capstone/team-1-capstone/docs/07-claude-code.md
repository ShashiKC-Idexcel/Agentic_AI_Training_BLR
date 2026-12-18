# 07 - Working with Claude Code (without skipping the learning)

Claude Code could finish every lab here in minutes - and you'd leave knowing nothing. So each lab says **how much**
Claude Code you may use. After the bootcamp, at work, you'll use it as a Builder; this week is about earning that.

## The three levels

| Level | Icon | You do | Claude Code does |
|---|---|---|---|
| **Off** | 🚫 | Type everything yourself; use hints and docs | Nothing (may explain an error message in a sentence) |
| **Tutor** | 💡 | Write the code | Explains, asks you questions, points to the reference file - never writes the answer |
| **Builder** | 🛠 | Brief it, review every line, answer its questions about the code | Writes code |

| Day | Level |
|---|---|
| Day 1 - Python refresher, Lab 1, Lab 1b, Lab 2 | 🚫 Off |
| Day 2-3 - Part A of each lab (the connection itself) | 💡 Tutor |
| Day 2-3 - Part B (more of the same) | 🛠 Builder |
| Day 4-5 | 🛠 Builder (+ explain-back) |

The repo's [CLAUDE.md](../CLAUDE.md) tells Claude Code these rules, so it will push back if you ask it to "just do" an Off or Tutor lab.

## Set Claude Code up for the week

1. Open Claude Code **in the `cync-agent-bootcamp` folder** so it reads the bootcamp's `CLAUDE.md`.
2. Turn on the **Learning** output style (`/output-style`, choose *Learning*). In this style Claude Code
   leaves parts of the code for you to write and explains its choices.
3. Keep the `cync-los-ai-agents-service` repo available for it to read as the reference.

## Explain-back checkpoints

Every lab ends with a **checkpoint**: a few questions you answer **in your own words, without Claude Code**, in
`participants/<YOUR_NAME>/notes/day-N.md`. The trainer picks people at random to answer out loud. A lab isn't
done until its checkpoint is.

## Tutor-mode prompts that work

- "Explain what this error means - don't fix it."
- "Which file in cync-los-ai-agents-service shows how the token reaches a tool? Just the path and the function."
- "Ask me 3 questions to check I understand AuthTokenHook."
- "My code does X but I expected Y. Give me a hint, not the answer."

## Builder brief template (Day 2-3 Part B, Day 4-5)

```
Goal: <one sentence - what should exist when done>
Follow: <reference folder/file in cync-los-ai-agents-service>
Constraints:
- POC account only; do not touch buildspec.yml or the dev pipeline
- No tokens, secrets or account IDs in code; config from env vars
- Write tools only behind the confirmation gate (capstone/starter/mcp/tools/crud_tools.py); POC test tenant only
First: show me a plan and the files you will create. Wait for my OK.
```

## Review checklist (before you run anything it wrote)

- [ ] It followed the reference pattern, not an invented one
- [ ] No hardcoded tokens, URLs, account IDs or ARNs
- [ ] Every HTTP call has a timeout and a clear error message
- [ ] Tool descriptions say what the tool returns and which ID it takes
- [ ] Nothing logs the token or customer data
- [ ] **You can explain every line** - if not, ask it to explain, then rewrite that part yourself
