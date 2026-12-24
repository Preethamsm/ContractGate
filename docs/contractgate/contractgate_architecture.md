# ContractGate - Architecture

## 1. System overview
ContractGate is a single Python package (`contractgate`) with a CLI, a PostgreSQL database with four schemas, and a
GitHub Actions workflow. There is no long-running service: each command runs, writes to the database, and exits with a code.

```
 CSV / API
    |
    v
 [1 Ingest] ------> raw.<table>            all TEXT columns, append-only, tagged with run_id
    |
    v
 [2 Contract engine] <--- contracts/<table>.yaml   (validated by pydantic first)
    |                 \
 passes all            fails an error-severity check
 error checks               |
    |                       v
    v                quarantine.rejected_rows   (row as JSON, failed check, column, reason, run_id)
 clean.<table>   (typed, primary key, upsert)
    |                       |
    +-----------+-----------+
                v
      ops.run_log, ops.check_results  --->  ops.v_* views  --->  Power BI data-health report

 Pull request:  ruff -> pytest -> validate-contracts -> contract diff vs main
                -> load sample data into CI Postgres -> comment report on PR (fail if breaking)
```

## 2. Components
| Component | Responsibility | Module |
|---|---|---|
| CLI | Parse commands, set exit codes, print summaries | `cli.py` |
| Config | Read environment (DB settings, quarantine threshold) | `config.py` |
| Contract models | Pydantic models for contract, column, freshness; semver parsing | `contracts/models.py` |
| Contract loader | Read YAML, validate, return models; reject invalid identifiers | `contracts/loader.py` |
| Contract diff | Compare two contract versions, classify changes, check version bump | `contracts/diff.py` |
| CSV source | Read CSV as strings, compute sha256, count rows | `ingest/csv_source.py` |
| Checks | One pure function per check type | `engine/checks.py` |
| Runner | Orchestrate row-level and table-level checks, build results | `engine/runner.py` |
| Results | Dataclasses: `RowFailure`, `CheckResult`, `RunSummary` | `engine/results.py` |
| Repository | All SQL: raw insert, clean upsert, quarantine insert, run_log, views | `db/repo.py`, `db/schema.sql` |
| Report | Markdown formatting for PR comment and CLI report | `report/markdown.py` |
| Data generator | Seeded synthetic data with injected defects | `datagen/` |

## 3. Data architecture
| Schema | Purpose | Written by | Mutable? |
|---|---|---|---|
| `raw` | Data exactly as received (all TEXT) plus `run_id`, `row_number`, `loaded_at` | Ingest | Append-only |
| `clean` | Typed, validated, primary-keyed trusted data (`last_run_id` column) | Engine (upsert) | Upserted |
| `quarantine` | `rejected_rows`: one record per failed check per row, row stored as JSONB | Engine | Append-only |
| `ops` | `run_log`, `check_results`, and views for BI | Engine | Append-only |

Layers map to the medallion pattern: raw = bronze, clean = silver, ops views = gold/serving.

## 4. Execution flow of `contractgate load`
1. Load and validate the contract. Invalid -> exit 3.
2. Compute file sha256. If an earlier run with the same hash, table and contract version ended SUCCESS or SUCCESS_WITH_WARNINGS and `--force` is absent -> record SKIPPED, exit 0.
3. Open one database transaction; create `run_id` (uuid).
4. Insert all rows into `raw.<table>`.
5. Run row-level checks (null, type, range, allowed, regex, length, not_in_future), then file-wide checks (unique, min_rows, freshness).
6. Split rows into passing and failing (error severity). Write failures to quarantine. Write warnings to `check_results`.
7. Upsert passing rows into `clean.<table>` on the primary key.
8. Compute quarantine percentage. If above threshold -> roll back the clean upsert (keep raw, quarantine, run_log) and set FAILED_THRESHOLD.
9. Write `check_results` and final `run_log`. Commit. Print summary. Exit code per status.

Note on step 8: implement with a SAVEPOINT around the clean upsert so raw, quarantine and run_log survive the rollback.

## 5. Contract diff flow (`contractgate diff`)
```
for each contracts/*.yaml in PR:
    base = git show <base-ref>:<path>   (missing => new table => non-breaking)
    head = file in working tree
    changes = compare(base, head)       # list of (kind, column, classification)
    required_bump = max(change.bump for change in changes)   # none < patch < minor < major
    actual_bump   = compare_semver(base.version, head.version)
    status = FAIL if actual_bump < required_bump or (changes and actual_bump == none) else PASS
render Markdown table -> stdout / file; exit 1 if any FAIL
```

## 6. CI architecture (GitHub Actions)
Single job `check` on `ubuntu-latest` with a `postgres:16` service container:
checkout (full history) -> setup Python 3.11 -> install -> ruff -> pytest -> validate-contracts -> diff vs `origin/main`
-> load dirty sample into the CI database -> post `diff_report.md` as a PR comment (runs even on failure).
Branch protection on `main` requires this job to pass.

## 7. Deployment and environments
| Environment | How |
|---|---|
| Local | `docker compose up -d` starts Postgres 16; `make` targets run schema, datagen, load, tests |
| CI | GitHub-hosted runner with Postgres service container |
| BI | Power BI Desktop (Windows) connected to local Postgres views |

Environment variables: `POSTGRES_*`, `CG_MAX_QUARANTINE_PCT` (default 5.0). Secrets never in git; `.env.example` documents all variables.

## 8. Security and safety
- Table and column names from contracts must match `^[a-z_][a-z0-9_]*$` and are inserted using `psycopg.sql.Identifier`.
- All values are passed as parameters, never concatenated into SQL.
- Database password is local-only for development; CI uses a throwaway password.
- Raw data is stored as received, so treat it as potentially sensitive; no real personal data in the sample dataset.

## 9. Error handling principles
- Expected data problems (bad rows) are results, not exceptions: they are recorded and the run continues.
- Unexpected failures (database down, unreadable file) raise, roll back the transaction, and exit non-zero.
- Never catch a bare `Exception` to continue silently.

## 10. Extension points
New check type = add a function in `checks.py` and a field in the contract model. New source type = new class beside
`csv_source.py`. New sink (Slack alert) = hook after run_log write. Keep the engine independent of the CLI.
