# Agentic AI Training – Bangalore (BLR)

Welcome! This repository holds everything we build during the Agentic AI training: your **day-by-day code** and the **capstone projects**.

## Repository structure

```
Agentic_AI_Training_BLR/
├── daily-code/          # Every candidate's day-by-day exercises
│   ├── _template/       # Copy this to start your own folder
│   └── <your-name>/     # Your folder (you create this)
│       ├── day-01/
│       ├── day-02/
│       └── ...
├── capstone/            # Capstone projects, one folder per team
│   ├── _team-template/  # Copy this to start your team's folder
│   └── <team-name>/
└── resources/           # Slides, links, reference material
```

## For candidates – daily code

1. Clone the repo: `git clone https://github.com/ShashiKC-Idexcel/Agentic_AI_Training_BLR.git`
2. Create your own branch: `git checkout -b <your-name>`
3. Copy `daily-code/_template` to `daily-code/<your-name>` (use lowercase, hyphens, e.g. `asha-rao`).
4. Each day, rename `day-XX` to the day number (`day-01`, `day-02`, ...) and put your code in its `code/` folder. Add notes to that day's `README.md`.
5. Commit and push your branch, then open a Pull Request to `main`.

Details: [daily-code/README.md](daily-code/README.md)

## For capstone group leaders

1. Copy `capstone/_team-template` to `capstone/<team-name>`.
2. Fill in the team `README.md` (problem, architecture, how to run, team members).
3. Put code in `src/` and diagrams/docs in `docs/`.
4. Push on a branch and open a Pull Request.

Details: [capstone/README.md](capstone/README.md)

## Ground rules

- **Never commit secrets** (API keys, tokens, `.env` files). Use `.env.example` with placeholder values instead.
- Don't edit other candidates' or teams' folders.
- Keep commits small, with clear messages (e.g. `day-03: add tool-calling agent`).
