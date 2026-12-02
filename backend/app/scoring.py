"""
Condition-based risk scoring, following the structure of Ofgem's CNAIM:

    age  ──► initial health (H0)
    condition tests ──► factors, collars ──► MMI combination
    current health  H = clamp(H0 × combined factor, collar … 10)
    probability of failure  PoF = K·(1 + CH + (CH)²/2! + (CH)³/3!)
    consequence of failure  CoF = financial + network + safety + environmental
    risk = PoF × CoF   (expected ₹ loss per year)

All functions here are pure: they take plain dicts and return plain dicts,
so they are easy to unit-test and to reason about in a review.
"""
from __future__ import annotations

import math
from collections import defaultdict
from datetime import date
from statistics import mean
from typing import Iterable

from . import config as C


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------
def health_band(h: float) -> dict:
    for limit, code, meaning in C.HEALTH_BANDS:
        if h <= limit + 1e-9:
            return {"code": code, "meaning": meaning}
    return {"code": "HI5", "meaning": C.HEALTH_BANDS[-1][2]}


def years_between(d0: date, d1: date) -> float:
    return (d1 - d0).days / 365.25


def asset_age(install_year: int, as_of: date) -> float:
    # Assume mid-year commissioning when only the year is known.
    return max(0.0, years_between(date(install_year, 7, 1), as_of))


def inr(amount: float) -> str:
    """Indian-style money formatting used in explanation strings."""
    if amount >= 1e7:
        return f"₹{amount / 1e7:.2f} Cr"
    if amount >= 1e5:
        return f"₹{amount / 1e5:.1f} L"
    return f"₹{amount:,.0f}"


def pick_band(value: float, direction: str, bands: list) -> tuple:
    if direction == "higher_is_worse":
        for limit, factor, collar, label in bands:
            if value <= limit:
                return factor, collar, label
        return bands[-1][1:]
    for limit, factor, collar, label in bands:        # lower_is_worse
        if value >= limit:
            return factor, collar, label
    return bands[-1][1:]


def mmi(factors: list[float]) -> float:
    """CNAIM 'Maximum and Multiple Increment' combination.

    If anything is bad (>1): start from the worst factor and add a fraction of
    the next worst increments. A single bad result can never be averaged away.
    If everything is good (<=1): start from the best and let the next best
    reduce it slightly (more good evidence -> more confidence).
    """
    if not factors:
        return 1.0
    if any(f > 1 for f in factors):
        ordered = sorted(factors, reverse=True)
        increments = [f - 1 for f in ordered[1:] if f > 1]
        extra = sum(increments[: C.MMI_MAX_COMBINED - 1])
        return ordered[0] + extra / C.MMI_FACTOR_DIVIDER_1
    ordered = sorted(factors)
    if len(ordered) == 1:
        return ordered[0]
    return ordered[0] + (ordered[1] - 1) / C.MMI_FACTOR_DIVIDER_2


def pof_from_health(h: float, k: float) -> float:
    ch = C.C_VALUE * h
    return k * (1 + ch + ch ** 2 / 2 + ch ** 3 / 6)


def expected_life(asset: dict) -> tuple[float, float, float]:
    t = C.ASSET_TYPES[asset["type"]]
    duty = 1.0
    util = asset.get("utilisation_pct")
    if asset["type"] == "POWER_TRANSFORMER" and util is not None:
        for limit, f in C.TRANSFORMER_DUTY_FACTOR:
            if util <= limit:
                duty = f
                break
    location = C.LOCATION_FACTOR.get(asset.get("environment") or "normal", 1.0)
    return t["expected_life"] / (duty * location), duty, location


def initial_ageing_rate(life: float) -> float:
    return math.log(C.H_AT_EXPECTED_LIFE / C.H_NEW) / life


# ---------------------------------------------------------------------------
# Condition inputs -> factors
# ---------------------------------------------------------------------------
def _entry_order(row: dict) -> int:
    return row.get("id", 0)  # database ids rise with each entry


def latest_by_param(readings: Iterable[dict], as_of: date) -> dict[str, list[dict]]:
    """param -> one reading per date up to as_of, newest date first.

    A later entry for the same parameter and date replaces the earlier one:
    that is how a typing mistake is corrected.
    """
    by = defaultdict(dict)
    for r in readings:
        if r["date"] <= as_of:
            kept = by[r["param"]].get(r["date"])
            if kept is None or _entry_order(r) >= _entry_order(kept):
                by[r["param"]][r["date"]] = r
    return {param: [rows[d] for d in sorted(rows, reverse=True)] for param, rows in by.items()}


