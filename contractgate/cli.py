import csv
import json
from datetime import UTC, datetime
from pathlib import Path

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
    paths = sorted(Path("contracts").glob("*.yaml"))
    if not paths:
        raise typer.Exit(3)
    for path in paths:
        c = read(path)
        if c.table != path.stem:
            raise typer.Exit(3)
        typer.echo(f"{c.table} {c.version} OK")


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


if __name__ == "__main__":
    app()
