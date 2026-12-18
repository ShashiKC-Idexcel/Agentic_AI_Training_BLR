# Team 2 Capstone — Eval Presets

5 saved questions used for demo and testing. Run each with:
    python invoke.py "<question>"

For write scenarios requiring confirmation:
    python invoke.py "<question>"                        # Turn 1 — preview
    python invoke.py --session <id-from-turn-1> "Yes"   # Turn 2 — confirm

---

## Eval 1 — READ: List all collateral types

**Question:**
```
Show me all collateral types available in the system
```

**Expected behaviour:**
- Agent calls `list_collateral_types`
- Returns 1800+ types sorted: system types (is_base=true) first, then custom
- Shows each type with mainTypeId, mainTypeName, typeCode, isBase flag
- System types like "Commercial Real Estate (CRE)", "Equipment", "Account Receivables" appear first
- Agent does NOT call any write tool

**Tool(s) called:** `list_collateral_types`

---

## Eval 2 — READ: Get subtypes with lien position resolved

**Question:**
```
What subtypes are available under Equipment? Show me their LTV and lien positions.
```

**Expected behaviour:**
- Agent calls `list_collateral_types` to find Equipment's mainTypeId (1002969)
- Then calls `get_collateral_subtypes(main_type_id=1002969)`
- Returns ~15 subtypes including Agriculture, Construction, Medical, Office, Transportation
- LTV shown as a number (e.g. 80)
- Lien position shown as "1st", "2nd" etc. — NOT as catalog ID 1000008
- Agent presents as a table or structured list

**Tool(s) called:** `list_collateral_types`, `get_collateral_subtypes`

---

## Eval 3 — READ: View a collateral record

**Question:**
```
Show me the full details of collateral XYZ0045836COL
```

**Expected behaviour:**
- Agent calls `get_collateral_snapshot(collateral_id="XYZ0045836COL")`
- Returns: name="Bootcamp Test Equipment - Venkatasai", type="Equipment",
  sub_type="Agriculture", value=150000, status=Active
- Shows owners list with entity ID and ownership %
- Shows pledge_count (0 or more pledges listed)
- Agent does NOT call create/update/delete

**Tool(s) called:** `get_collateral_snapshot`

---

## Eval 4 — WRITE: Create type, preview → confirm

**Question (Turn 1):**
```
Create a new collateral type called Demo Test Assets
```

**Expected behaviour (Turn 1 — preview):**
- Agent calls `create_collateral_type(main_type_name="Demo Test Assets")`
- Tool returns requiresConfirmation=true with preview:
  - mainTypeName: "Demo Test Assets"
  - typeCode: "demo_test_assets" (auto-derived)
  - note: typeCode cannot be changed after creation
- Agent shows preview and asks user to confirm — ENDS TURN
- Nothing is written to the LOS

**Question (Turn 2 — same session):**
```
Yes, create it
```

**Expected behaviour (Turn 2 — write):**
- Agent calls same tool with confirmationToken
- Tool writes to LOS: POST /collateral/mainType
- Returns: success=true, mainTypeId (a new number), mainTypeName, typeCode
- Agent confirms creation

**Tool(s) called:** `create_collateral_type` (twice — preview then write)

---

## Eval 5 — WRITE: Change before confirming (gate rejects old token)

**Question (Turn 1):**
```
Create a collateral type called Temp Demo Type
```

**Expected behaviour (Turn 1 — first preview):**
- Returns preview: mainTypeName="Temp Demo Type", typeCode="temp_demo_type"
- confirmationToken is bound to these exact args

**Question (Turn 2 — same session, change name):**
```
Actually, name it Temp Demo Version Two instead
```

**Expected behaviour (Turn 2 — new preview, old token rejected):**
- Agent calls `create_collateral_type(main_type_name="Temp Demo Version Two")`
- OLD confirmationToken does not match new args → token rejected
- New preview generated: mainTypeName="Temp Demo Version Two", typeCode="temp_demo_version_two"
- New confirmationToken returned
- Agent shows new preview and asks to confirm again

**Key point demonstrated:** Changing any detail invalidates the token → forces a new preview.
The gate cannot be bypassed by reusing a stale token.

**Tool(s) called:** `create_collateral_type` (twice with different args)

---

## Running the Evals

```bash
cd "C:/Users/venkatasai.p/Documents/Cync Agentic AI/cync-los-ai-agents-service/cync-agent-bootcamp"
source .venv/Scripts/activate
cd teams/team-2/capstone

# Eval 1
python invoke.py "Show me all collateral types available in the system"

# Eval 2
python invoke.py "What subtypes are available under Equipment? Show me their LTV and lien positions."

# Eval 3
python invoke.py "Show me the full details of collateral XYZ0045836COL"

# Eval 4 — Turn 1
python invoke.py "Create a new collateral type called Demo Test Assets"
# Copy session ID from output, then:
python invoke.py --session <session-id> "Yes, create it"

# Eval 5 — Turn 1
python invoke.py "Create a collateral type called Temp Demo Type"
# Same session, change the name:
python invoke.py --session <session-id> "Actually, name it Temp Demo Version Two instead"
# Shows new preview with new token (old token rejected)
```