def recent_readings(readings: Iterable[dict], dates: Iterable[date]):
    """Yield (date, readings) for ascending `dates`, keeping only what `assess` needs.

    An assessment looks at no more than the latest two results of each
    parameter (value and trend), so a history can carry those forward instead
    of rescanning every reading at every date.
    """
    pending = sorted((r for rows in latest_by_param(readings, date.max).values() for r in rows),
                     key=lambda r: r["date"])
    recent: dict[str, list[dict]] = {}
    i = 0
    for d in dates:
        while i < len(pending) and pending[i]["date"] <= d:
            r = pending[i]
            recent[r["param"]] = recent.get(r["param"], [])[-1:] + [r]
            i += 1
        yield d, [r for rows in recent.values() for r in rows]


def _factor(key, group, label, factor, collar, detail, source, value=None, unit=None, on=None):
    return {"key": key, "group": group, "label": label, "factor": round(factor, 3),
            "collar": collar, "detail": detail, "source": source,
            "value": value, "unit": unit, "date": on.isoformat() if on else None}


DGA_GASES = ("h2", "ch4", "c2h2", "c2h4", "c2h6", "co")


def _dga_evidence_date(gases: dict, dates: dict) -> date:
    """How old the overall gas verdict is: the oldest result among those that set it."""
    each = {g: dga_condition({g: gases[g]})[0] for g in dates}
    worst, _ = dga_condition(gases)
    setting = [dates[g] for g, cond in each.items() if cond == worst]
    # With no single gas at the worst level, the total (TDCG) set it: every gas counts.
    return min(setting or dates.values())


def _dga_values(by_param: dict) -> tuple[dict, dict, dict]:
    """Latest and previous result of each gas, and the date of the previous one.

    Each gas is followed on its own, so entering only some gases never erases
    what is known about the others. A gas measured once has previous = latest.
    """
    latest, previous, previous_dates = {}, {}, {}
    for gas in DGA_GASES:
        rows = by_param.get(gas)
        if not rows:
            continue
        before = rows[1] if len(rows) > 1 else rows[0]
        latest[gas], previous[gas] = rows[0]["value"], before["value"]
        if len(rows) > 1:
            previous_dates[gas] = before["date"]
    for gases in (latest, previous):
        gases["tdcg"] = sum(gases.get(g, 0) for g in DGA_GASES)
    return latest, previous, previous_dates


def dga_condition(gases: dict, dates: dict | None = None) -> tuple[int, list[str]]:
    """IEEE C57.104-2008 Table 1: overall condition = worst individual condition.

    `dates` (gas -> test date) marks results older than the newest gas test.
    """
    worst, notes = 1, []
    newest = max(dates.values()) if dates else None
    for gas, limits in C.DGA_LIMITS.items():
        if gas not in gases:
            continue
        v = gases[gas]
        cond = 1 if v <= limits[0] else 2 if v <= limits[1] else 3 if v <= limits[2] else 4
        if cond > 1:
            on = dates.get(gas) if dates else None
            tested = f", tested {on.isoformat()}" if on and on < newest else ""
            notes.append(f"{C.DGA_GAS_LABELS[gas]} {v:g} ppm (Condition {cond}{tested})")
        worst = max(worst, cond)
    return worst, notes


def furan_to_dp(fal_ppm: float) -> float:
    """Chendong (1991) correlation between 2-FAL in oil and paper DP."""
    fal = max(fal_ppm, 0.01)
    return (1.51 - math.log10(fal)) / 0.0035


