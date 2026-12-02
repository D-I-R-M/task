"""SQLite storage. Plain sqlite3 keeps the dependency list short and the SQL visible."""
from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from datetime import date
from pathlib import Path

DB_PATH = Path(os.environ.get("PLANNER_DB", Path(__file__).resolve().parent.parent / "data" / "planner.db"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS substation (
    id              INTEGER PRIMARY KEY,
    code            TEXT UNIQUE NOT NULL,
    name            TEXT NOT NULL,
    voltage         TEXT NOT NULL,          -- e.g. '132/33 kV'
    district        TEXT,
    customers       INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS asset (
    id                   INTEGER PRIMARY KEY,
    tag                  TEXT UNIQUE NOT NULL,   -- e.g. RDR-TX-01
    substation_id        INTEGER NOT NULL REFERENCES substation(id),
    type                 TEXT NOT NULL,          -- key of config.ASSET_TYPES
    name                 TEXT NOT NULL,
    make                 TEXT,
    rating               TEXT,
    voltage_kv           REAL,
    install_year         INTEGER NOT NULL,
    replacement_cost_inr REAL NOT NULL,
    customers_affected   INTEGER NOT NULL DEFAULT 0,
    has_backup           INTEGER NOT NULL DEFAULT 0,  -- N-1 available
    utilisation_pct      REAL,                        -- transformers: peak load %
    oil_litres           REAL DEFAULT 0,
    environment          TEXT DEFAULT 'normal',
    near_public          INTEGER DEFAULT 0,
    near_water           INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS condition_reading (
    id        INTEGER PRIMARY KEY,
    asset_id  INTEGER NOT NULL REFERENCES asset(id) ON DELETE CASCADE,
    date      TEXT NOT NULL,
    param     TEXT NOT NULL,
    value     REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_reading_asset ON condition_reading(asset_id, param, date);
CREATE TABLE IF NOT EXISTS inspection (
    id        INTEGER PRIMARY KEY,
    asset_id  INTEGER NOT NULL REFERENCES asset(id) ON DELETE CASCADE,
    date      TEXT NOT NULL,
    score     INTEGER NOT NULL CHECK (score BETWEEN 1 AND 5),
    notes     TEXT
);
CREATE TABLE IF NOT EXISTS maintenance_event (
    id          INTEGER PRIMARY KEY,
    asset_id    INTEGER NOT NULL REFERENCES asset(id) ON DELETE CASCADE,
    date        TEXT NOT NULL,
    kind        TEXT NOT NULL CHECK (kind IN ('PREVENTIVE', 'CORRECTIVE')),
    description TEXT NOT NULL,
    cost_inr    REAL DEFAULT 0
);
"""


def connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    # Wait for another write to finish rather than failing with "database is locked".
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


@contextmanager
def session():
    conn = connect()
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_schema(conn: sqlite3.Connection) -> None:
    # Write-ahead logging lets pages be read while a record is being saved.
    # The setting is stored in the database file.
    conn.execute("PRAGMA journal_mode = WAL")
    conn.executescript(SCHEMA)


def begin_write(conn: sqlite3.Connection) -> None:
    """Take the write lock now, so a check and the insert after it happen as one step."""
    conn.execute("BEGIN IMMEDIATE")


def _d(s: str) -> date:
    return date.fromisoformat(s)


def _asset_row(r: sqlite3.Row) -> dict:
    a = dict(r)
    a["has_backup"] = bool(a["has_backup"])
    a["near_public"] = bool(a["near_public"])
    a["near_water"] = bool(a["near_water"])
    return a


ASSET_SELECT = """
SELECT a.*, s.name AS substation_name, s.code AS substation_code
FROM asset a JOIN substation s ON s.id = a.substation_id
"""


def load_records(conn: sqlite3.Connection, asset_id: int | None = None) -> list[dict]:
    """Assets with their full history, as plain dicts ready for scoring."""
    if asset_id is None:
        assets = [_asset_row(r) for r in conn.execute(ASSET_SELECT + " ORDER BY a.tag")]
    else:
        assets = [_asset_row(r) for r in conn.execute(ASSET_SELECT + " WHERE a.id = ?", (asset_id,))]
    if not assets:
        return []
    ids = [a["id"] for a in assets]
    marks = ",".join("?" * len(ids))
    readings, inspections, maintenance = {i: [] for i in ids}, {i: [] for i in ids}, {i: [] for i in ids}
    for r in conn.execute(f"SELECT * FROM condition_reading WHERE asset_id IN ({marks}) ORDER BY date", ids):
        readings[r["asset_id"]].append({"id": r["id"], "date": _d(r["date"]), "param": r["param"], "value": r["value"]})
    for r in conn.execute(f"SELECT * FROM inspection WHERE asset_id IN ({marks}) ORDER BY date", ids):
        inspections[r["asset_id"]].append({"id": r["id"], "date": _d(r["date"]), "score": r["score"], "notes": r["notes"]})
    for r in conn.execute(f"SELECT * FROM maintenance_event WHERE asset_id IN ({marks}) ORDER BY date", ids):
        maintenance[r["asset_id"]].append({"id": r["id"], "date": _d(r["date"]), "kind": r["kind"],
                                           "description": r["description"], "cost_inr": r["cost_inr"]})
    return [{"asset": a, "readings": readings[a["id"]], "inspections": inspections[a["id"]],
             "maintenance": maintenance[a["id"]]} for a in assets]
