# aiZee — Agent-Readable Install Contract

Machine-readable boundaries for any agent installing, updating, or uninstalling
aiZee. Read this BEFORE running `install.bat`, `update.bat`, or `uninstall.bat`.

## Contract: `aizee.install.v2`

```yaml
schema: aizee.install.v2
contract_version: 2
entry_points:
  install: install.bat      # first-time install into the deployment root
  update: update.bat        # sync working repo -> deployment root
  uninstall: uninstall.bat  # remove deployment root
  backup: backup.bat        # snapshot deployment root
  restore: restore.bat      # restore a snapshot
boundaries:
  # Hard limits — violating any of these aborts the operation.
  - DO NOT run the core install, update, backup, restore, or uninstall flows
    with elevation (sudo / Run-As-Administrator).
  - The ONLY permitted elevation is the optional local_hostname component below,
    after explicit human opt-in, and only for its managed hosts block.
  - DO NOT modify files inside the deployment root directly — it is read-only;
    changes land via update.bat from the working repo only.
  - DO NOT pass user-supplied paths to any script; scripts take no arguments.
  - DO NOT run install.bat when the deployment root already exists — back up
    first, then decide.
  - DO NOT run uninstall.bat without explicit human approval — it deletes the
    deployment root.
  - DO NOT interrupt update.bat mid-run; partial sync leaves the deployment
    root inconsistent.
workspace:
  writes_allowed:
    - <deployment_root>            # the scripts' own target
    - <repo>/state/                # runtime state
    - <repo>/brain/                # project memory (gitignored, fail-closed)
  writes_forbidden:
    - anywhere outside the two roots above
    - system directories, PATH entries, shell profiles
  write_exceptions:
    - component: local_hostname
      target: hosts_file_managed_block_only
optional_components:
  local_hostname:
    purpose: Optional friendly dashboard URL http://aizee:29265/
    enabled_by_default: false
    required_for_core_install: false
    activation:
      explicit_human_opt_in_required: true
      silent_or_implicit_activation_allowed: false
      automation_requires_exact_operation_opt_in: true
    elevation:
      windows: UAC consent only
      posix: sudo consent only
      scope: add or remove only the managed hosts block defined below
      forbidden:
        - elevating the core installer, updater, uninstaller, backup, or restore flow
        - changing unmanaged hosts entries
        - changing any other system file, registry key, service, PATH entry, or shell profile
    hosts_block:
      windows_path: C:\Windows\System32\drivers\etc\hosts
      posix_path: /etc/hosts
      begin_marker: "# >>> aizee local dashboard >>>"
      end_marker: "# <<< aizee local dashboard <<<"
      managed_entry: "127.0.0.1 aizee"
      canonical_url: "http://aizee:29265/"
    safety_rules:
      - Never alter, delete, reorder, or rely on unmanaged hosts entries.
      - The managed block contains only its markers, optional comments or blank lines, and the single managed entry.
      - If an unmanaged aizee mapping points anywhere other than 127.0.0.1, abort the component and report the conflict.
      - If an unmanaged aizee mapping already points at 127.0.0.1, do not claim ownership of it and never remove it.
      - If marker lines are malformed or orphaned, abort installation and leave them untouched; uninstall may remove only valid paired blocks.
      - Write only after inspecting the full hosts file; preserve unmanaged lines byte-exactly and preserve the hosts file's existing permissions/ACLs.
      - Uninstall may remove only the marker-delimited managed block; a missing block is success.
      - The dashboard remains available at http://127.0.0.1:29265/ when this component is disabled or fails.
verify:
  # Run AFTER install/update — must all pass before declaring done.
  - aizee doctor                  # 49/49 checks
  - aizee version                 # matches pyproject.toml
  - aizee security scan --quick   # 0 blockers
secrets:
  # Scripts never prompt for or echo secrets. If a step asks for a token or
  # prints one, abort and report.
  - NEVER set AIZEE_INTEGRITY_KEY inside the deployment root state dir.
```

## Human notes

- The working repo and the deployment root are different directories; only
  `update.bat` may copy between them.
- These boundaries apply to agents AND humans. If a script violates one, the
  script has a bug — do not work around it.
- The v2 local-hostname exception is intentionally narrow: it exists only so an
  opt-in installer component can manage the `127.0.0.1 aizee` hosts block. It
  does not authorize elevated core installation, unrelated hosts edits, or any
  other system write.
