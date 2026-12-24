# ContractGate - Product Requirements Document (PRD)

Version 1.0 | Status: Ready to build | Owner: project author

## 1. Summary
ContractGate is a Python data pipeline and GitHub Action that loads tabular data, checks it against versioned YAML
**data contracts**, sends good rows to a trusted `clean` layer, sends bad rows to a `quarantine` table with a reason,
records run metrics, and **fails pull requests** that make breaking contract changes. A Power BI report shows data health.

One-line pitch: *"A pipeline that protects data instead of just loading it - data treated like code, with tests and PR gates."*

## 2. Problem
- Data pipelines usually load whatever arrives. Bad rows (wrong types, duplicates, out-of-range values) silently corrupt dashboards and models.
- Changes to schemas (renaming or removing a column) break downstream consumers and are only noticed after the damage.
- Rejected data is often dropped, so nobody can see what was wrong or how often.

## 3. Goals
1. Every table has an explicit, versioned, machine-checkable contract.
2. Every load is validated; no row is dropped silently.
3. Bad data is isolated (quarantine) with a reason and can be analysed.
4. Breaking contract changes cannot be merged without a deliberate major version bump.
5. Data health (pass rate, freshness, quarantine by reason) is visible in a BI report.
6. The whole system runs locally with Docker Compose and in CI with no manual steps.

## 4. Non-goals (do not build)
- Streaming ingestion, Kafka, Spark, Airflow or other orchestrators.
- A web UI or authentication. The interface is a CLI plus GitHub Actions plus Power BI.
- Auto-fixing or auto-correcting bad data.
- Support for databases other than PostgreSQL.
- Multi-tenant or cloud deployment.

## 5. Users and personas
| Persona | Need |
|---|---|
| Data engineer (primary) | Load data safely, see why rows were rejected, change contracts without breaking consumers |
| Analyst / BI developer | Trust that `clean` tables are valid; see data health in a report |
| Reviewer (PR author or approver) | A clear pass/fail report on every pull request that touches pipelines or contracts |

## 6. User stories
- As a data engineer, I define a contract in YAML so that expectations are explicit and versioned.
- As a data engineer, I run `contractgate load` and see how many rows passed, were warned, or were quarantined.
- As a data engineer, I can query `quarantine.rejected_rows` to see exactly which rows failed which check and why.
- As a reviewer, I see a PR comment listing breaking and non-breaking contract changes and whether the version bump is correct.
- As an analyst, I open Power BI and see pass rate over time, rejected rows by reason, and freshness per table.
- As a data engineer, loading the same file twice does not create duplicates.

## 7. Functional requirements
| ID | Requirement | Priority |
|---|---|---|
| FR-1 | Parse and validate contract YAML files (pydantic); invalid contracts fail with a readable message | Must |
| FR-2 | Ingest CSV with all values as text into `raw.<table>` tagged with `run_id` and `row_number` | Must |
| FR-3 | Check types: string, int, float, bool, date, timestamp | Must |
| FR-4 | Check nullability, uniqueness (file-wide), min/max, allowed values, regex, max_length, not_in_future | Must |
| FR-5 | Support severity per check: `error` rejects the row; `warn` loads it and records it | Must |
| FR-6 | Table-level checks: freshness (UTC), min_rows | Must |
| FR-7 | Write rejected rows to `quarantine.rejected_rows` with failed check, column, reason, row JSON, run_id | Must |
| FR-8 | Upsert passing rows into `clean.<table>` by primary key | Must |
| FR-9 | Fail a run when quarantine percentage exceeds `CG_MAX_QUARANTINE_PCT`; clean must stay unchanged | Must |
| FR-10 | Idempotency: same file hash and contract version already loaded successfully -> SKIPPED unless `--force` | Must |
| FR-11 | Record `ops.run_log` and `ops.check_results` for every run | Must |
| FR-12 | `contractgate diff` compares contracts on base branch vs PR, classifies breaking vs non-breaking, enforces version bump, outputs Markdown, exit code 1 on violation | Must |
| FR-13 | `contractgate validate-contracts` checks all contract files | Must |
| FR-14 | GitHub Actions workflow: lint, tests, validate, diff, sample load, PR comment | Must |
| FR-15 | SQL views for Power BI: run summary, quarantine by reason, check pass rate, freshness | Must |
| FR-16 | Synthetic dataset generator with seeded defect injection and clean/dirty/schema-break files | Must |
| FR-17 | `contractgate report --last N` prints recent runs | Should |
| FR-18 | Optional regex and max_length checks on strings | Should |
| FR-19 | JSON output option for CLI summary | Could |

## 8. Non-functional requirements
- **Correctness:** every rule in `rules.md` has at least one automated test.
- **Reproducibility:** `docker compose up -d` plus documented `make` targets reproduce the demo from a fresh clone.
- **Safety:** SQL identifiers from contracts are validated and quoted; no string-formatted SQL.
- **Performance:** a 100,000-row file loads in under 60 seconds on a laptop (use COPY or batched inserts).
- **Observability:** every run prints a summary and writes to `ops.run_log`.
- **Maintainability:** typed Python, ruff-clean, functions small, modules as in `architecture.md`.

## 9. Success metrics (how you know it works)
- Dirty sample file: quarantined rows exactly equal the injected defects (deterministic via seed).
- Double load of the same file: `clean` row count unchanged; second run status `SKIPPED`.
- Demo PR that renames a column: CI red with a readable report. Demo PR that adds a nullable column with a minor bump: CI green.
- Power BI report shows 3 pages and refreshes from the views.

## 10. Scope: MVP vs stretch
**MVP:** everything marked Must. **Stretch:** JSON output, extra check types (cross-column rules), contract-to-DDL generation, Slack notification on failure.

## 11. Assumptions and constraints
- Python 3.11, PostgreSQL 16, Docker available locally. Power BI Desktop requires Windows.
- Dataset is synthetic (electronic connector manufacturer: `plants`, `orders`, `production`).
- Build time target: about 3 working days with an AI coding agent plus manual steps.

## 12. Risks
| Risk | Mitigation |
|---|---|
| Agent writes tests that assert nothing | After each phase, break a rule on purpose and confirm the test fails |
| CI cannot read base contract | `fetch-depth: 0` in checkout and use `git show origin/main:path` |
| Power BI cannot be automated | Prepare views and DAX; build the report manually |
| Overbuilding | Non-goals list above is binding |

## 13. Deliverables
Repository with code and tests, `docker-compose.yml`, `datagen/`, contracts, SQL schema and views, GitHub Actions workflow,
Power BI report (or screenshots), README with diagram and demo script, `docs/DECISIONS.md`.
