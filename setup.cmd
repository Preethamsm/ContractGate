@echo off
cd /d "%~dp0"
py -3.11 -m venv .venv || exit /b 1
set "PY=.venv\Scripts\python.exe"
%PY% -m pip install -e ".[dev]" || exit /b 1
%PY% -m ruff check . || exit /b 1
%PY% -m ruff format --check . || exit /b 1
%PY% -m pytest -q || exit /b 1
%PY% -m datagen.generate --today || exit /b 1
%PY% -m contractgate.cli validate-contracts || exit /b 1
%PY% -m contractgate.cli preview contracts/orders.yaml data/orders_clean.csv || exit /b 1
echo Setup complete. Database startup is optional.