def condition_factors(asset: dict, readings: list[dict], inspections: list[dict],
                      maintenance: list[dict], as_of: date, exclude: set[str] = frozenset()) -> list[dict]:
    t = asset["type"]
    by = latest_by_param(readings, as_of)
    out: list[dict] = []

    if t == "POWER_TRANSFORMER":
        gases, previous, previous_dates = _dga_values(by)
        gas_dates = {g: by[g][0]["date"] for g in DGA_GASES if by.get(g)}
        if gas_dates and "dga" not in exclude:
            cond, notes = dga_condition(gases, gas_dates)
            f, collar = C.DGA_CONDITION_EFFECT[cond]
            detail = "; ".join(notes) if notes else "All gases within Condition 1"
            out.append(_factor("dga", "Dissolved gas", f"DGA Condition {cond}", f, collar, detail,
                               "IEEE C57.104-2008 Table 1", value=round(gases["tdcg"]), unit="ppm TDCG",
                               on=_dga_evidence_date(gases, gas_dates)))
        if previous_dates and "dga_trend" not in exclude:
            dc2h2 = gases.get("c2h2", 0) - previous.get("c2h2", 0)
            rise = (gases["tdcg"] - previous["tdcg"]) / max(previous["tdcg"], 1) * 100
            # A % rise only matters once gas levels are significant: below the
            # Condition 1 TDCG limit it is mostly sampling/lab noise.
            if gases["tdcg"] <= C.DGA_LIMITS["tdcg"][0]:
                rise = 0.0
            if dc2h2 >= C.DGA_TREND_C2H2_DELTA_PPM or rise >= C.DGA_TREND_TDCG_RISE_PCT:
                f, collar = C.DGA_TREND_EFFECT
                bits, measured = [], []  # measured: dates of the results showing the rise
                if dc2h2 >= C.DGA_TREND_C2H2_DELTA_PPM:
                    measured.append(gas_dates["c2h2"])
                    bits.append(f"C₂H₂ +{dc2h2:g} ppm since {previous_dates['c2h2'].isoformat()}")
                if rise >= C.DGA_TREND_TDCG_RISE_PCT:
                    # Date the comparison from the gases that actually went up.
                    risen = [g for g in previous_dates if gases[g] > previous[g]]
                    since = max(previous_dates[g] for g in risen)
                    measured += [gas_dates[g] for g in risen]
                    bits.append(f"TDCG +{rise:.0f} % since {since.isoformat()}")
                out.append(_factor("dga_trend", "Dissolved gas", "Active gassing", f, collar,
                                   "; ".join(bits), "Rate-of-change check (IEEE C57.104-2019 approach)",
                                   on=max(measured)))
        bands = C.OIL_BANDS_HV if (asset.get("voltage_kv") or 0) >= 72.5 else C.OIL_BANDS_MV
        for param, (direction, b) in list(bands.items()) + [("acidity_mgkoh", C.ACIDITY_BANDS)]:
            if param in exclude or not by.get(param):
                continue
            r = by[param][0]
            f, collar, label = pick_band(r["value"], direction, b)
            out.append(_factor(param, "Oil quality", label, f, collar, f"{r['value']:g} {C.PARAMETER_UNITS[param]}",
                               "IEC 60422 categories (approx.)", value=r["value"], unit=C.PARAMETER_UNITS[param], on=r["date"]))
        if by.get("furan_2fal_ppm") and "furan_2fal_ppm" not in exclude:
            r = by["furan_2fal_ppm"][0]
            dp = furan_to_dp(r["value"])
            f, collar, label = pick_band(dp, "lower_is_worse", C.FURAN_DP_BANDS)
            out.append(_factor("furan_2fal_ppm", "Paper insulation", label, f, collar,
                               f"2-FAL {r['value']:g} ppm → est. DP {dp:.0f}",
                               "Chendong DP correlation", value=round(dp), unit="DP", on=r["date"]))
    else:
        for param in C.TYPE_PARAMETERS[t]:
            if param in exclude or not by.get(param):
                continue
            r = by[param][0]
            direction, b = C.CONDITION_BANDS[param]
            f, collar, label = pick_band(r["value"], direction, b)
            out.append(_factor(param, "Measured condition", label, f, collar,
                               f"{r['value']:g} {C.PARAMETER_UNITS[param]}",
                               "See config.py for source", value=r["value"],
                               unit=C.PARAMETER_UNITS[param], on=r["date"]))
            # CT/PT: a rising tan δ is a classic precursor to explosive failure
            if param == "tan_delta_pct" and len(by[param]) >= 2:
                prev = by[param][1]
                if r["value"] - prev["value"] >= 0.2:
                    out.append(_factor("tan_delta_trend", "Measured condition", "tan δ rising quickly",
                                       1.3, 6.0, f"{prev['value']:g} % → {r['value']:g} % since {prev['date'].isoformat()}",
                                       "Trend check [ASSUMPTION]", on=r["date"]))

    if "inspection" not in exclude:
        past = [i for i in inspections if i["date"] <= as_of]
        if past:
            # Same date entered twice: the later entry is the correction.
            last = max(past, key=lambda i: (i["date"], _entry_order(i)))
            f, collar = C.INSPECTION_EFFECT[int(last["score"])]
            out.append(_factor("inspection", "Observed condition", f"Visual inspection score {last['score']}/5",
                               f, collar, last.get("notes") or "", "Field inspection",
                               value=last["score"], unit="/5", on=last["date"]))

    if "failure_history" not in exclude:
        window_start = date(as_of.year - C.FAILURE_HISTORY_WINDOW_YEARS, as_of.month, min(as_of.day, 28))
        n = sum(1 for m in maintenance if m["kind"] == "CORRECTIVE" and window_start <= m["date"] <= as_of)
        for limit, f in C.FAILURE_HISTORY_EFFECT:
            if n <= limit:
                break
        if n > 0:
            out.append(_factor("failure_history", "Reliability", f"{n} unplanned repair(s) in {C.FAILURE_HISTORY_WINDOW_YEARS} y",
                               f, None, "From maintenance history", "Maintenance records", value=n, on=None))
    return out


