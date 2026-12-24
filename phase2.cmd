@echo off
setlocal
cd /d "%~dp0"
call setup.cmd || exit /b 1
call start-db.cmd || exit /b 1
set CG_INTEGRATION=1
.venv\Scripts\python.exe -m pytest -q || exit /b 1
echo Phase 2 verified. Sample loads can now be run from the CLI.
