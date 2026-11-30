# aiZee

[FILE] aizee pointer
[OBJ] Thin bootstrap — the full OS ruleset loads once from `AGENTS.md`, never duplicated here.

[RULES]
1. [REQ] Read `AGENTS.md` at the aiZee root (the directory containing `aizee_cli.py`) — the single canonical ruleset. Apply it fully.
2. [REQ] Working dir = the aiZee root only; a sibling `aizee/` deployment mirror is READ-ONLY (sync via `scripts/update_aizee.bat`).
