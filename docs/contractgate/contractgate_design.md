# ContractGate - Design

Detailed design and the reasons behind it. You should be able to explain every decision here in an interview.

## 1. Key design decisions
| Decision | Choice | Why | Trade-off |
|---|---|---|---|
| Contract format | YAML files in git | Human-readable, reviewable in PRs, diffable | Needs a schema (pydantic) to avoid typos |
| Validation timing | At load time and in CI | Catch bad data and bad changes early | Slightly slower loads |
| Bad rows | Quarantine, not drop, not fail | Visibility without blocking good data | Extra table to manage |
| Quarantine storage | One generic table with row as JSONB | Single place to chart and query | Cannot use typed SQL on rejected values |
| Raw layer | All TEXT | Bad values can be stored as received | Needs casting when loading clean |
| Clean writes | Upsert on primary key | Idempotent, handles corrections | Needs a declared primary key |
| Idempotency | File sha256 + contract version in run_log | Simple, explainable, avoids double processing | Same content in a different file name is also skipped (intended) |
| Threshold | Fail run if quarantine percentage too high | A broken source should not partially load | Threshold needs tuning |
| Database | PostgreSQL | Real schemas, roles, constraints; Power BI connects easily | Heavier than SQLite or DuckDB |
| Diff base | `git show origin/main:path` | No extra service; works in CI | Needs full git history in CI |

## 2. Contract specification
```yaml
table: orders
version: 1.0.0                 # semver
owner: supply-chain-team
description: Customer orders received per plant
primary_key: [order_id]
freshness: {column: order_date, max_age_hours: 48, severity: warn}
min_rows: 1
columns:
  order_id:     {type: string, nullable: false, unique: true, max_length: 20}
  plant_id:     {type: int,    nullable: false}
  customer:     {type: string, nullable: false}
  product_code: {type: string, nullable: false, regex: "^[A-Z]{2}-[0-9]{4}$"}
  quantity:     {type: int,    nullable: false, min: 1, max: 100000}
  unit_price:   {type: float,  nullable: false, min: 0}
  status:       {type: string, nullable: false, allowed: [open, shipped, cancelled]}
  order_date:   {type: date,   nullable: false, not_in_future: true}
  discount:     {type: float,  nullable: true,  min: 0, max: 1, severity: warn}
```
Pydantic model rules: unknown fields are errors; `min` must be less than or equal to `max`; `allowed` values must match
the declared type; `primary_key` columns must exist and be non-nullable; names match `^[a-z_][a-z0-9_]*$`.

## 3. Database design (DDL sketch)
```sql
CREATE SCHEMA IF NOT EXISTS raw;  CREATE SCHEMA IF NOT EXISTS clean;
CREATE SCHEMA IF NOT EXISTS quarantine;  CREATE SCHEMA IF NOT EXISTS ops;

CREATE TABLE ops.run_log (
  run_id uuid PRIMARY KEY, table_name text NOT NULL, source_file text, source_sha256 text,
  contract_version text, git_sha text, started_at timestamptz NOT NULL, finished_at timestamptz,
  status text NOT NULL,
  rows_read int, rows_clean int, rows_quarantined int, rows_warned int, quarantine_pct numeric(6,2));

CREATE TABLE ops.check_results (
  id bigserial PRIMARY KEY, run_id uuid REFERENCES ops.run_log, table_name text, check_name text,
  column_name text, severity text, rows_checked int, rows_failed int, passed boolean);

CREATE TABLE quarantine.rejected_rows (
  id bigserial PRIMARY KEY, run_id uuid REFERENCES ops.run_log, table_name text, row_number int,
  row_data jsonb NOT NULL, failed_check text NOT NULL, column_name text, reason text NOT NULL,
  severity text NOT NULL, created_at timestamptz DEFAULT now());

-- Generated per table from the contract:
-- raw.orders   (run_id uuid, row_number int, loaded_at timestamptz DEFAULT now(), <each column> text)
-- clean.orders (<typed columns>, PRIMARY KEY (order_id), last_run_id uuid)
```
Because `run_log` is referenced by foreign keys, insert the `run_log` row first with a provisional status and update it
at the end within the same transaction.

## 4. Check engine design
- `checks.py` exposes pure functions with signature `(value: str | None, spec: ColumnSpec) -> Failure | None`.
- A registry maps check names to functions so the runner loops over the checks declared for a column.
- Table-level functions receive the whole dataset: `check_unique`, `check_min_rows`, `check_freshness`.
- Results are plain dataclasses; the runner never touches the database; the repository persists results.

