# ContractGate - Phases

Total effort: about 3 days with an AI coding agent plus your manual work. Build one phase at a time; do not start a
phase until the previous phase's "Done when" list is fully ticked.

| Phase | Name | Who | Time |
|---|---|---|---|
| 0 | Setup | You | 30 min |
| 1 | Foundations | Agent + review | about 4 h |
| 2 | Engine | Agent + review | about 4 h |
| 3 | The gate (diff + CI) | Agent + review | about 3 h |
| 4 | Polish and BI | You (agent helps) | about 4 h |

## Phase 0 - Setup (you)
- [ ] Create GitHub repo `data-platform` (public or private) and clone it.
- [ ] Add `docs/SPEC.md` (the PDF spec or its markdown copy) and these files under `docs/contractgate/`.
- [ ] Install Docker, Python 3.11, Git. Confirm `docker compose version` works.
- [ ] Open the agent in the repo and paste the master prompt from the spec.

## Phase 1 - Foundations
**Deliverables**
- [ ] Repo layout from `architecture.md`, `pyproject.toml`, ruff config, `Makefile`, `.env.example`, `.gitignore`.
- [ ] `docker-compose.yml` with Postgres 16.
- [ ] `datagen/` producing `orders_clean.csv`, `orders_dirty.csv`, `orders_schema_break.csv`, plus plants and production (seeded).
- [ ] Contract pydantic models and loader, including identifier validation.
- [ ] Check functions with unit tests.
- [ ] `db/schema.sql` creating schemas, tables, and view placeholders.

**Done when**
- [ ] `ruff check`, `ruff format --check` pass.
- [ ] `pytest` unit tests pass.
- [ ] `make datagen` is deterministic: same seed -> identical files.
- [ ] Invalid contract (bad type, min > max, bad identifier) gives a readable error.

**Prompt**
```
Phase 1 of ContractGate. Follow docs/SPEC.md and docs/contractgate/*.md. Create the repo layout, docker-compose
with Postgres 16, the datagen package with seeded defect injection (orders, plants, production; clean, dirty and
schema-break CSVs), the pydantic contract models and loader, the check functions, and db/schema.sql.
Write unit tests first. Stop after Phase 1 and report what is done and what I must do manually.
```

## Phase 2 - Engine
**Deliverables**
- [ ] CSV source (strings only, sha256, row count).
- [ ] Runner implementing the flow in `architecture.md` section 4.
- [ ] Repository functions (raw insert, quarantine insert, clean upsert, run_log, check_results) using `sql.Identifier`.
- [ ] CLI `load` with exit codes from `rules.md`.
- [ ] Integration tests against compose Postgres.

**Done when**
- [ ] Clean file: 0 quarantined, all rows in `clean`.
- [ ] Dirty file: quarantined count equals the injected defect count exactly.
- [ ] Threshold breach: status FAILED_THRESHOLD, exit 2, `clean` unchanged, quarantine and run_log present.
- [ ] Double load: second run SKIPPED, no duplicates; `--force` reloads without duplicates.
- [ ] Changed file: existing keys updated, not duplicated.
- [ ] Warn-only rows are loaded and recorded.
- [ ] Rules R1 to R9 each have a passing test.

**Prompt**
```
Phase 2 of ContractGate. Implement the load flow and rules R1 to R9 from docs/contractgate/rules.md. Build ingest,
runner, repository (psycopg 3, sql.Identifier, one transaction per run with a savepoint for the clean upsert),
quarantine writing, upsert, run_log and check_results, and the typer command 'load' with the exit codes. Add
integration tests for clean load, dirty load (exact counts), threshold rollback, idempotent double load, upsert
of changed rows and warn-only rows. Show real pytest output.
```

## Phase 3 - The gate
**Deliverables**
- [ ] `contracts/diff.py` implementing the table in `rules.md` section 4, one unit test per row.
- [ ] CLI `diff` and `validate-contracts`.
- [ ] Views for Power BI: `ops.v_run_summary`, `v_quarantine_by_reason`, `v_check_pass_rate`, `v_freshness`.
- [ ] `.github/workflows/contractgate-ci.yml` with PR comment step.
- [ ] Two example contract changes in `docs/demo/` (one breaking, one non-breaking) for the demo PRs.

**Done when**
- [ ] Diff tests all pass; exit code 1 on violations.
- [ ] Workflow runs green on a clean branch.
- [ ] Demo PR renaming a column is red with a readable comment; demo PR adding a nullable column plus minor bump is green.

**Manual**
- [ ] Add branch protection on `main` requiring the check.

**Prompt**
```
Phase 3 of ContractGate. Implement the contract diff exactly as the table in docs/contractgate/rules.md section 4
(one unit test per row), the validate-contracts command, the Power BI views, and the GitHub Actions workflow
with a PR comment step. Provide two example contract change files for demo PRs (one breaking, one non-breaking).
```

## Phase 4 - Polish and BI (mostly you)
- [ ] Build the Power BI report (3 pages: Overview, Quarantine analysis, Freshness and contracts) using the views and DAX in `design.md`.
- [ ] Take screenshots; save to `docs/screenshots/`.
- [ ] README: problem, architecture diagram, quick start, demo script, results, limitations.
- [ ] Review `docs/DECISIONS.md`; read every module; rewrite the diff logic yourself or explain it line by line.
- [ ] Remove anything on the resume that is not built.

**Done when**: the acceptance list in `prd.md` section 9 is fully ticked and a fresh clone runs from the README alone.

## Review checkpoint after every phase (10 minutes)
1. Run the tests yourself.
2. Break one rule on purpose; confirm a test fails; revert.
3. Read the diff; look for swallowed exceptions, hard-coded values, tests without assertions.
4. Commit and update `memory.md`.

## Demo script (2 minutes)
1. Show contract YAML. 2. Load the clean file. 3. Load the dirty file; show quarantine by reason. 4. Load again; show SKIPPED.
5. Open the PR that renames a column; show the red check and comment. 6. Show the Power BI report.

## If you are short of time
Cut in this order: JSON output, `report` command, Power BI page 3. Never cut: quarantine, idempotency, diff, CI.
