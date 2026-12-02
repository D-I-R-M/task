import pytest
from fastapi.testclient import TestClient

from app.main import app

from .conftest import PASSWORD


@pytest.fixture()
def client(records):          # `records` fixture seeds the DB first
    with TestClient(app) as c:
        assert c.post("/api/login", json={"password": PASSWORD}).status_code == 200
        c.post("/api/reset")
        yield c


def _id(client, tag):
    return next(a["id"] for a in client.get("/api/assets", params={"q": tag}).json() if a["tag"] == tag)


def test_inventory_sorted_by_risk(client):
    rows = client.get("/api/assets").json()
    assert len(rows) > 50
    risks = [r["risk_inr"] for r in rows]
    assert risks == sorted(risks, reverse=True)


def test_filters(client):
    rows = client.get("/api/assets", params={"substation": "PNT", "type": "POWER_TRANSFORMER"}).json()
    assert [r["tag"] for r in rows] == ["PNT-TX-01"]


def test_asset_detail_has_history_and_reasons(client):
    d = client.get(f"/api/assets/{_id(client, 'RDR-TX-02')}").json()
    assert d["assessment"]["band"] in ("HI4", "HI5")
    assert d["history"][0]["health_score"] < d["history"][-1]["health_score"]
    assert d["recommendation"]["action"] == "INTERNAL_REPAIR"
    assert any("C₂H₂" in r for r in d["reasons"])


def test_new_reading_changes_health_end_to_end(client):
    aid = _id(client, "RDR-TX-01")
    before_rank = [r["tag"] for r in client.get("/api/assets").json()].index("RDR-TX-01")
    r = client.post(f"/api/assets/{aid}/readings",
                    json={"date": "2026-11-20", "values": {"c2h2": 45, "h2": 900}})
    assert r.status_code == 201
    body = r.json()
    assert body["after"]["health_score"] > body["before"]["health_score"]
    assert body["after"]["band"] in ("HI4", "HI5")
    after_rank = [r["tag"] for r in client.get("/api/assets").json()].index("RDR-TX-01")
    assert after_rank < before_rank
    plan_tags = [i["tag"] for i in client.get("/api/plan").json()["years"][0]["items"]]
    assert "RDR-TX-01" in plan_tags


def test_reading_validation(client):
    aid = _id(client, "RDR-TX-01")
    assert client.post(f"/api/assets/{aid}/readings",
                       json={"date": "2026-11-20", "values": {"capacity_pct": 50}}).status_code == 422
    assert client.post(f"/api/assets/{aid}/readings",
                       json={"date": "2030-01-01", "values": {"h2": 10}}).status_code == 422
    assert client.post(f"/api/assets/{aid}/readings",
                       json={"date": "2026-11-20", "values": {"h2": -5}}).status_code == 422


def test_maintenance_and_inspection_entry(client):
    aid = _id(client, "KCH-CB-11-01")
    r = client.post(f"/api/assets/{aid}/maintenance", json={
        "date": "2026-10-01", "kind": "CORRECTIVE", "description": "Trip coil replaced", "cost_inr": 12000})
    assert r.status_code == 201
    r = client.post(f"/api/assets/{aid}/inspections", json={"date": "2026-10-02", "score": 4, "notes": "Rust"})
    assert r.status_code == 201
    assert r.json()["after"]["health_score"] >= r.json()["before"]["health_score"]
    assert client.post(f"/api/assets/{aid}/inspections",
                       json={"date": "2026-10-02", "score": 9}).status_code == 422


def test_plan_budget_param(client):
    p = client.get("/api/plan", params={"budget": 5_000_000, "years": 2}).json()
    assert len(p["years"]) == 2
    assert client.get("/api/plan", params={"budget": -1}).status_code == 422


def test_unknown_asset_404(client):
    assert client.get("/api/assets/99999").status_code == 404
