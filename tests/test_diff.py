import subprocess
from pathlib import Path

import pytest
from typer.testing import CliRunner

from contractgate.cli import app
from contractgate.contracts.diff import classify, evaluate
from contractgate.contracts.models import load


@pytest.mark.parametrize(
    "before,after,level",
    [
        ({"type": "int"}, {"type": "float"}, 3),
        ({"nullable": True}, {"nullable": False}, 3),
        ({"min": 0}, {"min": 1}, 3),
        ({"max": 5}, {"max": 4}, 3),
        ({"allowed": ["a", "b"]}, {"allowed": ["b"]}, 3),
        ({}, {"regex": "foo"}, 3),
        ({}, {"max_length": 2}, 3),
        ({"severity": "warn"}, {"severity": "error"}, 3),
        ({"severity": "error"}, {"severity": "warn"}, 2),
        ({"nullable": False}, {"nullable": True}, 2),
        ({"min": 1}, {"min": 0}, 2),
        ({"allowed": ["b"]}, {"allowed": ["b", "c"]}, 2),
        ({}, {"unique": True}, 3),
        ({"regex": "a"}, {"regex": "b"}, 3),
        ({"max_length": 5}, {"max_length": 6}, 2),
    ],
)
def test_columns(before, after, level):
    c = load(Path("contracts/orders.yaml"))
    name = (
        "quantity" if any(k in before for k in ("min", "max", "type")) else "customer"
    )

    def variant(attrs):
        d = c.model_dump()
        d["columns"][name].update(attrs)
        return type(c).model_validate(d)

    assert classify(variant(before), variant(after))[0] == level


@pytest.mark.parametrize(
    "prop,value,level",
    [
        ("owner", "new", 1),
        ("description", "updated", 1),
        ("primary_key", ["plant_id"], 3),
        ("min_rows", 10, 3),
    ],
)
def test_table(prop, value, level):
    c = load(Path("contracts/orders.yaml"))
    assert classify(c, c.model_copy(update={prop: value}))[0] == level


@pytest.mark.parametrize(
    "version,ok",
    [
        ("0.9.0", False),
        ("1.0.0", False),
        ("1.0.1", False),
        ("1.1.0", True),
        ("2.0.0", True),
    ],
)
def test_versions(version, ok):
    c = load(Path("contracts/orders.yaml"))
    new = c.model_copy(deep=True, update={"version": version})
    new.columns["customer"].nullable = True
    assert evaluate(c, new)[0] == ok


def test_column_changes():
    c = load(Path("contracts/orders.yaml"))
    new = c.model_copy(deep=True)
    new.columns["extra"] = new.columns["customer"].model_copy()
    assert classify(c, new)[0] == 3
    new.columns["extra"].nullable = True
    assert classify(c, new)[0] == 2
    assert classify(new, c)[0] == 3
    assert evaluate(c, c)[0]
    assert not evaluate(c, c.model_copy(update={"version": "0.9.0"}))[0]


def test_git(tmp_path, monkeypatch):
    root = Path.cwd()
    p = tmp_path / "contracts/plants.yaml"
    p.parent.mkdir()
    p.write_text(
        "table: plants\nowner: operations\nversion: 1.0.0\nprimary_key: [plant_id]\nmin_rows: 1\ncolumns:\n  plant_id: {type: int, unique: true}\n  city: {type: string}\n"
    )
    monkeypatch.chdir(tmp_path)
    for args in [
        ("init",),
        ("add", "contracts"),
        (
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@example.org",
            "-c",
            "commit.gpgsign=false",
            "commit",
            "-m",
            "base",
        ),
    ]:
        subprocess.run(["git", *args], check=True, capture_output=True)

    def check(code, word):
        r = CliRunner().invoke(app, ["diff", "--base-ref", "HEAD"])
        assert r.exit_code == code and word in r.stdout, (r.stdout, r.exception)

    check(0, "PASS")
    p.write_bytes((root / "docs/demo/breaking.yaml").read_bytes())
    check(1, "city")
    p.write_bytes((root / "docs/demo/compatible.yaml").read_bytes())
    check(0, "region")
    p.write_text("invalid: true")
    check(1, "FAIL")
    p.unlink()
    check(1, "removed")
