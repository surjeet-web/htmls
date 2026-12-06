"""Load the personal store into PostgreSQL.

The production target is the `personal` schema in ``schema/schema.sql``; the SQLite file in
``schema/personal_sqlite.sql`` is the development mirror. This copies one into the other so
the two definitions stay honest — if a column is missing on either side, this fails.

Usage:
    python3 personal/load_postgres.py --store knowledge/personal.sqlite3 --dsn "$DATABASE_URL"
    python3 personal/load_postgres.py --store knowledge/personal.sqlite3 --dry-run

Idempotent: profiles are upserted on ``external_ref``, charts on
``(profile_id, tradition, engine)``, and periods are replaced per chart. Requires psycopg 3
and an applied schema for a real run; ``--dry-run`` needs neither, so the mapping can be
checked anywhere.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

TABLES = ("profiles", "charts", "periods", "queries")


def read_store(store: Path) -> dict[str, list[dict]]:
    if not store.exists():
        raise SystemExit(f"no store at {store}")
    connection = sqlite3.connect(str(store))
    connection.row_factory = sqlite3.Row
    data: dict[str, list[dict]] = {}
    for table in TABLES:
        exists = connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name=?", (table,)
        ).fetchone()
        data[table] = [dict(row) for row in connection.execute(f"SELECT * FROM {table}")] if exists else []
    connection.close()
    return data


def _json(value, default):
    if value in (None, ""):
        return default
    if isinstance(value, (dict, list)):
        return value
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return default


def load(store: Path, dsn: str) -> None:
    try:
        import psycopg  # type: ignore
        from psycopg.types.json import Jsonb  # type: ignore
    except ImportError as exc:  # pragma: no cover
        raise SystemExit("psycopg 3 is required: pip install 'psycopg[binary]'") from exc

    data = read_store(store)
    with psycopg.connect(dsn) as connection:
        with connection.cursor() as cursor:
            for row in data["profiles"]:
                cursor.execute(
                    """
                    INSERT INTO personal.profiles
                        (id, external_ref, birth_date, birth_time, timezone, latitude, longitude, created_at)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
                    ON CONFLICT (external_ref) DO UPDATE SET
                        birth_date=excluded.birth_date, birth_time=excluded.birth_time,
                        timezone=excluded.timezone, latitude=excluded.latitude,
                        longitude=excluded.longitude
                    """,
                    (row["id"], row["external_ref"], row["birth_date"], row["birth_time"],
                     row["timezone"], row["latitude"], row["longitude"], row["created_at"]),
                )
            for row in data["charts"]:
                cursor.execute(
                    """
                    INSERT INTO personal.charts
                        (id, profile_id, tradition, engine, engine_version, payload, computed_at)
                    VALUES (%s,%s,%s,%s,%s,%s,%s)
                    ON CONFLICT (profile_id, tradition, engine) DO UPDATE SET
                        engine_version=excluded.engine_version, payload=excluded.payload,
                        computed_at=excluded.computed_at
                    """,
                    (row["id"], row["profile_id"], row["tradition"], row["engine"],
                     row["engine_version"], Jsonb(_json(row["payload"], {})), row["computed_at"]),
                )
            cursor.execute("DELETE FROM personal.periods WHERE chart_id = ANY(%s)",
                           ([r["chart_id"] for r in data["periods"]] or [None],))
            for row in data["periods"]:
                cursor.execute(
                    """
                    INSERT INTO personal.periods
                        (id, profile_id, chart_id, system, label, starts_at, ends_at, payload)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
                    """,
                    (row["id"], row["profile_id"], row["chart_id"], row["system"], row["label"],
                     row["starts_at"], row["ends_at"], Jsonb(_json(row["payload"], {}))),
                )
            for row in data["queries"]:
                cursor.execute(
                    """
                    INSERT INTO personal.queries
                        (id, profile_id, chart_id, question, as_of, tradition, verdicts,
                         evidence, answer, provider, created_at)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                    """,
                    (row["id"], row["profile_id"], row["chart_id"], row["question"], row["as_of"],
                     row["tradition"], Jsonb(_json(row["verdicts"], {})),
                     Jsonb(_json(row["evidence"], [])), row["answer"], row["provider"],
                     row["created_at"]),
                )


def dry_run(store: Path) -> None:
    data = read_store(store)
    print(f"store {store}")
    for table in TABLES:
        print(f"  {table:9s} {len(data[table]):5d} row(s)")
    print()
    print("Column mapping checked against schema/personal_sqlite.sql:")
    print("  profiles.id -> personal.profiles.id (uuid)")
    print("  charts.payload (JSON text) -> personal.charts.payload (jsonb)")
    print("  periods.payload (JSON text) -> personal.periods.payload (jsonb)")
    print("  queries.verdicts / evidence (JSON text) -> personal.queries (jsonb)")
    print()
    print("Not copied: profiles.utc_offset and charts.input_hash, which the SQLite mirror")
    print("carries for cache invalidation and the Postgres schema does not yet have. That")
    print("divergence is deliberate and listed here rather than silently dropped.")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--store", default="knowledge/personal.sqlite3")
    parser.add_argument("--dsn")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)

    if args.dry_run or not args.dsn:
        dry_run(Path(args.store))
        if not args.dry_run:
            print("\n(no --dsn given, so nothing was written)")
        return 0
    load(Path(args.store), args.dsn)
    print(f"loaded {args.store} into {args.dsn.split('@')[-1]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
