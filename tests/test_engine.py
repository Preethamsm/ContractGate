import json
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import pytest
from psycopg import sql
from typer.testing import CliRunner

from contractgate.cli import app
from contractgate.db.repo import connect
from contractgate.runner import run
from datagen.generate import generate

pytestmark = pytest.mark.skipif(
    os.getenv("CG_INTEGRATION") != "1",
    reason="set CG_INTEGRATION=1 for local PostgreSQL",
)


@pytest.fixture
def db(tmp_path, monkeypatch):
    name = "cg_test_" + uuid4().hex
    monkeypatch.setenv("CG_MAX_QUARANTINE_PCT", "5")
    monkeypatch.setenv("CG_DATABASE", name)
    generate(tmp_path, day=datetime.now(UTC).date())
    with connect("postgres") as admin:
        admin.autocommit = True
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
        try:
            with connect() as conn:
                conn.autocommit = True
                conn.execute(Path("db/schema.sql").read_text())
                yield lambda q: conn.execute(q).fetchone()[0]
        finally:
            admin.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(name)))


def invoke(path, code=0, *extra):
    result = CliRunner().invoke(
        app, ["load", "--table", "orders", "--file", str(path), *extra]
    )
    assert result.exit_code == code, (result.output, result.exception)
    return json.loads(result.stdout)


def test_dirty_r1_r2_r3(db, tmp_path):
    r = invoke(tmp_path / "orders_dirty.csv")
    assert (r["rows_clean"], r["rows_quarantined"], r["rows_warned"]) == (96, 4, 1)
    assert db("select count(*) from quarantine.rejected_rows where reason<>''") == 5
    assert db("select count(distinct row_num) from quarantine.rejected_rows") == 4
    assert db("select customer from raw.orders where row_num=8") == ""
    assert db("select count(*) from raw.orders") == 100
    assert db("select discount from clean.orders where order_id='O6'") == 2
    assert db("select sum(failed) from ops.check_results where severity='warn'") == 1


def test_threshold_r4_r8(db, tmp_path):
    invoke(tmp_path / "orders_clean.csv")
    before = db(
        "select md5(string_agg(o::text,',' order by order_id)) from clean.orders o"
    )
    p = tmp_path / "orders_dirty.csv"
    assert invoke(p, 2, "--max-quarantine-pct", "3")["status"] == "FAILED_THRESHOLD"
    assert (
        db("select md5(string_agg(o::text,',' order by order_id)) from clean.orders o")
        == before
    )
    assert db("select count(*) from raw.orders") == 200
    assert db("select count(*) from quarantine.rejected_rows") == 5
    assert db("select rows_clean from ops.run_log where status='FAILED_THRESHOLD'") == 0
    assert invoke(p, 0, "--max-quarantine-pct", "4")["status"] == "SUCCESS"


def test_repeat_r5_r6(db, tmp_path):
    p = tmp_path / "orders_clean.csv"
    assert invoke(p)["rows_clean"] == 100
    assert invoke(p)["status"] == "SKIPPED"
    assert db("select count(*) from raw.orders") == 100
    assert invoke(p, 0, "--force")["rows_clean"] == 100
    p.write_text(p.read_text().replace("Buyer 1,", "Updated,", 1))
    invoke(p)
    assert db("select customer from clean.orders where order_id='O1'") == "Updated"
    assert db("select count(*) from clean.orders") == 100


def test_warn_only(db, tmp_path):
    p = tmp_path / "orders_clean.csv"
    p.write_text(p.read_text().replace(",0.1\n", ",2\n", 1))
    assert invoke(p)["status"] == "SUCCESS_WITH_WARNINGS"
    assert db("select count(*) from clean.orders") == 100


def test_bad_header(db, tmp_path):
    assert (
        invoke(tmp_path / "orders_schema_break.csv", 3)["status"] == "FAILED_CONTRACT"
    )
    assert db("select count(*) from clean.orders") == 0
    assert db("select count(*) from ops.run_log where status='FAILED_CONTRACT'") == 1


def test_concurrent(db, tmp_path):
    with ThreadPoolExecutor(2) as pool:
        results = list(
            pool.map(
                lambda _: run("orders", tmp_path / "orders_clean.csv")["status"],
                range(2),
            )
        )
    assert sorted(results) == ["SKIPPED", "SUCCESS"]
    assert db("select count(*) from raw.orders") == 100


def test_atomic_r8(db, tmp_path):
    db("select 1")
    with connect() as conn:
        conn.execute(
            "alter table clean.orders add constraint forced_failure check(quantity<0)"
        )
    result = CliRunner().invoke(
        app, ["load", "--table", "orders", "--file", str(tmp_path / "orders_dirty.csv")]
    )
    assert result.exit_code == 1
    for table in [
        "raw.orders",
        "ops.run_log",
        "quarantine.rejected_rows",
        "ops.check_results",
    ]:
        assert db(f"select count(*) from {table}") == 0


@pytest.mark.parametrize("table,n", [("plants", 3), ("production", 100)])
def test_other_tables(db, tmp_path, table, n):
    assert run(table, tmp_path / f"{table}_clean.csv")["rows_clean"] == n


def test_meta(db, tmp_path):
    invoke(tmp_path / "orders_clean.csv")
    assert db("select length(contract_sha256) from ops.run_log") == 64
    assert db("select length(source_sha256) from ops.run_log") == 64
    assert (
        db(
            "select checked from ops.check_results where column_name='quantity' and check_name='min'"
        )
        == 100
    )
    assert db("select count(*) from ops.v_freshness") == 1


def test_malformed_row(db, tmp_path):
    p = tmp_path / "orders_clean.csv"
    with p.open("a") as stream:
        stream.write("incomplete,1\n")
    assert invoke(p)["rows_quarantined"] == 1
    assert db("select row_data from quarantine.rejected_rows") == ["incomplete", "1"]
