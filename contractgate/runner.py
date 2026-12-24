import re
import subprocess
from collections import Counter
from datetime import UTC, datetime
from decimal import Decimal
from hashlib import sha256
from pathlib import Path

from .checks import inspect_source, instant
from .contracts.models import Contract, load, parse
from .db import repo
from .ingest.csv_source import Source, snapshot


def git_revision() -> str | None:
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "HEAD"],
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=3,
        ).strip()
    except (OSError, subprocess.SubprocessError):
        return None


def measurements(c: Contract, src: Source, issues: list, now: datetime) -> tuple:
    failures = Counter((e["column"], e["rule"], e["severity"]) for e in issues)
    totals = Counter({("*", "header", "error"): 1})
    newest = None
    if ("*", "header", "error") not in failures:
        totals["*", "width", "error"] = len(src.rows)
        totals["*", "min_rows", "error"] = 1
        if c.freshness:
            totals[c.freshness.column, "freshness", c.freshness.severity] = 1
        for row in src.rows:
            if len(row) != len(src.header):
                continue
            for name, s in zip(src.header, row):
                col = c.columns[name]
                if not col.nullable:
                    totals[name, "nullable", col.severity] += 1
                if not s.strip():
                    continue
                totals[name, "type", col.severity] += 1
                try:
                    v = parse(col.type, s)
                except ValueError:
                    continue
                for rule in ("min", "max", "regex", "allowed", "max_length"):
                    if getattr(col, rule) is not None:
                        totals[name, rule, col.severity] += 1
                if col.not_in_future:
                    totals[name, "not_in_future", col.severity] += 1
                if col.unique or c.primary_key == [name]:
                    totals[name, "unique", col.severity] += 1
                if c.freshness and name == c.freshness.column and instant(v) <= now:
                    newest = max(newest or instant(v), instant(v))
        if len(c.primary_key) > 1:
            totals[",".join(c.primary_key), "unique", "error"] = len(src.rows)
    return [(*k, n, failures[k]) for k, n in totals.items()], newest


def run(
    table: str, file: Path, force: bool = False, limit: float | None = None
) -> dict:
    if not re.fullmatch("[a-z_][a-z0-9_]{0,62}", table):
        raise ValueError("Invalid table identifier")
    path = Path("contracts") / (table + ".yaml")
    if not path.exists():
        path = path.with_suffix(".yml")
    if not path.is_file():
        raise ValueError("Unknown contract")
    c = load(path)
    if table != c.table or {"run_id", "row_num"}.intersection(c.columns):
        raise ValueError("Incompatible contract identifiers")
    threshold = Decimal(
        str(
            limit
            if limit is not None
            else repo.settings().get("CG_MAX_QUARANTINE_PCT", "5")
        )
    )
    if not threshold.is_finite() or not 0 <= threshold <= 100:
        raise ValueError("Threshold must be 0 to 100")
    src = snapshot(file)
    fingerprint = sha256(c.model_dump_json().encode()).hexdigest()
    revision = git_revision()
    summary = {
        "status": "SKIPPED",
        "rows_read": 0,
        "rows_clean": 0,
        "rows_quarantined": 0,
        "rows_warned": 0,
        "quarantine_pct": 0,
    }
    with repo.connect() as conn, conn.cursor() as cur:
        rid, skip = repo.begin(cur, c, src, fingerprint, force, revision)
        if skip:
            return repo.finish(cur, c, rid, summary, [], None)
        if sorted(src.header) == sorted(c.columns):
            repo.raw(cur, c, src, rid)
        now = datetime.now(UTC)
        issues = inspect_source(c, src, now)
        metrics, newest = measurements(c, src, issues, now)
        bad = {e["row"] for e in issues if e["row"] and e["severity"] == "error"}
        warned = {e["row"] for e in issues if e["row"] and e["severity"] == "warn"}
        repo.quarantine(cur, c, src, rid, issues)
        n = len(src.rows)
        pct = Decimal(100 * len(bad)) / (n or 1)
        summary.update(
            rows_read=n,
            rows_quarantined=len(bad),
            rows_warned=len(warned),
            quarantine_pct=float(round(pct, 2)),
        )
        if any(e["severity"] == "error" and not e["row"] for e in issues):
            summary["status"] = "FAILED_CONTRACT"
        else:
            repo.upsert(cur, c, src, rid, bad, pct > threshold)
            if pct > threshold:
                summary["status"] = "FAILED_THRESHOLD"
            else:
                summary["status"] = (
                    "SUCCESS_WITH_WARNINGS" if issues and not bad else "SUCCESS"
                )
                summary["rows_clean"] = n - len(bad)
        return repo.finish(cur, c, rid, summary, metrics, newest)
