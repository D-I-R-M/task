"""
Budget-constrained, multi-year maintenance & replacement planner.

For every asset and every plan year:
  1. Project health forward (CNAIM ageing) for assets not yet treated.
  2. Pick the CHEAPEST intervention that brings health back to HI1/HI2.
     (Oil treatment before internal repair before replacement, etc.)
  3. Put each candidate in a tier:
       1 Mandatory   - HI5, or a critical test result (collar ≥ 7)
       2 Data gap    - test data too old to trust: retest before spending
       3 Risk-based  - ordered by benefit/cost = annual risk reduction / cost
  4. Fund tier by tier until the year's budget is used (greedy; a big item
     that doesn't fit is skipped so smaller ones can still be funded).
  5. Unfunded work rolls to next year, where its risk has grown.

Greedy benefit/cost is the usual approach in utility capex planning and is
explainable line by line. An exact knapsack optimiser would squeeze a few
percent more risk reduction out of the budget but is harder to explain to the
engineer who has to sign the plan off. See DESIGN_DECISIONS.md.
"""
from __future__ import annotations

from datetime import date

from . import config as C
from .scoring import (assess, explain, health_band, inr, pof_from_health,
                      project_health)

TIER_LABELS = {1: "Mandatory", 2: "Data gap", 3: "Risk-based"}


def _add_years(d: date, years: int) -> date:
    try:
        return d.replace(year=d.year + years)
    except ValueError:            # 29 Feb
        return d.replace(year=d.year + years, day=28)


def fy_label(as_of: date, year_index: int) -> str:
    """Indian financial year (Apr-Mar). Planning made after April targets next FY."""
    start = as_of.year + (1 if as_of.month >= 4 else 0) + year_index
    return f"FY {start}-{str(start + 1)[-2:]}"


def candidate_actions(asset_type: str) -> list[dict]:
    acts = sorted(C.ACTIONS.get(asset_type, []), key=lambda a: a["cost_fraction"])
    return acts + [C.REPLACE_ACTION]


def choose_action(rec: dict, as_of: date, h_before: float) -> tuple[dict, dict, list[str]]:
    """Return (action, assessment after action, notes on rejected cheaper options)."""
    asset = rec["asset"]
    rejected = []
    for act in candidate_actions(asset["type"]):
        if act["code"] == "REPLACE":
            after = assess(asset, [], [], [], as_of, replaced=True)
            return act, after, rejected
        after = assess(asset, rec["readings"], rec["inspections"], rec["maintenance"], as_of,
                       exclude=set(act["fixes"]))
        if after["health_score"] <= C.TARGET_H_AFTER and after["health_score"] < h_before:
            return act, after, rejected
        remaining = next((f for f in after["factors"] if f["factor"] > 1 or f["collar"]), None)
        why = (f"{remaining['label']} ({remaining['detail']})" if remaining
               else f"age-related health {after['initial_health']}")
        rejected.append(f"{act['label']} rejected: health would stay {after['health_score']} "
                        f"({after['band']}) because of {why}.")
    raise AssertionError("REPLACE is always available")


def build_candidates(records: list[dict], as_of: date, year_index: int,
                     treated: set[int]) -> tuple[list[dict], list[dict]]:
    """Candidate work items for plan year `year_index` (0-based)."""
    candidates, watch = [], []
    when = _add_years(as_of, year_index)
    for rec in records:
        asset = rec["asset"]
        if asset["id"] in treated:
            continue
        now = rec["assessment"]
        k = C.ASSET_TYPES[asset["type"]]["k"]
        h = project_health(now["health_score"], now["age_years"], now["initial_ageing_rate"], year_index)
        pof = pof_from_health(h, k)
        risk = pof * now["cof"]["total"]
        reasons = explain(asset, now)
        if year_index > 0 and h > now["health_score"] + 0.05:
            reasons.append(f"Deferred from earlier years: health projected to worsen {now['health_score']} → {h:.2f}.")

        mandatory = h > C.MANDATORY_ABOVE_H or (now["collar"] or 0) >= C.MANDATORY_COLLAR
        base = {
            "asset_id": asset["id"], "tag": asset["tag"], "name": asset["name"],
            "type": asset["type"], "type_label": C.ASSET_TYPES[asset["type"]]["label"],
            "substation": asset.get("substation_name"),
            "health_before": round(h, 2), "band_before": health_band(h)["code"],
            "pof_before": pof, "risk_before": round(risk),
        }

        if now["freshness"]["stale"] and not mandatory:
            cost = C.ASSET_TYPES[asset["type"]]["retest_cost_inr"]
            candidates.append({**base, "tier": 2, "action": "RETEST",
                               "action_label": "Retest: condition data out of date",
                               "cost": cost, "health_after": None, "band_after": None,
                               "pof_after": pof, "risk_after": round(risk), "risk_reduction": 0,
                               "bcr": None, "reasons": [now["freshness"]["note"] + ".",
                                                        "Spending capital on stale data risks fixing the wrong asset; "
                                                        "a test costs " + inr(cost) + "."] + reasons})
            continue

        if h <= C.INTERVENE_ABOVE_H and not mandatory:
            # Watch list: no spend yet, but worth a closer eye.
            if any(f["factor"] > 1 for f in now["factors"]) or h > 4.5:
                watch.append({**base, "reasons": reasons})
            continue

        act, after, rejected = choose_action(rec, when, h)
        cost = act["cost_fraction"] * asset["replacement_cost_inr"]
        risk_after = after["pof"] * after["cof"]["total"]
        reduction = max(0.0, risk - risk_after)
        bcr = reduction / cost if cost else None
        tier = 1 if mandatory else 3
        if mandatory and h > C.MANDATORY_ABOVE_H:
            why_tier = f"Mandatory: health {h:.2f} is HI5 (end of serviceable life)."
        elif mandatory:
            why_tier = "Mandatory: a critical test result forces health ≥ 7 (HI4+)."
        elif reduction:
            why_tier = (f"Cuts expected loss by {inr(reduction)}/yr for {inr(cost)} "
                        f"(benefit/cost {bcr:.2f}/yr, payback {cost / reduction:.1f} y).")
        else:
            why_tier = "Little risk reduction for the cost."
        candidates.append({**base, "tier": tier, "action": act["code"], "action_label": act["label"],
                           "cost": round(cost), "health_after": after["health_score"],
                           "band_after": after["band"], "pof_after": after["pof"],
                           "risk_after": round(risk_after), "risk_reduction": round(reduction),
                           "bcr": bcr, "reasons": [why_tier] + reasons + rejected})
    return candidates, watch


