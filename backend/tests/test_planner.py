from app import config as C
from app.planner import build_plan, choose_action

from .conftest import AS_OF


def _items(plan):
    return [i for y in plan["years"] for i in y["items"]]


def test_cheapest_sufficient_action_is_chosen(by_tag):
    rec = by_tag["KCH-TX-02"]   # wet, acidic oil only
    act, after, _ = choose_action(rec, AS_OF, rec["assessment"]["health_score"])
    assert act["code"] == "OIL_TREATMENT"
    assert after["health_score"] <= C.TARGET_H_AFTER


def test_oil_treatment_cannot_fix_aged_paper(by_tag):
    rec = by_tag["PNT-TX-01"]   # DP ~ 256: irreversible
    act, _, rejected = choose_action(rec, AS_OF, rec["assessment"]["health_score"])
    assert act["code"] == "REPLACE"
    assert any("Oil regeneration" in r for r in rejected)


def test_arcing_transformer_gets_internal_repair_not_replacement(by_tag):
    rec = by_tag["RDR-TX-02"]   # 11 years old, active fault, paper fine
    act, _, _ = choose_action(rec, AS_OF, rec["assessment"]["health_score"])
    assert act["code"] == "INTERNAL_REPAIR"


def test_mandatory_items_come_first(records):
    plan = build_plan(records, AS_OF)
    y1 = plan["years"][0]["items"]
    tiers = [i["tier"] for i in y1]
    assert tiers == sorted(tiers)
    assert {"PNT-TX-01", "RDR-TX-02", "RDR-BAT-01"} <= {i["tag"] for i in y1 if i["tier"] == 1}


def test_risk_based_items_ordered_by_benefit_cost(records):
    plan = build_plan(records, AS_OF)
    bcrs = [i["bcr"] for i in plan["years"][0]["items"] if i["tier"] == 3]
    assert bcrs == sorted(bcrs, reverse=True)


def test_stale_data_gets_retest_not_capital(records):
    plan = build_plan(records, AS_OF)
    kch = [i for i in _items(plan) if i["tag"] == "KCH-BAT-01"]
    assert kch and kch[0]["action"] == "RETEST"


def test_budget_respected_for_non_mandatory_work(records):
    budget = 1_00_00_000
    plan = build_plan(records, AS_OF, annual_budget=budget)
    for y in plan["years"]:
        non_mandatory = sum(i["cost"] for i in y["items"] if i["tier"] != 1)
        mandatory = sum(i["cost"] for i in y["items"] if i["tier"] == 1)
        assert non_mandatory <= max(0, budget - mandatory) + 1


def test_deferred_work_gets_riskier(records):
    plan = build_plan(records, AS_OF, annual_budget=2_00_00_000)
    first = {i["tag"]: i for i in plan["years"][0]["deferred"]}
    second = {i["tag"]: i for i in plan["years"][1]["items"] + plan["years"][1]["deferred"]}
    common = set(first) & set(second)
    assert common
    for tag in common:
        assert second[tag]["health_before"] >= first[tag]["health_before"]


def test_every_item_explains_itself(records):
    for i in _items(build_plan(records, AS_OF)):
        assert i["reasons"] and all(isinstance(r, str) and r for r in i["reasons"])


def test_bigger_budget_avoids_more_risk(records):
    # Regression test: summing annual reductions made small budgets look better
    # (deferred work is riskier when finally done). Horizon risk avoided fixes it.
    def avoided(b):
        return build_plan(records, AS_OF, annual_budget=b)["summary"]["risk_avoided_over_horizon"]
    assert avoided(10_00_00_000) >= avoided(3_00_00_000) >= avoided(50_00_000)


def test_item_bigger_than_budget_is_flagged(records):
    plan = build_plan(records, AS_OF, annual_budget=3_00_00_000)
    assert any("HLD-TX-02" in w and "capital approval" in w for w in plan["years"][0]["warnings"])
