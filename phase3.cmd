@echo off
setlocal
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe exit /b 1
call start-db.cmd || exit /b 1
set CG_INTEGRATION=1
.venv\Scripts\python.exe -m ruff check . || exit /b 1
.venv\Scripts\python.exe -m ruff format --check . || exit /b 1
.venv\Scripts\python.exe -m pytest -q || exit /b 1
.venv\Scripts\contractgate.exe validate-contracts || exit /b 1
.venv\Scripts\contractgate.exe diff --base-ref origin/main || exit /b 1
echo Phase 3 local checks passed.
