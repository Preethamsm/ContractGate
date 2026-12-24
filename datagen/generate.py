import csv
import json
import random
from datetime import UTC, date, datetime
from pathlib import Path


def generate(out: Path, seed: int = 42, day: date = date(2026, 1, 1)) -> None:
    out.mkdir(exist_ok=True, parents=True)
    rng = random.Random(seed)
    manifest = {}

    def write(table: str, fields: str, rows: list[list], changes: list[tuple]) -> None:
        names = fields.split()
        manifest[table] = []
        for kind in ("clean", "dirty", "schema_break"):
            if kind == "dirty":
                for i, col, val, rule, severity in changes:
                    rows[i - 1][names.index(col)] = val
                    manifest[table].append(
                        {"row": i, "column": col, "rule": rule, "severity": severity}
                    )
            with (out / f"{table}_{kind}.csv").open(
                "w", newline="", encoding="utf8"
            ) as fp:
                writer = csv.writer(fp)
                writer.writerow(
                    names if kind != "schema_break" else ["renamed_id", *names[1:]]
                )
                writer.writerows(rows)

    write(
        "plants",
        "plant_id city region",
        [[1, "Mysuru", ""], [2, "Pune", ""], [3, "Chennai", ""]],
        [(2, "city", " ", "nullable", "error")],
    )
    write(
        "production",
        "batch_id plant_id units produced_on",
        [[i, i % 3 + 1, rng.randint(5, 500), day] for i in range(1, 101)],
        [(3, "units", -1, "min", "error")],
    )
    write(
        "orders",
        "order_id plant_id customer product_code quantity unit_price status order_date discount",
        [
            [
                f"O{i}",
                i % 3 + 1,
                f"Buyer {i % 10}",
                f"AB-{i:04}",
                rng.randint(1, 500),
                12.50,
                "open",
                day,
                0.1,
            ]
            for i in range(1, 101)
        ],
        [
            (2, "order_id", "O1", "unique", "error"),
            (4, "quantity", -2, "min", "error"),
            (4, "status", "bad", "allowed", "error"),
            (6, "discount", 2, "max", "warn"),
            (8, "customer", "", "nullable", "error"),
            (9, "unit_price", "abc", "type", "error"),
        ],
    )
    (out / "manifest.json").write_text(
        json.dumps(manifest, indent=2), encoding="utf8", newline="\n"
    )


if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser()
    p.add_argument("--today", action="store_true")
    p.add_argument("--seed", type=int, default=42)
    args = p.parse_args()
    generate(
        Path("data"),
        args.seed,
        datetime.now(UTC).date() if args.today else date(2026, 1, 1),
    )