# ---------------------------------------------------------------------------
# Consequence of failure
# ---------------------------------------------------------------------------
def consequence(asset: dict) -> dict:
    t = C.ASSET_TYPES[asset["type"]]
    financial = asset["replacement_cost_inr"] * (1 + C.EMERGENCY_REPLACEMENT_PREMIUM)
    hours = t["outage_hours_with_backup"] if asset.get("has_backup") else t["outage_hours_no_backup"]
    customers = asset.get("customers_affected") or 0
    network = customers * C.AVG_LOAD_KW_PER_CUSTOMER * hours * C.VALUE_OF_LOST_LOAD_INR_PER_KWH
    safety = t["safety_cost_inr"] * (C.NEAR_PUBLIC_SAFETY_MULTIPLIER if asset.get("near_public") else 1)
    env = (asset.get("oil_litres") or 0) * C.OIL_CLEANUP_INR_PER_LITRE * \
        (C.NEAR_WATER_ENV_MULTIPLIER if asset.get("near_water") else 1)
    total = financial + network + safety + env
    return {
        "financial": round(financial), "network": round(network),
        "safety": round(safety), "environmental": round(env), "total": round(total),
        "outage_hours": hours, "customers": customers,
        "notes": [
            f"Financial: replacement {inr(asset['replacement_cost_inr'])} + {int(C.EMERGENCY_REPLACEMENT_PREMIUM*100)} % emergency premium",
            f"Network: {customers:,} customers × {hours} h outage "
            f"({'N-1 backup available' if asset.get('has_backup') else 'no N-1 backup'}) × ₹{C.VALUE_OF_LOST_LOAD_INR_PER_KWH}/kWh",
            f"Safety: {'near public area ×2' if asset.get('near_public') else 'inside fenced yard'}",
            f"Environmental: {asset.get('oil_litres') or 0:,} L oil" + (" near water ×2" if asset.get("near_water") else ""),
        ],
    }


# ---------------------------------------------------------------------------
# Full assessment
# ---------------------------------------------------------------------------
def data_freshness(asset: dict, readings: list[dict], as_of: date) -> dict:
    t = C.ASSET_TYPES[asset["type"]]
    last_by_param = {param: rows[0]["date"] for param, rows in latest_by_param(readings, as_of).items()}
    if not last_by_param:
        return {"last_test": None, "stale": True, "note": "No test results on record"}
    last = max(last_by_param.values())
    limit = t["test_interval_years"] * C.STALE_DATA_MULTIPLIER
    # Every result has to be recent: one new value says nothing about the others.
    problems = []
    for param in C.TYPE_PARAMETERS[asset["type"]]:
        label, on = C.PARAMETER_LABELS[param], last_by_param.get(param)
        if on is None:
            if param not in C.OPTIONAL_PARAMETERS:
                problems.append(f"{label} never tested")
        elif years_between(on, as_of) > limit:
            problems.append(f"{label} last tested {on.isoformat()}")
    note = (f"Last test {last.isoformat()} ({years_between(last, as_of):.1f} y ago, "
            f"interval {t['test_interval_years']} y)")
    if problems:
        note += f"; {', '.join(problems)}: STALE, retest before deciding"
    return {"last_test": last.isoformat(), "stale": bool(problems), "note": note}


