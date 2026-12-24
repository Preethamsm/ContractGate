# ContractGate
Phase 1 • manufacturing CSV validation and PostgreSQL foundations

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

## Roadmap
Preview checks are implemented. Transactional loading, persisted quarantine, retry protection, version compatibility checks on PRs and Power BI report assembly remain future phases. CI currently verifies the foundations. The documents under docs/contractgate describe the full planned system.
