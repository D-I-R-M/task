"""Regression tests for faults that appear during live use: unsafe file serving and bad or partial data entry."""
import sqlite3
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
from urllib.parse import quote

import pytest
from fastapi.testclient import TestClient

from app import db
from app.main import DIST, app

from .conftest import PASSWORD, good_oil, make_transformer

DAY = "2026-11-20"
BACKEND = Path(__file__).resolve().parents[1]


@pytest.fixture()
def client(records):
    with TestClient(app, raise_server_exceptions=False) as c:
        assert c.post("/api/login", json={"password": PASSWORD}).status_code == 200
        c.post("/api/reset")
        yield c
        c.post("/api/reset")


def _id(client, tag):
    return next(a["id"] for a in client.get("/api/assets").json() if a["tag"] == tag)


def _detail(client, tag):
    return client.get(f"/api/assets/{_id(client, tag)}").json()


def _add(client, tag, kind, body):
    r = client.post(f"/api/assets/{_id(client, tag)}/{kind}", json=body)
    assert r.status_code == 201, r.text


def _factor(detail, key):
    return next((f for f in detail["assessment"]["factors"] if f["key"] == key), None)


# --- 1. the static route only serves the built frontend ----------------------
@pytest.mark.skipif(not DIST.exists(), reason="frontend not built")
@pytest.mark.parametrize("path", [
    "%2e%2e%2f%2e%2e%2fbackend%2fapp%2fconfig.py",              # relative escape
    quote((BACKEND / "app" / "config.py").as_posix(), safe=""),  # absolute path
])
def test_files_outside_dist_are_not_served(client, path):
    r = client.get(f"http://testserver/{path}")
    assert "Methodology constants" not in r.text
    assert '<div id="root">' in r.text


@pytest.mark.skipif(not DIST.exists(), reason="frontend not built")
def test_frontend_files_and_routes_still_served(client):
    assert '<div id="root">' in client.get("/").text
    assert '<div id="root">' in client.get("/assets/3").text
    assert client.get("/favicon.svg").headers["content-type"].startswith("image/svg")


# --- 2. a partial gas entry does not erase earlier results -------------------
def test_partial_dga_entry_keeps_other_gases(client):
    _add(client, "RDR-TX-02", "readings", {"date": DAY, "values": {"h2": 10}})
    d = _detail(client, "RDR-TX-02")
    assert d["assessment"]["health_score"] >= 7.0
    assert "C₂H₂ 38 ppm" in _factor(d, "dga")["detail"]
    assert _factor(d, "dga_trend") is not None


def test_new_low_value_replaces_the_old_one_for_that_gas(client):
    _add(client, "RDR-TX-02", "readings", {"date": DAY, "values": {"c2h2": 0}})
    d = _detail(client, "RDR-TX-02")
    assert "C₂H₂" not in _factor(d, "dga")["detail"]
    # H₂ and C₂H₄ have not been retested since they rose, so that rise still counts,
    # dated from the test they are compared with.
    trend = _factor(d, "dga_trend")["detail"]
    assert "C₂H₂" not in trend and "since 2025-03-08" in trend


# --- 3. impossible numbers are rejected and nothing is stored ----------------
@pytest.mark.parametrize("kind,body", [
    ("readings", '{"date":"%s","values":{"h2":1e308,"ch4":1e308}}'),
    ("readings", '{"date":"%s","values":{"h2":Infinity}}'),
    ("readings", '{"date":"%s","values":{"h2":NaN}}'),
    ("readings", '{"date":"%s","values":{"h2":1000001}}'),
    ("maintenance", '{"date":"%s","kind":"PREVENTIVE","description":"abc","cost_inr":1e999}'),
    ("maintenance", '{"date":"%s","kind":"PREVENTIVE","description":"abc","cost_inr":NaN}'),
])
def test_impossible_numbers_rejected(client, kind, body):
    before = _detail(client, "RDR-TX-01")
    aid = before["asset"]["id"]
    r = client.post(f"/api/assets/{aid}/{kind}", content=body % DAY,
                    headers={"Content-Type": "application/json"})
    assert r.status_code == 422, r.text
    assert r.json()["detail"]
    for url in ("/api/assets", "/api/summary", "/api/plan"):
        assert client.get(url).status_code == 200
    assert _detail(client, "RDR-TX-01") == before


