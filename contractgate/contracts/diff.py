"""Compare parsed contracts against the exact PR base, ignoring YAML formatting."""

import re
import subprocess
from pathlib import Path

from .models import Contract, loads

LEVELS = ("none", "patch", "minor", "major")


def classify(old: Contract, new: Contract) -> tuple[int, list[str]]:
    changes = []

    def note(level: int, text: str) -> None:
        changes.append((level, text))

    for key in ("owner", "description", "primary_key", "min_rows"):
        if getattr(old, key) != getattr(new, key):
            note(
                1
                if key in ("owner", "description")
                else 2
                if key == "min_rows" and new.min_rows < old.min_rows
                else 3,
                key + " changed",
            )
    a, b = old.freshness, new.freshness
    if a != b:
        breaking = b and (
            not a
            or a.column != b.column
            or b.max_age_hours < a.max_age_hours
            or (a.severity == "warn" and b.severity == "error")
        )
        note(3 if breaking else 2, "freshness changed")
    for name in sorted(old.columns.keys() | new.columns.keys()):
        x, y = old.columns.get(name), new.columns.get(name)
        if y is None:
            note(3, name + " removed")
            continue
        if x is None:
            note(2 if y.nullable else 3, name + " added")
            continue
        for key, val in y.model_dump().items():
            prior = getattr(x, key)
            if prior == val:
                continue
            if key == "allowed":
                breaking = val is not None and (
                    prior is None or not set(prior) <= set(val)
                )
            elif key in ("min", "max", "max_length"):
                breaking = val is not None and (
                    prior is None or (val > prior if key == "min" else val < prior)
                )
            elif key == "regex":
                breaking = val is not None
            elif key == "nullable":
                breaking = not val
            elif key == "severity":
                breaking = val == "error"
            elif key in ("unique", "not_in_future"):
                breaking = val
            else:
                breaking = True
            note(3 if breaking else 2, f"{name}.{key} changed")
    return max((level for level, _ in changes), default=0), [
        text for _, text in changes
    ]


def evaluate(old: Contract, new: Contract) -> tuple[bool, str]:
    required, reasons = classify(old, new)
    before, after = [tuple(map(int, c.version.split("."))) for c in (old, new)]
    actual = next((3 - i for i in range(3) if before[i] != after[i]), 0)
    ok = after >= before and actual >= required
    if after < before:
        reasons.append("version decreased")
    return ok, f"{old.version} to {new.version} | {LEVELS[required]} | " + (
        "; ".join(reasons) or "no rule changes"
    )


def git(*args: str) -> str:
    return subprocess.run(
        ["git", *args], check=True, capture_output=True, encoding="utf8"
    ).stdout


def collect(files: dict[str, str]) -> dict[str, Contract]:
    result = {}
    for path, content in files.items():
        if not re.fullmatch("contracts/[a-z_][a-z0-9_]*[.]ya?ml", path):
            raise ValueError("invalid contract path")
        c = loads(content)
        if c.table != Path(path).stem or c.table in result:
            raise ValueError("table name mismatch or duplicate")
        result[c.table] = c
    return result


def current() -> dict[str, Contract]:
    files = {
        p.as_posix(): p.read_text(encoding="utf8")
        for p in Path("contracts").rglob("*")
        if p.is_file() and p.suffix.lower() in (".yaml", ".yml")
    }
    return collect(files)


def report(ref: str) -> tuple[bool, str]:
    try:
        base = git(
            "rev-parse", "--verify", "--end-of-options", ref + "^{commit}"
        ).strip()
        paths = git(
            "ls-tree", "-r", "--name-only", base, "--", "contracts/"
        ).splitlines()
        old = collect(
            {
                p: git("show", base + ":" + p)
                for p in paths
                if p.lower().endswith((".yaml", ".yml"))
            }
        )
        new = current()
    except (ValueError, OSError, subprocess.CalledProcessError):
        return (
            False,
            "## FAIL - Cannot read base or validate contracts. Check the Git reference and run contractgate validate-contracts.",
        )
    if not old and not new:
        return False, "## FAIL - No contracts found."
    lines = [
        "| Table | Result | Versions | Minimum bump | Changes |",
        "|---|---|---|---|---|",
    ]
    passed = True
    for name in sorted(old.keys() | new.keys()):
        if name not in new:
            ok, description = False, "- | blocked | table removed"
        elif name not in old:
            ok, description = True, f"{new[name].version} | none | new table"
        else:
            ok, description = evaluate(old[name], new[name])
        passed &= ok
        lines.append(f"| {name} | {'PASS' if ok else 'FAIL'} | {description} |")
    return passed, "## ContractGate " + (
        "PASS" if passed else "FAIL"
    ) + "\n\n" + "\n".join(lines)
