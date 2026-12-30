"""Whole-database export, import and reset (the Settings page)."""
from __future__ import annotations

import sqlite3
import json
from collections import defaultdict

from .connection import TABLES, fetch_all, migrate_legacy_packs, now_iso, transaction

EXPORT_VERSION = 2


def collection_rows():
    return [{**dict(row), "data": json.loads(row["data"])}
            for row in fetch_all("SELECT * FROM collections")]


def export_all() -> dict:
    with transaction():
        return {
            "version": EXPORT_VERSION,
            "exported_at": now_iso(),
            "tables": {t: collection_rows() if t == "collections" else
                       [dict(r) for r in fetch_all(f"SELECT * FROM {t}")] for t in TABLES},
        }


def migrate(tables):
    history = defaultdict(list)
    for event in sorted(tables.get("attempts", []), key=lambda x: x.get("id", 0)):
        history[event["puzzle_id"]].append(event)
    states = []
    total = 0
    for old in tables["puzzle_state"]:
        pid = old["puzzle_id"]
        events = history[pid]
        count = old.get("attempts", 1)
        status = "solved" if old.get("last_result", "solved" if old.get("solved") else "failed") == "solved" else "failed"
        first = status if count == 1 else None
        duration = old.get("total_time_ms") if count == 1 else None
        initial = duration
        total += old.get("total_time_ms") or 0
        failures = 0
        recovery = 0
        solved_at = old.get("solved_at") or old.get("first_solved_at")
        for i, event in enumerate(events):
            status = "solved" if event["result"] == "solved" else "failed"
            duration = event.get("time_ms", event.get("elapsed_ms"))
            if not i:
                first, initial = status, duration
            if status == "failed":
                failures += 1
                recovery = 0
            else:
                solved_at = event.get("created_at")
                if failures:
                    recovery = min(2, recovery + 1)
        failures = max(failures, old.get("wrong", 0), int(status == "failed"))
        states.append(dict(puzzle_id=pid, pack=old["pack"], track=old.get("track"),
                           status=status, first_result=first, first_time_ms=initial,
                           latest_time_ms=duration, times_failed=failures, recovery_count=recovery,
                           last_solved_at=old["last_seen_at"] if status == "solved" else solved_at,
                           last_played_at=old["last_seen_at"]))
    return {**tables, "puzzle_state": states, "collections": [],
            "meta": [*tables.get("meta", []), {"key": "extra_ms", "value": str(total)}]}


def _insert_rows(conn: sqlite3.Connection, table: str, rows: list[dict]) -> None:
    if not rows:
        return
    cols = list(rows[0])
    if any(set(r) != set(cols) for r in rows):
        raise ValueError("Inconsistent backup columns")
    sql = (
        f"INSERT INTO {table} ({', '.join(cols)}) "
        f"VALUES ({', '.join('?' for _ in cols)})"
    )
    conn.executemany(sql, [tuple(r.get(c) for c in cols) for r in rows])


def initialize(conn, schema):
    columns = {r["name"] for r in conn.execute("PRAGMA table_info(puzzle_state)")}
    if columns and "status" not in columns:
        tables = {t: [dict(r) for r in conn.execute(f"SELECT * FROM {t}")]
                  for t in ("puzzle_state", "attempts", "sessions", "meta")}
        migrated = migrate(tables)
        for name in tables:
            conn.execute(f"DROP TABLE {name}")
    else:
        migrated = None
    for statement in schema.split(";"):
        if statement.strip():
            conn.execute(statement)
    if migrated:
        for name in ("puzzle_state", "meta"):
            _insert_rows(conn, name, migrated[name])
    migrate_legacy_packs(conn)


def _is_non_neg_int(val: object) -> bool:
    return type(val) is int and val >= 0


def _valid_result(v: object) -> bool:
    if not isinstance(v, dict):
        return False
    if not all(_is_non_neg_int(v.get(k)) for k in ("total", "solved", "elapsed_ms")):
        return False
    if v["solved"] > v["total"]:
        return False
    cm = v.get("correct_ms")
    return cm is None or _is_non_neg_int(cm)


def validate_collection(row):
    """Validate the bounded parts used by resume, comparison and checkpointing."""
    d = row.get("data")
    if not isinstance(d, dict) or not isinstance(row.get("key"), str) or not row["key"]:
        raise ValueError("Invalid collection")
    if not _is_non_neg_int(row.get("revision")):
        raise ValueError("Invalid revision")
    if not isinstance(d.get("title"), str) or not _is_non_neg_int(d.get("count")):
        raise ValueError("Missing collection title or count")
    if not _is_non_neg_int(d.get("lifetime_ms")):
        raise ValueError("Invalid training time")
    history = d.get("history")
    if not isinstance(history, list) or len(history) != min(d["count"], 7):
        raise ValueError("Invalid run history")
    for h in history:
        if not isinstance(h, dict) or not isinstance(h.get("completed_at"), str):
            raise ValueError("Invalid run summary")
        if not _valid_result(h) or not _is_non_neg_int(h.get("number")):
            raise ValueError("Invalid run totals")
    if "active" in d:
        a = d["active"]
        if not isinstance(a, dict) or not _is_non_neg_int(a.get("total")):
            raise ValueError("Invalid active run")
        if not isinstance(a.get("results"), dict) or not isinstance(a.get("pending"), dict):
            raise ValueError("Invalid puzzle progress")
        if not all(_valid_result(v) for v in a["results"].values()):
            raise ValueError("Invalid active result")
        if any(not _is_non_neg_int(t) for t in a["pending"].values()):
            raise ValueError("Invalid unfinished time")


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
    if "puzzle_state" not in tables or data.get("version") not in (1, 2):
        raise ValueError("Unsupported or incomplete backup")
    if data["version"] == 2 and set(tables) != set(TABLES):
        raise ValueError("Missing backup tables")
    counts: dict[str, int] = {}
    try:
        if data["version"] == 1:
            if not isinstance(tables["puzzle_state"], list):
                raise ValueError("Invalid legacy puzzle records")
            tables = migrate(tables)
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
                if table == "collections":
                    for row in rows:
                        validate_collection(row)
                    rows = [{**r, "data": json.dumps(r["data"])} for r in rows]
                if table == "meta":
                    for r in rows:
                        if r.get("key") in ("user_rating", "extra_ms"):
                            int(r["value"])
                _insert_rows(conn, table, rows)
            migrate_legacy_packs(conn)
    except (sqlite3.Error, KeyError, TypeError, AttributeError) as exc:
        raise ValueError(f"export file does not fit the schema: {exc}") from exc
    return counts


def reset() -> None:
    with transaction() as conn:
        for table in TABLES:
            conn.execute(f"DELETE FROM {table}")
        conn.execute("DELETE FROM sqlite_sequence")