def test_every_parameter_has_a_limit_that_admits_the_seed_data(records):
    from app import config as C

    assert set(C.PARAMETER_MAX) == set(C.PARAMETER_UNITS)
    for rec in records:
        for r in rec["readings"]:
            assert r["value"] <= C.PARAMETER_MAX[r["param"]]


# --- 4. re-entering a value for the same date corrects it --------------------
def test_same_day_reading_correction(client):
    tag = "RDR-CB-33-01"
    original = _detail(client, tag)["assessment"]["health_score"]
    _add(client, tag, "readings", {"date": DAY, "values": {"contact_resistance_pct": 1050}})
    assert _detail(client, tag)["assessment"]["health_score"] >= 7.0
    _add(client, tag, "readings", {"date": DAY, "values": {"contact_resistance_pct": 105}})
    d = _detail(client, tag)
    assert d["assessment"]["health_score"] == pytest.approx(original, abs=0.05)
    assert [r["value"] for r in d["readings"]["contact_resistance_pct"] if r["date"] == DAY] == [105]


def test_same_day_inspection_correction(client):
    tag = "RDR-CB-33-01"
    _add(client, tag, "inspections", {"date": DAY, "score": 5, "notes": "wrong asset"})
    _add(client, tag, "inspections", {"date": DAY, "score": 1, "notes": "corrected"})
    assert _factor(_detail(client, tag), "inspection")["value"] == 1


# --- 5. one new result does not make old results fresh -----------------------
def test_unrelated_reading_does_not_clear_stale_flag(client):
    tag = "KCH-BAT-01"
    _add(client, tag, "readings", {"date": DAY, "values": {"internal_resistance_increase_pct": 5}})
    d = _detail(client, tag)
    assert d["assessment"]["freshness"]["stale"]
    assert "Capacity" in d["assessment"]["freshness"]["note"]
    assert d["recommendation"]["action"] == "RETEST"
    _add(client, tag, "readings", {"date": DAY, "values": {"capacity_pct": 95}})
    assert not _detail(client, tag)["assessment"]["freshness"]["stale"]


def test_never_measured_parameter_counts_as_missing(client):
    tag = "PNT-ISO-11-02"
    _add(client, tag, "readings", {"date": DAY, "values": {"contact_resistance_pct": 100}})
    assert _detail(client, tag)["assessment"]["freshness"]["stale"]
    _add(client, tag, "readings", {"date": DAY, "values": {"thermo_delta_t_c": 1}})
    assert not _detail(client, tag)["assessment"]["freshness"]["stale"]


def test_breaker_without_sf6_is_not_stale_for_lacking_it(by_tag):
    rec = by_tag["RDR-CB-33-01"]
    assert not any(r["param"] == "sf6_pressure_pct" for r in rec["readings"])
    assert not rec["assessment"]["freshness"]["stale"]


# --- carried-forward gas results keep their own test date --------------------
def test_gas_findings_are_dated_when_measured(client):
    # RDR-TX-02's acetylene was last measured 2026-08-19; entering only H₂ must not re-date it.
    _add(client, "RDR-TX-02", "readings", {"date": DAY, "values": {"h2": 10}})
    d = _detail(client, "RDR-TX-02")
    assert _factor(d, "dga")["date"] == "2026-08-19"
    assert "C₂H₂ 38 ppm (Condition 4, tested 2026-08-19)" in _factor(d, "dga")["detail"]
    assert _factor(d, "dga_trend")["date"] == "2026-08-19"


def test_all_clear_gas_result_is_dated_by_its_oldest_gas():
    from app.scoring import assess

    old, new = date(2025, 3, 1), date(2026, 6, 1)
    readings = good_oil(old) + [{"date": new, "param": "h2", "value": 25}]
    factors = assess(make_transformer(), readings, [], [], date(2026, 11, 28))["factors"]
    assert next(f for f in factors if f["key"] == "dga")["date"] == old.isoformat()


