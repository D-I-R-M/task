import os
import sys
import tempfile
from datetime import date
from pathlib import Path

import pytest

# Isolated database and a fixed "today" so results are repeatable.
_tmp = tempfile.mkdtemp()
os.environ["PLANNER_DB"] = str(Path(_tmp) / "test.db")
os.environ["PLANNER_AS_OF"] = "2026-11-28"
PASSWORD = "test-only-password"
os.environ["PLANNER_PASSWORD"] = PASSWORD
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import db, seed  # noqa: E402
from app.scoring import assess  # noqa: E402

AS_OF = date(2026, 11, 28)


@pytest.fixture(scope="session")
def records():
    with db.session() as conn:
        seed.seed(conn)
        recs = db.load_records(conn)
    for r in recs:
        r["assessment"] = assess(r["asset"], r["readings"], r["inspections"], r["maintenance"], AS_OF)
    return recs


@pytest.fixture(scope="session")
def by_tag(records):
    return {r["asset"]["tag"]: r for r in records}


def make_transformer(**over):
    a = {"id": 1, "tag": "T-1", "name": "test", "type": "POWER_TRANSFORMER", "voltage_kv": 132,
         "install_year": 2015, "replacement_cost_inr": 3e7, "customers_affected": 10000,
         "has_backup": True, "utilisation_pct": 60, "oil_litres": 10000, "environment": "normal",
         "near_public": False, "near_water": False}
    a.update(over)
    return a


def good_oil(d):
    return [{"date": d, "param": p, "value": v} for p, v in
            [("h2", 20), ("ch4", 10), ("c2h2", 0), ("c2h4", 5), ("c2h6", 10), ("co", 200),
             ("bdv_kv", 65), ("moisture_ppm", 10), ("acidity_mgkoh", 0.03), ("furan_2fal_ppm", 0.1)]]
