import csv
import re
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path

from .contracts.models import Column, Contract, parse


def instant(v: date) -> datetime:
    return v if isinstance(v, datetime) else datetime.combine(v, time.min, UTC)


def check(c: Column, s: str, now: datetime) -> list[str]:
    if not s.strip():
        return [] if c.nullable else ["nullable"]
    try:
        v = parse(c.type, s)
    except ValueError:
        return ["type"]
    errors = []
    if c.min is not None and v < c.min:
        errors.append("min")
    if c.max is not None and v > c.max:
        errors.append("max")
    if c.allowed is not None and (s if isinstance(v, date) else v) not in c.allowed:
        errors.append("allowed")
    if c.regex is not None and not re.fullmatch(c.regex, s):
        errors.append("regex")
    if c.max_length is not None and len(s) > c.max_length:
        errors.append("max_length")
    if c.not_in_future and instant(v) > now:
        errors.append("not_in_future")
    return errors


def inspect_file(c: Contract, path: Path, now: datetime) -> list[dict]:
    issues = []

    def add(row: int, col: str, rule: str, severity: str = "error") -> None:
        issues.append({"row": row, "column": col, "rule": rule, "severity": severity})

    seen = set()
    newest = None
    f = c.freshness
    count = 0
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream, strict=True)
        header = next(reader, [])
        if sorted(header) != sorted(c.columns):
            add(0, "*", "header")
            return issues
        for count, values in enumerate(reader, 1):
            if len(values) != len(header):
                add(count, "*", "width")
                continue
            row = dict(zip(header, values))
            key = []
            for name, col in c.columns.items():
                s = row[name]
                errors = check(col, s, now)
                for rule in errors:
                    add(count, name, rule, col.severity)
                if not s.strip() or "type" in errors:
                    continue
                v = parse(col.type, s)
                if name in c.primary_key:
                    key.append(v)
                if col.unique:
                    if (name, v) in seen:
                        add(count, name, "unique", col.severity)
                    seen.add((name, v))
                if f and name == f.column and instant(v) <= now:
                    newest = max(newest or instant(v), instant(v))
            if len(key) == len(c.primary_key) and (
                len(key) > 1 or not c.columns[c.primary_key[0]].unique
            ):
                token = (None, tuple(key))
                if token in seen:
                    add(count, ",".join(c.primary_key), "unique")
                seen.add(token)
    if count < c.min_rows:
        add(0, "*", "min_rows")
    if f and (not newest or now - newest > timedelta(hours=f.max_age_hours)):
        add(0, f.column, "freshness", f.severity)
    return issues
