import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from contractgate.checks import check, inspect_file
from contractgate.contracts.models import Column, load
from datagen.generate import generate

now = datetime(2026, 1, 2, tzinfo=UTC)


@pytest.mark.parametrize(
    "kind,value,expected",
    [
        ("int", "-0", True),
        ("int", "1e3", False),
        ("float", "1e3", True),
        ("float", "NaN", False),
        ("date", "2024-13-01", False),
        ("date", "2024-02-29", True),
        ("timestamp", "2024-02-29T12:00:00Z", True),
        ("bool", "yes", False),
        ("bool", "0", True),
        ("string", " ", False),
        ("string", "", False),
    ],
)
def test_types(kind, value, expected):
    assert (not check(Column(type=kind), value, now)) is expected


@pytest.mark.parametrize(
    "name,value,rule",
    [
        ("quantity", "0", "min"),
        ("quantity", "100001", "max"),
        ("order_id", "x" * 21, "max_length"),
        ("product_code", "AB-1234x", "regex"),
        ("status", "OPEN", "allowed"),
        ("order_date", "2027-01-01", "not_in_future"),
        ("discount", "2", "max"),
    ],
)
def test_limits(name, value, rule):
    assert check(load(Path("contracts/orders.yaml")).columns[name], value, now) == [
        rule
    ]


@pytest.mark.parametrize(
    "change",
    ["type: typo", "min: 2, max: 1", "allowed: [abc]", "nullable: true", "typo: true"],
)
def test_invalid(tmp_path, change):
    p = tmp_path / "x.yaml"
    p.write_text(
        "table: x\nversion: 1.0.0\nowner: test\nprimary_key: [id]\ncolumns:\n  id: {type: int, "
        + change
        + "}"
    )
    with pytest.raises(ValueError):
        load(p)


def test_files(tmp_path):
    generate(tmp_path)
    original = {p.name: p.read_bytes() for p in tmp_path.iterdir()}
    generate(tmp_path)
    assert original == {p.name: p.read_bytes() for p in tmp_path.iterdir()}
    for table, issues in json.loads((tmp_path / "manifest.json").read_text()).items():
        c = load(Path(f"contracts/{table}.yaml"))

        def scan(kind, c=c, table=table):
            return inspect_file(c, tmp_path / f"{table}_{kind}.csv", now)

        assert scan("clean") == []
        assert scan("dirty") == issues
        assert scan("schema_break")[0]["rule"] == "header"


def test_identifier_and_duplicate(tmp_path):
    p = tmp_path / "example.yaml"
    source = Path("contracts/orders.yaml").read_text()
    for text in [
        source.replace("table: orders", "table: bad-name"),
        source + "\nowner: other",
    ]:
        p.write_text(text)
        with pytest.raises(ValueError):
            load(p)


def test_empty(tmp_path):
    p = tmp_path / "empty.csv"
    c = load(Path("contracts/orders.yaml"))
    p.write_text(",".join(c.columns) + "\n")
    assert [e["rule"] for e in inspect_file(c, p, now)] == ["min_rows", "freshness"]


@pytest.mark.parametrize("kind,code", [("clean", 0), ("dirty", 2), ("schema_break", 3)])
def test_cli(kind, code, tmp_path):
    from typer.testing import CliRunner

    from contractgate.cli import app

    generate(tmp_path, day=datetime.now(UTC).date())
    result = CliRunner().invoke(
        app, ["preview", "contracts/orders.yaml", str(tmp_path / f"orders_{kind}.csv")]
    )
    assert result.exit_code == code
    assert json.loads(result.stdout)["rejected_rows"] == (4 if kind == "dirty" else 0)


def test_utc_r9():
    from contractgate.contracts.models import parse

    assert parse("timestamp", "2026-01-02T05:30:00+05:30") == now
    assert check(
        Column(type="timestamp", not_in_future=True), "2026-01-02T05:30:01+05:30", now
    ) == ["not_in_future"]


def test_bigint_range():
    assert check(Column(type="int"), str(2**63), now) == ["type"]


def test_invalid_table_r7():
    from contractgate.runner import run

    with pytest.raises(ValueError, match="identifier"):
        run("../orders", Path("missing.csv"))