# --- the health history does not rescan every reading at every date ----------
def test_history_matches_full_reassessment_without_rescanning(client, monkeypatch):
    from app import config as C, main
    from app.scoring import assess

    tag = "RDR-TX-02"
    for day, values in [("2026-10-01", {"h2": 500}), ("2026-10-01", {"h2": 50}),
                        ("2026-10-15", {"c2h2": 60}), ("2026-11-01", {"furan_2fal_ppm": 3.0})]:
        _add(client, tag, "readings", {"date": day, "values": values})
    aid = _id(client, tag)

    sizes = []

    def counting(asset, readings, *args, **kwargs):
        sizes.append(len(readings))
        return assess(asset, readings, *args, **kwargs)

    monkeypatch.setattr(main, "assess", counting)
    history = client.get(f"/api/assets/{aid}").json()["history"]

    with db.session() as conn:
        rec = db.load_records(conn, aid)[0]
    for point in history:
        full = assess(rec["asset"], rec["readings"], rec["inspections"], rec["maintenance"],
                      date.fromisoformat(point["date"]))
        assert (point["health_score"], point["naive_average_health"]) == (
            full["health_score"], full["naive_average_health"]), point["date"]
    # The first call is today's assessment; the rest build the history.
    assert max(sizes[1:]) <= 2 * len(C.TYPE_PARAMETERS["POWER_TRANSFORMER"])


# --- saving the same record twice stores it once ------------------------------
INSPECTION = {"date": DAY, "score": 4, "notes": "Rust on linkage"}
REPAIR = {"date": DAY, "kind": "CORRECTIVE", "description": "Trip coil replaced", "cost_inr": 12000}


def _post(client, tag, kind, body):
    return client.post(f"/api/assets/{_id(client, tag)}/{kind}", json=body)


@pytest.mark.parametrize("kind,body", [
    ("readings", {"date": DAY, "values": {"contact_resistance_pct": 130}}),
    ("inspections", INSPECTION),
    ("maintenance", REPAIR),
])
def test_identical_record_is_refused(client, kind, body):
    tag = "KCH-CB-11-01"
    assert _post(client, tag, kind, body).status_code == 201
    before = _detail(client, tag)
    r = _post(client, tag, kind, body)
    assert r.status_code == 409 and "already saved" in r.json()["detail"]
    assert _detail(client, tag) == before


def test_correcting_back_to_an_earlier_value_is_not_a_duplicate(client):
    tag = "RDR-CB-33-01"
    for value in (105, 1050, 105):
        _add(client, tag, "readings", {"date": DAY, "values": {"contact_resistance_pct": value}})
    for score in (2, 5, 2):
        _add(client, tag, "inspections", {"date": DAY, "score": score, "notes": ""})
    d = _detail(client, tag)
    assert d["assessment"]["health_score"] < 6 and _factor(d, "inspection")["value"] == 2


def test_only_changed_values_are_stored(client):
    tag = "KCH-CB-11-01"
    _add(client, tag, "readings", {"date": DAY, "values": {"operations_pct": 40}})
    _add(client, tag, "readings", {"date": DAY, "values": {"operations_pct": 40, "contact_resistance_pct": 110}})
    with db.session() as conn:
        n = conn.execute("SELECT COUNT(*) FROM condition_reading WHERE asset_id=? AND date=?",
                         (_id(client, tag), DAY)).fetchone()[0]
    assert n == 2


def test_simultaneous_identical_saves_store_one(client):
    aid = _id(client, "KCH-CB-11-01")
    with ThreadPoolExecutor(16) as pool:
        codes = list(pool.map(lambda _: client.post(f"/api/assets/{aid}/maintenance", json=REPAIR).status_code,
                              range(32)))
    assert sorted(codes) == [201] + [409] * 31


# --- the health history has one point per date ---------------------------------
def test_history_has_no_duplicate_today(client):
    _add(client, "RDR-TX-02", "readings", {"date": "2026-11-28", "values": {"h2": 20}})   # "today" in tests
    dates = [h["date"] for h in _detail(client, "RDR-TX-02")["history"]]
    assert dates[-1] == "2026-11-28" and len(dates) == len(set(dates))


# --- a page being read does not block a save -----------------------------------
def test_save_succeeds_while_another_connection_is_reading(client):
    reader = sqlite3.connect(db.DB_PATH, isolation_level=None)
    try:
        reader.execute("BEGIN")
        reader.execute("SELECT * FROM asset").fetchone()      # holds a read transaction open
        started = time.monotonic()
        assert _post(client, "KCH-CB-11-01", "inspections", INSPECTION).status_code == 201
        assert time.monotonic() - started < 3
    finally:
        reader.close()
