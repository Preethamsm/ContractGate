# ContractGate - Rules

These rules are binding. Every rule marked with an ID must have at least one automated test. When the code and a
rule disagree, the rule wins; ask before changing a rule.

## 1. Data handling rules
| ID | Rule |
|---|---|
| R1 | Never drop data silently: every rejected row appears in `quarantine.rejected_rows` with a reason. |
| R2 | `raw` is append-only and stores values exactly as received (all TEXT). |
| R3 | Severity `error` rejects the row; severity `warn` loads the row and records the problem in `ops.check_results`. |
| R4 | If quarantine percentage is above `CG_MAX_QUARANTINE_PCT`, the run fails (FAILED_THRESHOLD) and `clean` is unchanged. |
| R5 | Loading the same file twice with the same contract version does not change `clean` and creates no duplicates (run is SKIPPED unless `--force`). |
| R6 | Loading a changed file with existing primary keys updates those `clean` rows (upsert), never duplicates them. |
| R7 | All identifiers from contracts match `^[a-z_][a-z0-9_]*$` and are used via `psycopg.sql.Identifier`. No string-formatted SQL with values. |
| R8 | Writes to `clean`, `quarantine`, `raw` and `ops.run_log` for one run happen in one transaction (the threshold rollback uses a savepoint for `clean` only). |
| R9 | Dates, freshness and `not_in_future` use UTC. |
| R10 | A breaking contract change without a major version bump fails `contractgate diff`. |

## 2. Check semantics
| Check | Behaviour |
|---|---|
| `nullable: false` | Empty string or missing value fails. Whitespace-only counts as empty. |
| `type` | Value must parse. `int`: digits with optional sign, no decimals. `float`: finite number. `date`: ISO `YYYY-MM-DD`. `timestamp`: ISO 8601. `bool`: true/false/1/0. |
| `min`, `max` | Inclusive. Skipped for a column whose type check failed. |
| `allowed` | Exact, case-sensitive match. |
| `regex` | Full match on the string value. |
| `max_length` | Length of string value must be less than or equal to limit. |
| `unique` | File-wide. First occurrence passes; each later duplicate fails with check name `unique`. |
| `not_in_future` | Date or timestamp must not be later than current UTC time. |
| `freshness` | Newest value of the named column must be within `max_age_hours`. Severity from contract (default error for table-level). |
| `min_rows` | File must have at least this many data rows. |

Order per row: nullability -> type -> (range, allowed, regex, length, not_in_future). A row with several failures
creates one quarantine record per failure.

## 3. Run status and exit codes
| Status | When | Exit code |
|---|---|---|
| SUCCESS | No failures | 0 |
| SUCCESS_WITH_WARNINGS | Only warn-level failures | 0 |
| SUCCESS (some quarantined, under threshold) | Rows quarantined below threshold | 0 (clearly printed) |
| FAILED_THRESHOLD | Quarantine percentage above limit | 2 |
| FAILED_CONTRACT | Contract invalid or table-level error check failed | 3 |
| SKIPPED | Same file hash and contract version already loaded | 0 |
| Unexpected error | Database or I/O failure | 1 |

## 4. Contract versioning and diff rules
Contracts use semantic versioning (`MAJOR.MINOR.PATCH`). New tables are non-breaking.

| Change | Class | Minimum bump |
|---|---|---|
| Remove or rename a column | Breaking | Major |
| Change a column type | Breaking | Major |
| nullable true -> false | Breaking | Major |
| Tighten range (raise min, lower max) | Breaking | Major |
| Remove an allowed value | Breaking | Major |
| Add regex or max_length to existing column | Breaking | Major |
| Change primary_key | Breaking | Major |
| Add a new non-nullable column | Breaking | Major |
| severity warn -> error | Breaking | Major |
| Add a new nullable column | Non-breaking | Minor |
| Loosen range, add allowed value, nullable false -> true | Non-breaking | Minor |
| severity error -> warn | Non-breaking | Minor |
| Description or owner change only | Non-breaking | Patch |

Rules: the actual bump must be at least the required bump; any contract content change with no version change fails;
a decreased version fails. Output is Markdown and exit code 1 on failure.

## 5. Coding rules (for the AI agent and for you)
1. Python 3.11, type hints everywhere, `ruff check` and `ruff format --check` clean.
2. Pure functions for checks (no database access inside `checks.py`).
3. Database access only in `db/repo.py`.
4. No bare `except Exception` that continues; handle specific exceptions and record or re-raise.
5. Do not use pandas type inference; read all CSV values as strings.
6. Use `Decimal` or tolerance when comparing numbers; never compare floats with `==`.
7. No hard-coded credentials, paths or table names outside configuration and contracts.
8. Small, single-purpose functions; modules as listed in `architecture.md`.
9. Do not add features outside `prd.md`.

## 6. Testing rules
- Tests first for each rule (red -> green).
- Unit tests for every check function: pass, fail, edge cases (empty, whitespace, `1e3`, `2024-13-01`, `-0`).
- One diff test per row of the table in section 4.
- Integration tests run against real Postgres: clean load, dirty load (exact counts), threshold rollback, idempotent double load, upsert of changed rows, warn-only rows.
- CLI tests assert exit codes from section 3.
- A test must fail if the rule it protects is removed (check by temporarily breaking the code).

## 7. Git and CI rules
- Work on branches; merge via pull request; CI must be green.
- Conventional commit messages (`feat:`, `fix:`, `test:`, `docs:`, `ci:`).
- Branch protection on `main` requires the `contractgate-ci / check` job.
- Never commit `.env`, API keys, real data, `.venv`, or generated PDFs/binaries other than documented screenshots.

## 8. Security rules
- No secrets in code, logs, test fixtures or commit history.
- Do not echo full row contents to logs for failed rows at INFO level; the quarantine table is the record.
- Use throwaway local passwords only.

## 9. Documentation rules
- Every design decision goes in `docs/DECISIONS.md` (decision, alternatives, reason).
- README must include setup, architecture diagram, demo script and screenshots.
- Update `memory.md` at the end of each work session.
