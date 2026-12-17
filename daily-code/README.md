# Daily Code

Each candidate keeps their own folder here, with one sub-folder per training day.

```
daily-code/
└── <your-name>/
    ├── day-01/
    │   ├── README.md   # What you learned / how to run
    │   └── code/       # Your scripts, notebooks, etc.
    ├── day-02/
    └── ...
```

## How to add your work

1. Copy `_template` to `daily-code/<your-name>` (once).
2. Rename `day-XX` to the current day, e.g. `day-01`. For further days, copy that folder again.
3. Put code in `code/` and fill in the day's `README.md`.
4. Commit, push your branch, open a Pull Request.

## Tips

- Include a `requirements.txt` (or `package.json`) if your code needs packages.
- Never commit API keys. Use environment variables and an `.env.example`.
