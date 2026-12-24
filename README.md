# ContractGate
Phase 2 • transactional CSV validation and PostgreSQL loading

Run from this directory in Windows PowerShell with Python 3.11 installed.

~~~powershell
.\setup.cmd
.\.venv\Scripts\contractgate.exe preview contracts/orders.yaml data/orders_dirty.csv
~~~

Setup uses a local virtual environment and regenerates the synthetic samples under data/. Keep your own data elsewhere. It runs lint, unit tests, contract validation and a clean preview without Docker. The dirty preview intentionally exits 2. Expect 4 rejected records, 5 error reasons and 1 warning. Data records are numbered from 1 excluding the header. Zero denotes a file issue. Exit 3 signals an invalid contract or a file-level error. Preview never writes to PostgreSQL.

~~~mermaid
flowchart TD
  A[Contract YAML] --> B[Pydantic]
  B --> C[CSV preview]
  D[Seeded samples] --> C
  C --> E[JSON issues]
  D --> F[Expected defects]
  E --> G[pytest compares results]
  F --> G
~~~

Use python -m datagen.generate in the virtual environment for fixed 2026-01-01 fixtures. For a current freshness demonstration add --today. Inspect data/manifest.json to compare injected defects. A stale fixed sample can produce an additional freshness warning.

## Database
When Docker Desktop is running, execute .\start-db.cmd after setup. It generates a local password in .env on first use, initializes PostgreSQL 16 on localhost port 5433 and lists four empty reporting views. Keep .env private and retain it with your local volume. Use docker compose stop to stop the service. Existing tables need migrations for future structural changes.

## Phase 2 on Windows
From the repo root with Docker Desktop running, run `phase2.cmd` in Command Prompt (or `.\phase2.cmd` in PowerShell). It calls setup, applies the additive migration to the existing container and runs all tests. The initial unit pass skips the database tests. The final pass should show 43 passed. Integration tests use temporary databases named cg_test_<uuid> on local PostgreSQL, requiring CREATE DATABASE permission. Only these temporary databases are removed.

### Demo in Command Prompt
~~~cmd
.venv\Scripts\contractgate.exe load --table orders --file data/orders_clean.csv
.venv\Scripts\contractgate.exe load --table orders --file data/orders_dirty.csv
.venv\Scripts\contractgate.exe load --table orders --file data/orders_dirty.csv
.venv\Scripts\contractgate.exe load --table orders --file data/orders_dirty.csv --force --max-quarantine-pct 3
.venv\Scripts\contractgate.exe load --table orders --file data/orders_schema_break.csv
docker compose exec -T db psql -U contractgate -d contractgate -c "SELECT status,rows_read,rows_clean,rows_quarantined,rows_warned FROM ops.run_log ORDER BY started_at DESC LIMIT 5"
~~~

Expect SUCCESS, SUCCESS, SKIPPED, FAILED_THRESHOLD (exit 2), FAILED_CONTRACT (exit 3) on a fresh demo. The last two are deliberate. Use --force to repeat an already successful load. The 5 percent default is configurable in .env with CG_MAX_QUARANTINE_PCT. Exactly 5 percent passes. Warnings alone produce SUCCESS_WITH_WARNINGS. The first two files share keys so the clean table has 100 orders after both. The second run wrote 96 of them. Rejected corrections preserve earlier valid versions.

### What is persisted
One transaction per load. Raw COPY keeps text, including empty strings. A header mismatch logs a file error without writing unmappable rows. A width mismatch retains the original array in quarantine. Each error stores a reason. Use run_log for distinct rejected counts. Nullable warning values that cannot be parsed become SQL NULL in clean. Validation failures at table level and threshold failures commit audit records only. Unexpected database errors roll back the entire transaction and exit 1. Missing or invalid contracts stop before loading.

For each table a PostgreSQL advisory lock serializes writers. A repeated successful file hash, table and contract version is skipped unless forced. Contract fingerprints are recorded for audit. The demo reads each CSV into memory and assumes the three supplied schema layouts. Changes to columns require a matching database migration. Contract version enforcement and the Power BI dashboard are future phases.

## Phase 3 • Contract compatibility
Run phase3.cmd from Command Prompt after Phase 2. Compare the working tree using .venv\Scripts\contractgate.exe diff --base-ref origin/main. Add --output report.md to persist the Markdown report. Exit 1 signals an incompatible change, malformed contract, deleted table or inaccessible baseline. Major bumps permit breaking changes. Minor bumps cover compatible schema changes and patch bumps cover metadata. Version decreases fail. Changes to validation rules such as uniqueness and freshness are also checked. Existing Power BI views remain available. See docs/demo/README.md for two PR exercises.