def assess(asset: dict, readings: list[dict], inspections: list[dict], maintenance: list[dict],
           as_of: date, exclude: set[str] = frozenset(), replaced: bool = False) -> dict:
    """Health, PoF, CoF and risk for one asset at `as_of`.

    exclude  – condition factors to treat as neutral (used to simulate repairs)
    replaced – simulate a brand-new asset (age 0, no condition history)
    """
    t = C.ASSET_TYPES[asset["type"]]
    age = 0.0 if replaced else asset_age(asset["install_year"], as_of)
    life, duty, location = expected_life(asset)
    b1 = initial_ageing_rate(life)
    h0 = min(C.H_AT_EXPECTED_LIFE, C.H_NEW * math.exp(b1 * age))

    factors = [] if replaced else condition_factors(asset, readings, inspections, maintenance, as_of, exclude)
    combined = mmi([f["factor"] for f in factors])
    collars = [f["collar"] for f in factors if f["collar"] is not None]
    collar = max(collars) if collars else C.H_MIN
    h_raw = h0 * combined
    h = min(C.H_MAX, max(C.H_MIN, h_raw, collar))
    collar_applied = collars and collar > h_raw
    binding = None
    if collar_applied:
        binding = max((f for f in factors if f["collar"] is not None), key=lambda f: f["collar"])

    # For comparison only: what a naive weighted/plain average would say.
    naive = min(C.H_MAX, max(C.H_MIN, h0 * (mean([f["factor"] for f in factors]) if factors else 1.0)))

    pof = pof_from_health(h, t["k"])
    cof = consequence(asset)
    band = health_band(h)
    return {
        "as_of": as_of.isoformat(),
        "age_years": round(age, 1),
        "expected_life_years": round(life, 1),
        "duty_factor": duty,
        "location_factor": location,
        "initial_ageing_rate": b1,
        "initial_health": round(h0, 2),
        "factors": sorted(factors, key=lambda f: f["factor"], reverse=True),
        "combined_factor": round(combined, 3),
        "collar": collar if collars else None,
        "collar_applied": bool(collar_applied),
        "binding_collar": binding,
        "health_score": round(h, 2),
        "naive_average_health": round(naive, 2),
        "band": band["code"],
        "band_meaning": band["meaning"],
        "pof": pof,
        "cof": cof,
        "risk_inr": round(pof * cof["total"]),
        "freshness": {"stale": False, "last_test": None, "note": "Simulated new asset"} if replaced
        else data_freshness(asset, readings, as_of),
    }


def project_health(h_now: float, age: float, b1: float, years: float) -> float:
    """CNAIM-style forecast: H(t) = H·exp(b2·t), with b2 capped at 2·b1."""
    if years <= 0:
        return h_now
    b2 = math.log(max(h_now, C.H_NEW) / C.H_NEW) / age if age > 0.5 else b1
    b2 = max(0.0, min(b2, C.FUTURE_AGEING_CAP_MULTIPLIER * b1))
    return min(C.H_MAX, h_now * math.exp(b2 * years))


def explain(asset: dict, a: dict) -> list[str]:
    """Plain-English reasons, most important first."""
    reasons = []
    if a["collar_applied"] and a["binding_collar"]:
        f = a["binding_collar"]
        reasons.append(f"{f['label']}: {f['detail']}. This result alone forces health ≥ {f['collar']} "
                       f"({health_band(f['collar'])['code']}), whatever the other tests say.")
    bad = [f for f in a["factors"] if f["factor"] > 1 and f is not a["binding_collar"]]
    for f in bad[:3]:
        reasons.append(f"{f['label']}" + (f": {f['detail']}" if f["detail"] else "") + f" (factor ×{f['factor']}).")
    if a["age_years"] >= a["expected_life_years"]:
        reasons.append(f"Age {a['age_years']:.0f} y is past its adjusted expected life of {a['expected_life_years']:.0f} y.")
    elif a["age_years"] >= 0.8 * a["expected_life_years"]:
        reasons.append(f"Age {a['age_years']:.0f} y is approaching its adjusted expected life of {a['expected_life_years']:.0f} y.")
    cof = a["cof"]
    if not asset.get("has_backup") and cof["customers"] > 0 and a["health_score"] > 4.0:
        reasons.append(f"Failure would interrupt {cof['customers']:,} customers for ~{cof['outage_hours']} h (no N-1 backup).")
    if a["freshness"]["stale"]:
        reasons.append(a["freshness"]["note"] + ".")
    if not reasons:
        reasons.append("No adverse condition findings; health follows normal ageing.")
    return reasons
