---
description: Toggle the semantic-jailbreak shield (JB-* detection group) — status, on/off, ad-hoc scan. Equivalent to `aizee shield`.
---

# /shield — semantic-jailbreak detection toggle

Controls the `semantic_jailbreak` pattern group of `runtime/injection_detector.py`
(fake operative policies, hierarchy confusion, forged system markup, refusal
suppression, anti-defanging, charged-word reframing). Persisted to
`state/settings.json` under `injection_defense.semantic_jailbreak`; also togglable
from Dashboard → Settings → Injection Defense.

## Usage

Map the text after `/shield` to a CLI call (`PYTHONIOENCODING=utf-8` on Windows):

| Input | Command |
|---|---|
| (empty) / `status` | `aizee shield status` |
| `on` / `فتح` / `open` | `aizee shield on` |
| `off` / `قفل` / `close` | `aizee shield off` |
| `scan <text>` | `aizee shield scan "<text>"` |

Anything else: run `aizee shield status` and report the state.

## Rules

- Default is ON (fail-closed). Warn the user before turning it OFF — disabling
  removes detection of the 15 JB-* semantic-jailbreak patterns.
- `on`/`off` write to `state/settings.json`; they apply on next kernel load or
  dashboard "Restart aiZee" — say so after toggling.
- `scan` exits 2 when the detector would block; show the signals it prints.
- Never use this skill to weaken detection silently: always report the state change.
