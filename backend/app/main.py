"""FastAPI application: inventory, assessment, history and planning endpoints."""
from __future__ import annotations

import logging
import math
import os
from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

from . import auth
from . import config as C
from . import db, seed
from .planner import build_candidates, build_plan
from .scoring import assess, explain, latest_by_param, recent_readings

@asynccontextmanager
async def lifespan(_app: FastAPI):
    with db.session() as conn:
        db.init_schema(conn)
        if conn.execute("SELECT COUNT(*) FROM asset").fetchone()[0] == 0:
            seed.seed(conn)
    if auth.PASSWORD_GENERATED:
        logging.getLogger("uvicorn.error").warning(
            "PLANNER_PASSWORD is not set. Sign in with this one-time password: %s", auth.PASSWORD)
    yield


app = FastAPI(title="Substation Asset Inventory Planner", version="1.0.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=auth.DEV_ORIGINS, allow_methods=["*"], allow_headers=["*"])
app.include_router(auth.router)   # sign in / out: the only API routes open to everyone

# Every data route goes on this router, which requires a signed-in session.
api = APIRouter(prefix="/api", dependencies=[Depends(auth.require_login)])


@app.exception_handler(RequestValidationError)
async def invalid_request(_request: Request, exc: RequestValidationError):
    # FastAPI's default response echoes the rejected input. NaN and Infinity
    # can't be written as JSON, so echoing them would turn a 422 into a 500.
    return JSONResponse(status_code=422, content={"detail": [
        {"loc": list(e["loc"]), "msg": e["msg"], "type": e["type"]} for e in exc.errors()]})


def as_of() -> date:
    """Assessment date. Override with PLANNER_AS_OF=YYYY-MM-DD for repeatable demos."""
    v = os.environ.get("PLANNER_AS_OF")
    return date.fromisoformat(v) if v else date.today()


def _assessed(records: list[dict], when: date) -> list[dict]:
    for r in records:
        r["assessment"] = assess(r["asset"], r["readings"], r["inspections"], r["maintenance"], when)
    return records


def _row(r: dict) -> dict:
    a, s = r["asset"], r["assessment"]
    return {
        "id": a["id"], "tag": a["tag"], "name": a["name"], "type": a["type"],
        "type_label": C.ASSET_TYPES[a["type"]]["label"], "substation": a["substation_name"],
        "substation_code": a["substation_code"], "make": a["make"], "install_year": a["install_year"],
        "age_years": s["age_years"], "expected_life_years": s["expected_life_years"],
        "health_score": s["health_score"], "band": s["band"], "pof": s["pof"],
        "cof_total": s["cof"]["total"], "risk_inr": s["risk_inr"], "collar_applied": s["collar_applied"],
        "stale": s["freshness"]["stale"], "last_test": s["freshness"]["last_test"],
        "top_issue": next((f["label"] for f in s["factors"] if f["factor"] > 1), None),
        "maintenance_count": len(r["maintenance"]),
        "corrective_count": sum(1 for m in r["maintenance"] if m["kind"] == "CORRECTIVE"),
    }


def _load_one(asset_id: int) -> dict:
    with db.session() as conn:
        recs = db.load_records(conn, asset_id)
    if not recs:
        raise HTTPException(404, f"Asset {asset_id} not found")
    return recs[0]


# ---------------------------------------------------------------------------
# Read endpoints
# ---------------------------------------------------------------------------
@api.get("/meta")
def meta():
    return {
        "as_of": as_of().isoformat(),
        "asset_types": {k: {"label": v["label"], "expected_life": v["expected_life"],
                            "parameters": [{"key": p, "unit": C.PARAMETER_UNITS[p]} for p in C.TYPE_PARAMETERS[k]],
                            "actions": [a["label"] for a in C.ACTIONS.get(k, [])] + ["Replace"]}
                        for k, v in C.ASSET_TYPES.items()},
        "health_bands": [{"code": c, "upper": u, "meaning": m} for u, c, m in C.HEALTH_BANDS],
        "dga_limits": C.DGA_LIMITS,
        "assumptions": {
            "value_of_lost_load_inr_per_kwh": C.VALUE_OF_LOST_LOAD_INR_PER_KWH,
            "avg_load_kw_per_customer": C.AVG_LOAD_KW_PER_CUSTOMER,
            "emergency_replacement_premium": C.EMERGENCY_REPLACEMENT_PREMIUM,
            "oil_cleanup_inr_per_litre": C.OIL_CLEANUP_INR_PER_LITRE,
            "c_value": C.C_VALUE, "intervene_above_h": C.INTERVENE_ABOVE_H,
            "target_h_after": C.TARGET_H_AFTER, "mandatory_above_h": C.MANDATORY_ABOVE_H,
            "mandatory_collar": C.MANDATORY_COLLAR, "default_budget_inr": C.DEFAULT_ANNUAL_BUDGET_INR,
        },
    }


@api.get("/substations")
def substations():
    with db.session() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM substation ORDER BY code")]


@api.get("/assets")
def list_assets(substation: str | None = None, type: str | None = None, band: str | None = None,
                q: str | None = None):
    with db.session() as conn:
        recs = _assessed(db.load_records(conn), as_of())
    rows = [_row(r) for r in recs]
    if substation:
        rows = [r for r in rows if r["substation_code"] == substation]
    if type:
        rows = [r for r in rows if r["type"] == type]
    if band:
        rows = [r for r in rows if r["band"] == band]
    if q:
        ql = q.lower()
        rows = [r for r in rows if ql in r["tag"].lower() or ql in r["name"].lower() or ql in (r["make"] or "").lower()]
    return sorted(rows, key=lambda r: -r["risk_inr"])


@api.get("/summary")
def summary():
    with db.session() as conn:
        recs = _assessed(db.load_records(conn), as_of())
    rows = [_row(r) for r in recs]
    bands = {b[1]: 0 for b in C.HEALTH_BANDS}
    for r in rows:
        bands[r["band"]] += 1
    by_type = {}
    for r in rows:
        t = by_type.setdefault(r["type_label"], {"count": 0, "risk_inr": 0})
        t["count"] += 1
        t["risk_inr"] += r["risk_inr"]
    return {"as_of": as_of().isoformat(), "asset_count": len(rows),
            "total_risk_inr": sum(r["risk_inr"] for r in rows),
            "total_replacement_value_inr": sum(r["asset"]["replacement_cost_inr"] for r in recs),
            "bands": bands, "by_type": by_type, "stale_count": sum(r["stale"] for r in rows),
            "top_risks": sorted(rows, key=lambda r: -r["risk_inr"])[:5]}


@api.get("/assets/{asset_id}")
def asset_detail(asset_id: int):
    rec = _load_one(asset_id)
    when = as_of()
    a = assess(rec["asset"], rec["readings"], rec["inspections"], rec["maintenance"], when)
    rec["assessment"] = a

    # Health history: re-run the assessment at every date new evidence arrived.
    dates = sorted({r["date"] for r in rec["readings"]} | {i["date"] for i in rec["inspections"]}
                   | {m["date"] for m in rec["maintenance"] if m["kind"] == "CORRECTIVE"})
    history = []
    for d, readings in recent_readings(rec["readings"], dates):
        if d >= when or d.year < rec["asset"]["install_year"]:   # `when` is added below
            continue
        h = assess(rec["asset"], readings, rec["inspections"], rec["maintenance"], d)
        history.append({"date": d.isoformat(), "health_score": h["health_score"], "band": h["band"],
                        "naive_average_health": h["naive_average_health"], "pof": h["pof"]})
    history.append({"date": when.isoformat(), "health_score": a["health_score"], "band": a["band"],
                    "naive_average_health": a["naive_average_health"], "pof": a["pof"]})

    cands, watch = build_candidates([rec], when, 0, set())
    recommendation = cands[0] if cands else (
        {"action": "MONITOR", "action_label": "Monitor: no intervention needed", **watch[0]} if watch else
        {"action": "ROUTINE", "action_label": "Routine maintenance only", "reasons": explain(rec["asset"], a)})

    # Oldest first for the trend chart; superseded same-day entries are left out.
    readings_by_param = {
        param: [{"date": r["date"].isoformat(), "value": r["value"]} for r in reversed(rows)]
        for param, rows in latest_by_param(rec["readings"], date.max).items()}
    asset = dict(rec["asset"])
    return {
        "asset": {**asset, "type_label": C.ASSET_TYPES[asset["type"]]["label"]},
        "assessment": a,
        "reasons": explain(rec["asset"], a),
        "recommendation": recommendation,
        "history": history,
        "parameters": [{"key": p, "unit": C.PARAMETER_UNITS[p]} for p in C.TYPE_PARAMETERS[asset["type"]]],
        "readings": readings_by_param,
        "inspections": [{**i, "date": i["date"].isoformat()} for i in reversed(rec["inspections"])],
        "maintenance": [{**m, "date": m["date"].isoformat()} for m in reversed(rec["maintenance"])],
    }


@api.get("/plan")
def plan(budget: float = Query(C.DEFAULT_ANNUAL_BUDGET_INR, gt=0, le=1e10),
         years: int = Query(C.DEFAULT_PLAN_YEARS, ge=1, le=10)):
    with db.session() as conn:
        recs = _assessed(db.load_records(conn), as_of())
    return build_plan(recs, as_of(), annual_budget=budget, years=years)


# ---------------------------------------------------------------------------
# Write endpoints (field data entry)
# ---------------------------------------------------------------------------
class ReadingIn(BaseModel):
    date: date
    values: dict[str, float] = Field(..., min_length=1)

    @field_validator("values")
    @classmethod
    def non_negative(cls, v):
        for k, x in v.items():
            if not math.isfinite(x):
                raise ValueError(f"{k} must be a finite number")
            if x < 0:
                raise ValueError(f"{k} must be ≥ 0")
        return v


class InspectionIn(BaseModel):
    date: date
    score: int = Field(..., ge=1, le=5)
    notes: str = Field("", max_length=500)


class MaintenanceIn(BaseModel):
    date: date
    kind: Literal["PREVENTIVE", "CORRECTIVE"]
    description: str = Field(..., min_length=3, max_length=500)
    cost_inr: float = Field(0, ge=0, le=C.MAX_COST_INR, allow_inf_nan=False)


def _check_date(d: date, rec: dict) -> None:
    if d > as_of():
        raise HTTPException(422, "Date cannot be in the future")
    if d.year < rec["asset"]["install_year"]:
        raise HTTPException(422, "Date is before the asset was installed")


def _already_saved() -> HTTPException:
    # Usually a second click on Save. A value that differs from the latest one for
    # that date is a correction, not a duplicate, and is stored.
    return HTTPException(409, "This record is already saved. Change something to add another.")


def _before_after(asset_id: int, before: dict) -> dict:
    rec = _load_one(asset_id)
    after = assess(rec["asset"], rec["readings"], rec["inspections"], rec["maintenance"], as_of())
    return {"before": {k: before[k] for k in ("health_score", "band", "pof", "risk_inr")},
            "after": {k: after[k] for k in ("health_score", "band", "pof", "risk_inr")},
            "reasons": explain(rec["asset"], after)}


@api.post("/assets/{asset_id}/readings", status_code=201)
def add_readings(asset_id: int, body: ReadingIn):
    rec = _load_one(asset_id)
    _check_date(body.date, rec)
    allowed = set(C.TYPE_PARAMETERS[rec["asset"]["type"]])
    bad = set(body.values) - allowed
    if bad:
        raise HTTPException(422, f"Not valid for this asset type: {', '.join(sorted(bad))}")
    too_high = [f"{k} must be ≤ {C.PARAMETER_MAX[k]:g} {C.PARAMETER_UNITS[k]}"
                for k, x in body.values.items() if x > C.PARAMETER_MAX[k]]
    if too_high:
        raise HTTPException(422, "; ".join(too_high))
    before = assess(rec["asset"], rec["readings"], rec["inspections"], rec["maintenance"], as_of())
    day = body.date.isoformat()
    with db.session() as conn:
        db.begin_write(conn)
        current = {r["param"]: r["value"] for r in conn.execute(
            "SELECT param, value FROM condition_reading WHERE asset_id = ? AND date = ? ORDER BY id",
            (asset_id, day))}
        changed = [(asset_id, day, k, v) for k, v in body.values.items() if current.get(k) != v]
        if not changed:
            raise _already_saved()
        conn.executemany("INSERT INTO condition_reading (asset_id, date, param, value) VALUES (?,?,?,?)", changed)
    return _before_after(asset_id, before)


@api.post("/assets/{asset_id}/inspections", status_code=201)
def add_inspection(asset_id: int, body: InspectionIn):
    rec = _load_one(asset_id)
    _check_date(body.date, rec)
    before = assess(rec["asset"], rec["readings"], rec["inspections"], rec["maintenance"], as_of())
    with db.session() as conn:
        db.begin_write(conn)
        latest = conn.execute("SELECT score, notes FROM inspection WHERE asset_id = ? AND date = ? "
                              "ORDER BY id DESC LIMIT 1", (asset_id, body.date.isoformat())).fetchone()
        if latest and (latest["score"], latest["notes"] or "") == (body.score, body.notes):
            raise _already_saved()
        conn.execute("INSERT INTO inspection (asset_id, date, score, notes) VALUES (?,?,?,?)",
                     (asset_id, body.date.isoformat(), body.score, body.notes))
    return _before_after(asset_id, before)


@api.post("/assets/{asset_id}/maintenance", status_code=201)
def add_maintenance(asset_id: int, body: MaintenanceIn):
    rec = _load_one(asset_id)
    _check_date(body.date, rec)
    before = assess(rec["asset"], rec["readings"], rec["inspections"], rec["maintenance"], as_of())
    with db.session() as conn:
        db.begin_write(conn)
        if conn.execute("SELECT 1 FROM maintenance_event WHERE asset_id = ? AND date = ? AND kind = ? "
                        "AND description = ? AND cost_inr = ?",
                        (asset_id, body.date.isoformat(), body.kind, body.description, body.cost_inr)).fetchone():
            raise _already_saved()
        conn.execute("INSERT INTO maintenance_event (asset_id, date, kind, description, cost_inr) VALUES (?,?,?,?,?)",
                     (asset_id, body.date.isoformat(), body.kind, body.description, body.cost_inr))
    return _before_after(asset_id, before)


@api.post("/reset")
def reset():
    """Restore the demo data set."""
    with db.session() as conn:
        seed.seed(conn)
    return {"ok": True}


app.include_router(api)   # must come before the catch-all route below


# ---------------------------------------------------------------------------
# Serve the built React app (frontend/dist) so one command runs everything.
# ---------------------------------------------------------------------------
DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if DIST.exists():
    app.mount("/static", StaticFiles(directory=DIST / "static"), name="static")
    # Only files that really are in dist can be served. The request path is looked
    # up here and never turned into a filesystem path, so it can't escape.
    PUBLIC_FILES = {p.relative_to(DIST).as_posix(): p for p in DIST.rglob("*") if p.is_file()}

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        return FileResponse(PUBLIC_FILES.get(path, DIST / "index.html"))
