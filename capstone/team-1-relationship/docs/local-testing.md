# Test your changes locally in the chat UI

Run the agent on your laptop and chat with it in the browser - no deploy needed.
Only the model (Sonnet 4.6) and the LOS API are called over the network.

```
Chat UI (browser)  ->  Agent (your laptop)  ->  Tools (your laptop)  ->  LOS API
                           |
                           +->  Sonnet 4.6 model
```

All settings come from **one file: `.env` in the `team-1-relationship` folder.**

---

## 1. One-time setup

In Git Bash, go to the `team-1-relationship` folder and create your settings file:
```bash
cp .env.example .env
```
Open `.env` and fill in every empty value - `PARTICIPANT`, `TENANT_TOKEN`, and the ones marked
"from the trainer". Leave `SERVICE_REPO` empty.

You also need a Python venv with the packages from `requirements.txt`:
- in the **bootcamp** copy, use the bootcamp's venv: `source ../../.venv/Scripts/activate`
- in the **training repo** copy, create one here once:
  `python -m venv .venv && source .venv/Scripts/activate && pip install -r requirements.txt`

---

## 2. Before each session

Sign in to AWS (the agent needs it to reach the model):
```bash
aws sso login --profile poc-agents
```

---

## 3. Start the three parts

Open **three** Git Bash windows. In **each** one, first run (use your venv line from step 1):
```bash
cd <path to>/team-1-relationship
source ../../.venv/Scripts/activate      # or: source .venv/Scripts/activate
set -a; source .env; set +a
```

Then start one part per window, **in this order**.

**Window 1 - the tools**
```bash
python src/mcp/server.py
```
Ready when you see: `Uvicorn running on http://0.0.0.0:8000`

**Window 2 - the agent**
```bash
(cd src/agent && python main.py)
```
Ready when you see: `Loaded 10 tools from the gateway`

**Window 3 - the chat UI**
```bash
export AGENT_LOCAL_URL=http://localhost:8080/invocations
streamlit run src/ui.py --server.address localhost
```

---

## 4. Open the chat

Go to **http://localhost:8501**.

Check the sidebar says **Agent: local**. If it shows a stack name instead, you are talking to the deployed
agent - stop window 3 and start it again with the `export` line.

Try a question to check it works:
```
Show me the details for relationship XYZ0000254C
```
You should get the Queen Industries details. Window 1 shows `GET /relationships/XYZ0000254C -> 200`.

---

## 5. Test your change

Edit the code, restart what the table says, then ask your question again in the chat.

| You changed | Restart |
|---|---|
| A tool - anything in `src/mcp/tools/` | Window 1, then window 2 |
| The prompt - `src/agent/prompts/system_prompt.txt` | Window 2 |
| `src/agent/main.py` | Window 2 |
| `.env` | All three windows (run the `source .env` line again first) |
| `src/ui.py` | Nothing - click **Rerun** in the browser |

To restart a window: press `Ctrl+C` in it, then run its start command again.
Click **New conversation** in the sidebar to start a fresh chat.

**Testing a write** (create, update, delete): the first answer must be a **preview**, and nothing is saved
until you reply `yes` in the same chat. Writes are real - use test records only, and delete them afterwards.

---

## 6. Stop

Press `Ctrl+C` in all three windows.

---

## If something goes wrong

| What you see | What to do |
|---|---|
| `Address already in use` | An old one is still running. Close the old window, or press `Ctrl+C` in it. |
| Window 2 says `Loaded 0 tools` | Window 1 is not running. Start it, then restart window 2. |
| Window 2 fails with `CROSS_ACCOUNT_ROLE` / `KeyError` | You skipped `set -a; source .env; set +a` in that window. |
| Chat shows `Connection refused` | Window 2 is not running. |
| Sidebar does not say **Agent: local** | Restart window 3 with the `export AGENT_LOCAL_URL=...` line. |
| `Token has expired and refresh failed` | Run `aws sso login --profile poc-agents`, then restart window 2. |
| The agent says "sign in again" or a tool returns 401 | `TENANT_TOKEN` in `.env` has expired. Put a new one in `.env`. |
| A tool returns 403 | Its LOS path starts with `/relationship/...` - remove that prefix. |
| Your new tool is not used | Check window 2 lists it in `Loaded ... tools`, and make its description say clearly when to use it. |
