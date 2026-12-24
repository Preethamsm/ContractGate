import os
from collections.abc import Iterable
from decimal import Decimal
from pathlib import Path

import psycopg
from dotenv import dotenv_values
from psycopg import Cursor, sql
from psycopg.types.json import Jsonb

from ..contracts.models import Contract, parse
from ..ingest.csv_source import Source


def settings() -> dict:
    return {**dotenv_values(Path(".env")), **os.environ}


def connect(database: str | None = None) -> psycopg.Connection:
    env = settings()
    return psycopg.connect(
        host="127.0.0.1",
        port=int(env.get("CG_PORT", 5433)),
        user="contractgate",
        dbname=database or env.get("CG_DATABASE", "contractgate"),
        password=env.get("POSTGRES_PASSWORD"),
        connect_timeout=5,
        application_name="contractgate",
    )


def begin(
    cur: Cursor,
    c: Contract,
    src: Source,
    fingerprint: str,
    force: bool,
    git_sha: str | None,
) -> tuple:
    cur.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", (c.table,))
    cur.execute(
        """SELECT EXISTS(SELECT 1 FROM ops.run_log WHERE table_name=%s AND source_sha256=%s AND contract_version=%s AND status IN ('SUCCESS','SUCCESS_WITH_WARNINGS'))""",
        (c.table, src.digest, c.version),
    )
    skip = cur.fetchone()[0] and not force
    cur.execute(
        """INSERT INTO ops.run_log(table_name,source_file,source_sha256,contract_version,owner_name,max_age_hours,contract_sha256,status,git_sha)
 VALUES (%s,%s,%s,%s,%s,%s,%s,'RUNNING',%s) RETURNING run_id""",
        (
            c.table,
            src.name,
            src.digest,
            c.version,
            c.owner,
            c.freshness.max_age_hours if c.freshness else None,
            fingerprint,
            git_sha,
        ),
    )
    return cur.fetchone()[0], skip


def names(items: Iterable[str]) -> sql.Composed:
    return sql.SQL(",").join(map(sql.Identifier, items))


def raw(cur: Cursor, c: Contract, src: Source, rid) -> None:
    stmt = sql.SQL("COPY {} ({}) FROM STDIN").format(
        sql.Identifier("raw", c.table), names(["run_id", "row_num", *src.header])
    )
    with cur.copy(stmt) as copy:
        for i, row in enumerate(src.rows, 1):
            copy.write_row(
                (
                    rid,
                    i,
                    *[row[j] if j < len(row) else None for j in range(len(src.header))],
                )
            )


def quarantine(cur: Cursor, c: Contract, src: Source, rid, issues: list) -> None:
    records = []
    for e in issues:
        i = e["row"]
        if i and e["severity"] == "error":
            row = src.rows[i - 1]
            data = dict(zip(src.header, row)) if len(row) == len(src.header) else row
            col, rule = e["column"], e["rule"]
            records.append(
                (rid, c.table, i, col, rule, f"{col} failed {rule}", Jsonb(data))
            )
    cur.executemany(
        """INSERT INTO quarantine.rejected_rows(run_id,table_name,row_num,column_name,check_name,reason,row_data) VALUES (%s,%s,%s,%s,%s,%s,%s)""",
        records,
    )


def typed(col, value: str):
    if not value.strip():
        return None
    try:
        parsed = parse(col.type, value)
        return Decimal(value) if col.type == "float" else parsed
    except ValueError:
        if col.severity == "warn" and col.nullable:
            return None
        raise


def upsert(
    cur: Cursor, c: Contract, src: Source, rid, bad: set[int], rollback: bool
) -> None:
    cols = ["run_id", *src.header]
    updates = sql.SQL(",").join(
        sql.SQL("{}=EXCLUDED.{}").format(sql.Identifier(k), sql.Identifier(k))
        for k in cols
        if k not in c.primary_key
    )
    stmt = sql.SQL(
        "INSERT INTO {} ({}) VALUES ({}) ON CONFLICT ({}) DO UPDATE SET {}"
    ).format(
        sql.Identifier("clean", c.table),
        names(cols),
        sql.SQL(",").join(sql.Placeholder() for _ in cols),
        names(c.primary_key),
        updates,
    )

    def records():
        for i, row in enumerate(src.rows, 1):
            if i not in bad:
                yield (rid, *(typed(c.columns[k], v) for k, v in zip(src.header, row)))

    cur.execute("SAVEPOINT before_clean")
    cur.executemany(stmt, records())
    if rollback:
        cur.execute("ROLLBACK TO SAVEPOINT before_clean")
    cur.execute("RELEASE SAVEPOINT before_clean")


def finish(cur: Cursor, c: Contract, rid, summary: dict, metrics: list, newest) -> dict:
    cur.executemany(
        "INSERT INTO ops.check_results(run_id,table_name,column_name,check_name,severity,checked,failed) VALUES(%s,%s,%s,%s,%s,%s,%s)",
        [(rid, c.table, *m) for m in metrics],
    )
    cur.execute(
        """UPDATE ops.run_log SET status=%(status)s,finished_at=clock_timestamp(),rows_read=%(rows_read)s,rows_clean=%(rows_clean)s,rows_quarantined=%(rows_quarantined)s,rows_warned=%(rows_warned)s,quarantine_pct=%(quarantine_pct)s,newest_value=%(newest)s WHERE run_id=%(run_id)s RETURNING round(extract(epoch from (finished_at-started_at))*1000)""",
        {**summary, "newest": newest, "run_id": rid},
    )
    return dict(
        summary, table=c.table, run_id=str(rid), duration_ms=int(cur.fetchone()[0])
    )
