import csv
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated

import typer

from .checks import inspect_file
from .contracts.models import load

app = typer.Typer(pretty_exceptions_enable=False)


def read(path: Path):
    try:
        return load(path)
    except ValueError as e:
        typer.echo(f"{path}: {e}", err=True)
        raise typer.Exit(3)


@app.command()
def validate_contracts() -> None:
    from .contracts.diff import current

    try:
        tables = current()
        if not tables:
            raise ValueError("No contracts found")
    except (ValueError, OSError) as e:
        typer.echo(str(e), err=True)
        raise typer.Exit(3)
    for name, c in sorted(tables.items()):
        typer.echo(f"{name} {c.version} OK")


@app.command("diff")
def diff_command(base_ref: str = "origin/main", output: Path | None = None) -> None:
    from .contracts.diff import report

    passed, body = report(base_ref)
    typer.echo(body)
    if output:
        output.write_text(body + "\n", encoding="utf8")
    if not passed:
        raise typer.Exit(1)


@app.command()
def preview(contract: Path, file: Path) -> None:
    try:
        issues = inspect_file(read(contract), file, datetime.now(UTC))
    except (csv.Error, UnicodeError, OSError) as e:
        typer.echo(str(e), err=True)
        raise typer.Exit(1)
    rejected = {i["row"] for i in issues if i["row"] and i["severity"] == "error"}
    typer.echo(json.dumps({"rejected_rows": len(rejected), "issues": issues}, indent=2))
    if any(not i["row"] and i["severity"] == "error" for i in issues):
        raise typer.Exit(3)
    if rejected:
        raise typer.Exit(2)


@app.command("load")
def load_command(
    table: Annotated[str, typer.Option()],
    file: Annotated[Path, typer.Option()],
    force: bool = False,
    max_quarantine_pct: float | None = None,
) -> None:
    from decimal import InvalidOperation

    import psycopg

    from .runner import run

    try:
        summary = run(table, file, force, max_quarantine_pct)
    except (OSError, UnicodeError, csv.Error, psycopg.Error) as exc:
        typer.echo(
            f"Load failed: {type(exc).__name__}. Check file, database and schema.",
            err=True,
        )
        raise typer.Exit(1)
    except (ValueError, InvalidOperation) as exc:
        typer.echo(f"Contract or configuration error: {exc}", err=True)
        raise typer.Exit(3)
    typer.echo(json.dumps(summary, indent=2))
    raise typer.Exit(
        {"FAILED_THRESHOLD": 2, "FAILED_CONTRACT": 3}.get(summary["status"], 0)
    )


if __name__ == "__main__":
    app()
