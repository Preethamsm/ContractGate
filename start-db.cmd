@echo off
cd /d "%~dp0"
docker info >nul || exit /b 1
if not exist .env .venv\Scripts\python.exe -c "import secrets; open('.env','x').write('POSTGRES_PASSWORD='+secrets.token_hex(24)+'\nCG_PORT=5433\n')" 
if not exist .env exit /b 1
docker compose up -d --wait || exit /b 1
docker compose exec -T db psql -U contractgate -d contractgate -v ON_ERROR_STOP=1 -f /docker-entrypoint-initdb.d/01-schema.sql || exit /b 1
docker compose exec -T db psql -U contractgate -d contractgate -c "\dv ops.*"