```python
@dataclass(frozen=True)
class RowFailure:
    row_number: int
    column: str | None
    check: str  # e.g. "min", "allowed", "type"
    severity: str  # "error" | "warn"
    reason: str  # human readable, includes the offending value (truncated)
```

## 5. Idempotency and transaction design
```
BEGIN
  insert run_log (RUNNING)
  insert raw rows
  compute failures
  insert quarantine rows
  SAVEPOINT before_clean
    upsert clean rows
    if quarantine_pct > threshold:  ROLLBACK TO SAVEPOINT before_clean; status = FAILED_THRESHOLD
  insert check_results
  update run_log (final status, counts, finished_at)
COMMIT
```
A crash anywhere before COMMIT leaves no partial data. Re-running after a crash is safe because the run was never recorded as SUCCESS.

## 6. Contract diff design
- Compare per table: columns added, removed, type changed, nullable changed, min/max changed, allowed set changed, regex or
  max_length added or changed, primary key changed, severity changed.
- Rename detection is not attempted: a rename shows as remove + add, which is correctly classified as breaking.
- Each change has a `bump` (none, patch, minor, major). Required bump is the maximum; compare with the version delta.
- Report format:
```
| Table | Change | Class | Required bump |
|---|---|---|---|
| orders | column `unit_price` removed | Breaking | major |
Version: 1.0.0 -> 1.1.0   Result: FAIL (breaking change needs a major bump)
```

## 7. CLI design
```
contractgate validate-contracts [--dir contracts]
contractgate load --table orders --file data/orders_dirty.csv [--force]
contractgate diff --base-ref origin/main [--dir contracts] [--output report.md]
contractgate report --last 10
```
Output principles: one summary block per run (rows read, clean, quarantined by reason, warnings, status, run_id);
errors are readable sentences, not stack traces (use `--debug` for traces).

## 8. Power BI design
Source: PostgreSQL views `ops.v_run_summary`, `ops.v_quarantine_by_reason`, `ops.v_check_pass_rate`, `ops.v_freshness`.
| Page | Visuals |
|---|---|
| Overview | KPI cards (runs, rows read, pass rate, quarantine rate), line chart pass rate by run date, table of last 10 runs with status colour |
| Quarantine analysis | Bar charts by failed_check, column, table; matrix check x table; drill-through table with `row_data` |
| Freshness and contracts | Card per table: hours since newest vs limit; table of contract versions and owners |

```
Pass Rate = DIVIDE(SUM(v_run_summary[rows_clean]), SUM(v_run_summary[rows_read]))
Quarantine Rate = DIVIDE(SUM(v_run_summary[rows_quarantined]), SUM(v_run_summary[rows_read]))
Failed Runs = CALCULATE(COUNTROWS(v_run_summary), v_run_summary[status] IN {"FAILED_THRESHOLD","FAILED_CONTRACT"})
Hours Since Newest = DATEDIFF(MAX(v_freshness[newest_value]), NOW(), HOUR)
```
Colour rule: green = SUCCESS, amber = SUCCESS_WITH_WARNINGS, red = FAILED_*, grey = SKIPPED. Use colour plus text labels.

## 9. Synthetic data design
Fictional electronic-connector manufacturer. Tables: `plants` (5-8 rows), `orders` (5,000 clean rows),
`production` (one row per plant per day for about 180 days). Seeded random generator; defect injection percentage
configurable (default 3 percent). Defect types: zero or negative quantity, quantity above max, duplicate order_id,
unknown status, missing unit_price, text in unit_price, future order_date, unknown plant_id. The generator also writes a
`manifest.json` with the exact injected counts per defect type, used by tests as the expected result.

## 10. Naming conventions
Tables and columns `snake_case`; schemas lower case; contract files `contracts/<table>.yaml`; Python modules
`snake_case`; CLI commands kebab-case; run statuses UPPER_SNAKE_CASE.

## 11. Known limitations (state them honestly in the README)
- CSV only; single machine; no streaming.
- Uniqueness is checked within the file, not against existing clean rows (upsert handles existing keys).
- No rename detection in the diff.
- Power BI report is manual and not version-controlled beyond screenshots and the `.pbix` file.
