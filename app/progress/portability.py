"""Whole-database export, import and reset (the Settings page)."""
from __future__ import annotations

import sqlite3

from .connection import TABLES, fetch_all, migrate_legacy_packs, now_iso, transaction

EXPORT_VERSION = 1


def export_all() -> dict:
    return {
        "version": EXPORT_VERSION,
        "exported_at": now_iso(),
        "tables": {t: [dict(r) for r in fetch_all(f"SELECT * FROM {t}")] for t in TABLES},
    }


def _validated_rows(table: str, rows: object, allowed: set[str]) -> list[dict]:
    if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
        raise ValueError(f"{table} must be a list of rows")
    for row in rows:
        if not set(row) <= allowed:
            raise ValueError(f"unknown columns for {table}")
    return rows


def import_all(data: dict) -> dict[str, int]:
    """Replace all progress with ``data`` (an ``export_all`` payload).

    Runs in one transaction, so an invalid file leaves existing progress intact.
    """
    if not isinstance(data, dict) or not isinstance(data.get("tables"), dict):
        raise ValueError("not a valid export file")
    tables = data["tables"]
    counts: dict[str, int] = {}
    try:
        with transaction() as conn:
            for table in TABLES:
                allowed = {
                    r["name"] for r in conn.execute(f"PRAGMA table_info({table})")
                }
                rows = _validated_rows(table, tables.get(table, []), allowed)
                conn.execute(f"DELETE FROM {table}")
                counts[table] = len(rows)
                if not rows:
                    continue
                cols = list(rows[0])
                sql = (
                    f"INSERT INTO {table} ({', '.join(cols)}) "
                    f"VALUES ({', '.join('?' for _ in cols)})"
                )
                conn.executemany(sql, [tuple(r.get(c) for c in cols) for r in rows])
            migrate_legacy_packs(conn)
    except sqlite3.Error as exc:
        raise ValueError(f"export file does not fit the schema: {exc}") from exc
    return counts


def reset() -> None:
    with transaction() as conn:
        for table in TABLES:
            conn.execute(f"DELETE FROM {table}")
        conn.execute("DELETE FROM sqlite_sequence")
