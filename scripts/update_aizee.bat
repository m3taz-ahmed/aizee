@echo off
REM === aiZee Sync Script: .ai -> aizee ===
REM Mirrors the working directory (.ai) into the deployment folder (aizee).
REM Usage: scripts\update_aizee.bat
REM
REM [DIR-01] .ai is the ONLY working directory. aizee is READ-ONLY except via this script.
REM
REM robocopy /MIR = exact mirror: new files copied, changed files updated,
REM files retired from .ai are DELETED from aizee (stale-path cleanup).
REM Exclusion lists below keep runtime state, secrets, and regenerable output out.

setlocal enabledelayedexpansion

REM Derive paths relative to this script's location (portable across machines).
REM Source = parent of scripts/ dir (the .ai working directory).
REM Target = sibling "aizee" deployment folder (override via AIZEE_DEPLOY env if needed).
set "SOURCE=%~dp0.."
if defined AIZEE_DEPLOY (set "TARGET=%AIZEE_DEPLOY%") else (set "TARGET=%~dp0..\..\aizee")

echo === aiZee Sync: %SOURCE% -^> %TARGET% ===

if not exist "%TARGET%" (
    echo ERROR: Target directory %TARGET% does not exist.
    pause
    exit /b 1
)

REM Self-mirror guard: if this copy lives inside the deployment folder,
REM SOURCE resolves to the target itself and /MIR would be a no-op.
for %%I in ("%SOURCE%") do set "SRCNORM=%%~fI"
for %%I in ("%TARGET%") do set "TGTNORM=%%~fI"
if /I "%SRCNORM%"=="%TGTNORM%" (
    echo This script syncs the .ai working directory into the aizee deployment folder.
    echo You are running the DEPLOYMENT copy - run it from .ai\scripts\ instead.
    pause
    exit /b 1
)

REM Safety: /MIR deletes extra files in TARGET. Refuse to run unless TARGET
REM looks like an aiZee deployment (has the package markers).
if not exist "%TARGET%\pyproject.toml" (
    echo ERROR: %TARGET% has no pyproject.toml - refusing to mirror into a non-aiZee dir.
    pause
    exit /b 1
)
if not exist "%TARGET%\config.py" (
    echo ERROR: %TARGET% has no config.py - refusing to mirror into a non-aiZee dir.
    pause
    exit /b 1
)

REM --- Mirror pass: everything except the excluded dirs/files below. ---
REM Excluded dirs: VCS internals, runtime/learned state, regenerable output.
REM Excluded files: secrets, generated configs, local overrides, scratch notes.

robocopy "%SOURCE%" "%TARGET%" /MIR /R:2 /W:2 /NFL /NDL /NP /NJH /XJ ^
    /XD .git .ai temp state brain backups graphify-out htmlcov .mypy_cache .pytest_cache .ruff_cache __pycache__ node_modules .venv venv abstracts .idea .claude .devin aizee.egg-info "%SOURCE%\tools" archives "%SOURCE%\.agents\skills" ^
    /XF .env .coverage *.pyc *.pyo *.log .aizee-version settings.json settings.local.json mcp_config.local.json config.local.json notes-*.md implementation_plan.md GRAPH_REPORT.md GAMES.md
set "RC1=%ERRORLEVEL%"

REM --- .claude pass: configs/skills, minus machine-generated settings.json ---
robocopy "%SOURCE%\.claude" "%TARGET%\.claude" /MIR /R:2 /W:2 /NFL /NDL /NP /NJH ^
    /XD __pycache__ ^
    /XF settings.json settings.local.json *.pyc *.pyo
set "RC2=%ERRORLEVEL%"

REM --- .devin pass: skills/config, minus local override files ---
robocopy "%SOURCE%\.devin" "%TARGET%\.devin" /MIR /R:2 /W:2 /NFL /NDL /NP /NJH ^
    /XD __pycache__ ^
    /XF mcp_config.local.json config.local.json *.pyc *.pyo
set "RC3=%ERRORLEVEL%"

REM robocopy success = exit code < 8 (0 nothing, 1 copied, 2+ extras/mismatches).
if %RC1% GEQ 8 ( echo ERROR: main mirror failed ^(robocopy %RC1%^) & pause & exit /b %RC1% )
if %RC2% GEQ 8 ( echo ERROR: .claude mirror failed ^(robocopy %RC2%^) & pause & exit /b %RC2% )
if %RC3% GEQ 8 ( echo ERROR: .devin mirror failed ^(robocopy %RC3%^) & pause & exit /b %RC3% )

REM --- Refresh deployment version stamp. .aizee-version is excluded from
REM robocopy because it is per-install state, but it must still track the
REM synced source version or doctor/update checks report a stale install.
set "AIZEE_VERSION="
for /f "usebackq tokens=2 delims== " %%V in (`findstr /R /C:"^version *=" "%SOURCE%\pyproject.toml"`) do (
    if not defined AIZEE_VERSION set "AIZEE_VERSION=%%~V"
)
if defined AIZEE_VERSION (
    >"%TARGET%\.aizee-version" echo %AIZEE_VERSION%
    echo Version: %AIZEE_VERSION%
) else (
    echo WARN: could not read version from %SOURCE%\pyproject.toml - stamp unchanged
)

echo.
echo === Sync Complete ===
echo Verify with: cd %TARGET% ^&^& python eval\harness.py
echo.

REM --- Package reinstall: keep site-packages code in lockstep with the
REM mirror. Wheels carry code only, so a sync that changed code leaves the
REM installed CLI stale until pip rebuilds it. sync_installed_pkg.py only
REM reinstalls on real drift (version or payload) — same-content runs are a
REM strict no-op, and editable installs stay untouched.
REM The interpreter MUST be the one beside aizee.exe — resolved via
REM "where aizee.exe" below — a bare "python" would install into the wrong env.
set "AIZEE_PY="
for /f "delims=" %%I in ('where aizee.exe 2^>nul') do (
    if not defined AIZEE_PY set "AIZEE_PY=%%~dpI..\python.exe"
)
if defined AIZEE_PY if exist "%AIZEE_PY%" (
    echo === Package sync: "%AIZEE_PY%" "%~dp0sync_installed_pkg.py" "%TARGET%" ===
    "%AIZEE_PY%" "%~dp0sync_installed_pkg.py" "%TARGET%"
    if !ERRORLEVEL! NEQ 0 (
        echo WARN: package reinstall failed - the CLI may keep running stale code.
        echo Re-run manually: "%AIZEE_PY%" -m pip install --upgrade "%TARGET%"
    )
) else (
    echo Package sync: no pip-installed aizee.exe on PATH - skipped
    echo ^(editable/shim installs track the source tree - nothing to sync^)
)
echo.

REM --- Advisory: external deps check (deps.yaml). Non-blocking. ---
REM Features declare the software they need in deps.yaml; report what this
REM machine is missing so synced features never fail silently.
where aizee >nul 2>nul
if %ERRORLEVEL% EQU 0 (
    aizee deps check
) else (
    echo deps: aizee CLI not on PATH - run "python aizee_cli.py deps check" from the root
)
echo.
pause
endlocal
exit /b 0