def _baseline_risk(rec: dict, year_index: int) -> float:
    """Annual risk in a future year if nothing is done (CNAIM ageing projection)."""
    a = rec["assessment"]
    h = project_health(a["health_score"], a["age_years"], a["initial_ageing_rate"], year_index)
    return pof_from_health(h, C.ASSET_TYPES[rec["asset"]["type"]]["k"]) * a["cof"]["total"]


def _sort_key(c: dict):
    if c["tier"] == 3:
        return (3, -(c["bcr"] or 0))
    return (c["tier"], -c["risk_before"])


def build_plan(records: list[dict], as_of: date, annual_budget: float = C.DEFAULT_ANNUAL_BUDGET_INR,
               years: int = C.DEFAULT_PLAN_YEARS) -> dict:
    """`records`: list of {asset, readings, inspections, maintenance, assessment}."""
    treated: set[int] = set()
    flagged: set[int] = set()          # over-budget warnings shown once
    plan_years, watch_list = [], []
    for y in range(years):
        candidates, watch = build_candidates(records, as_of, y, treated)
        if y == 0:
            watch_list = watch
        candidates.sort(key=_sort_key)
        spent, funded, deferred, warnings = 0.0, [], [], []
        for c in candidates:
            fits = spent + c["cost"] <= annual_budget
            if c["tier"] == 1 and not fits:
                warnings.append(f"{c['tag']}: mandatory work funded above budget ({inr(c['cost'])}).")
                fits = True
            if fits:
                spent += c["cost"]
                funded.append({**c, "rank": len(funded) + 1, "tier_label": TIER_LABELS[c["tier"]],
                               "year": fy_label(as_of, y)})
                if c["action"] != "RETEST":
                    treated.add(c["asset_id"])
            else:
                deferred.append({**c, "tier_label": TIER_LABELS[c["tier"]]})
                if c["cost"] > annual_budget and c["asset_id"] not in flagged:
                    flagged.add(c["asset_id"])
                    warnings.append(f"{c['tag']}: {c['action_label'].lower()} ({inr(c['cost'])}) is larger than the "
                                    f"whole annual budget; it needs a separate capital approval or multi-year funding.")
        # A retested asset is re-planned next year with fresh data; until the
        # results are in we keep it out of the following year's candidates.
        treated.update(c["asset_id"] for c in funded if c["action"] == "RETEST")
        risk_before = sum(c["risk_before"] for c in candidates)
        risk_after = risk_before - sum(c["risk_reduction"] for c in funded)
        plan_years.append({
            "year": fy_label(as_of, y), "budget": annual_budget, "spent": round(spent),
            "items": funded, "deferred": deferred, "warnings": warnings,
            "risk_of_candidates_before": round(risk_before),
            "risk_of_candidates_after": round(risk_after),
        })
    total_spent = sum(p["spent"] for p in plan_years)
    # Headline metric: risk avoided over the whole horizon. A fix done in year
    # 1 of 3 avoids the (growing) do-nothing risk for 3 years; deferred to
    # year 3, for only 1. Summing each item's annual reduction instead rewards
    # deferral, because deferred assets are riskier when finally fixed.
    # A regression test (test_bigger_budget_avoids_more_risk) caught this.
    # Measured against a do-nothing baseline that keeps ageing every year.
    by_id = {r["asset"]["id"]: r for r in records}
    avoided = 0.0
    for y, p in enumerate(plan_years):
        for i in p["items"]:
            if i["action"] == "RETEST":
                continue
            avoided += sum(_baseline_risk(by_id[i["asset_id"]], t) - i["risk_after"] for t in range(y, years))
    run_rate = sum(i["risk_reduction"] for p in plan_years for i in p["items"])
    return {
        "as_of": as_of.isoformat(), "annual_budget": annual_budget, "years": plan_years,
        "watch_list": watch_list,
        "summary": {"total_spent": round(total_spent),
                    "risk_avoided_over_horizon": round(avoided),
                    "annual_risk_reduction_end_state": round(run_rate),
                    "items": sum(len(p["items"]) for p in plan_years),
                    "deferred_after_horizon": len(plan_years[-1]["deferred"]) if plan_years else 0},
    }
