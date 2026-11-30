---
description: Adopt the aiZee persona set for the task — semantic pick from the Persona Menu in AGENTS.md.
---

# انتحل الشخصيات والتقنيات المناسبه

Adopt the appropriate aiZee personas, skills, and tech-stack references for this request — equivalent to the `#انتحل` persona command.

1. Task description = the text after `/persona` if any; otherwise the user's most recent request.
2. Pick the persona set **semantically** from the Persona Menu in `AGENTS.md` (domain hints + lords columns) — no detection CLI call. If 2+ personas are genuinely tied, pick the closest and note it, or ask the user once.
3. `--cli` opt-in ONLY: when the user passes `--cli` / `#redetect --cli` or asks for an audit, run `aizee persona detect --multi "<task description>"` (`PYTHONIOENCODING=utf-8` on Windows) — it is a keyword-ranked fallback, weaker on non-English text; treat output as a hint, not a verdict.
4. ADOPT the set (primary first): read each `skills/<name>/SKILL.md` (or flat `skills/<name>.md`) under the aiZee root before acting; load lord files only when the sub-task genuinely enters that lord's domain.
5. Apply [VER-01]: read the project lockfile for the exact version before loading any `tech-stack/<pkg>-<ver>.md`.
6. Continue the task under the adopted set. State it in one line: `persona → <CODE> — <one-line reason>`.
7. Domain-miss fallback: if no persona skill matches the task domain, run `aizee find <task description>` before implementing.
