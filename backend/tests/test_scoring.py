import math
from datetime import date

import pytest

from app import config as C
from app.scoring import (asset_age, assess, consequence, dga_condition, furan_to_dp,
                         health_band, initial_ageing_rate, mmi, pof_from_health, project_health)

from .conftest import AS_OF, good_oil, make_transformer


# --- building blocks --------------------------------------------------------
def test_mmi_worst_factor_dominates_instead_of_averaging():
    # One critical result among three good ones: an average would give 1.15.
    assert mmi([1.6, 1.0, 1.0, 1.0]) == pytest.approx(1.6)


def test_mmi_second_worst_adds_a_fraction():
    assert mmi([1.3, 1.2]) == pytest.approx(1.3 + 0.2 / C.MMI_FACTOR_DIVIDER_1)
    # only the top MMI_MAX_COMBINED factors count
    assert mmi([1.3, 1.2, 1.2]) == pytest.approx(mmi([1.3, 1.2]))


def test_mmi_all_good_lowers_health_score_slightly():
    assert mmi([0.9, 0.95]) < 0.9
    assert mmi([]) == 1.0


def test_initial_health_follows_cnaim_curve():
    # CNAIM: H = 0.5 when new, 5.5 at expected life, exponential in between
    life = 35
    b1 = initial_ageing_rate(life)
    assert C.H_NEW * math.exp(b1 * 0) == pytest.approx(0.5)
    assert C.H_NEW * math.exp(b1 * life) == pytest.approx(5.5)


def test_pof_increases_with_health_score():
    k = C.ASSET_TYPES["POWER_TRANSFORMER"]["k"]
    values = [pof_from_health(h, k) for h in (0.5, 2, 4, 5.5, 8, 10)]
    assert values == sorted(values)
    assert values[-1] / values[0] > 100   # end of life is >100x worse than new


@pytest.mark.parametrize("c2h2,expected", [(0, 1), (1, 1), (2, 2), (9, 2), (10, 3), (35, 3), (36, 4)])
def test_dga_conditions_match_ieee_c57_104_2008_table_1(c2h2, expected):
    cond, _ = dga_condition({"c2h2": c2h2})
    assert cond == expected


def test_dga_overall_condition_is_worst_gas():
    cond, notes = dga_condition({"h2": 50, "co": 600, "c2h2": 0})
    assert cond == 3 and any("CO" in n for n in notes)


def test_chendong_furan_to_dp():
    assert furan_to_dp(1.0) == pytest.approx(1.51 / 0.0035)
    assert furan_to_dp(4.1) < 300 < furan_to_dp(1.0)


def test_health_bands():
    assert health_band(3.9)["code"] == "HI1"
    assert health_band(5.5)["code"] == "HI2"
    assert health_band(6.4)["code"] == "HI3"
    assert health_band(9)["code"] == "HI5"


def test_projection_respects_cnaim_cap_on_ageing_rate():
    b1 = initial_ageing_rate(35)
    h = project_health(7.0, 10, b1, 1)
    assert h <= 7.0 * math.exp(2 * b1 * 1) + 1e-9
    assert project_health(7.0, 10, b1, 0) == 7.0


# --- full assessments on hand-built cases ------------------------------------
def test_single_critical_gas_is_not_masked_by_good_results():
    """The key design decision: a weighted/plain average would hide this."""
    a = make_transformer(install_year=2015)
    d = date(2026, 6, 1)
    readings = [r for r in good_oil(d) if r["param"] != "c2h2"] + [{"date": d, "param": "c2h2", "value": 40}]
    res = assess(a, readings, [], [], AS_OF)
    assert res["health_score"] >= 7.0
    assert res["collar_applied"]
    assert res["naive_average_health"] < 2.0      # what averaging would have said


def test_old_asset_with_good_tests_is_not_condemned_by_age():
    a = make_transformer(install_year=1978)
    res = assess(a, good_oil(date(2026, 3, 1)), [], [], AS_OF)
    assert res["initial_health"] == pytest.approx(5.5)   # age alone caps at 5.5
    assert res["band"] in ("HI1", "HI2")


def test_active_gassing_trend_is_detected():
    a = make_transformer()
    d0, d1 = date(2025, 3, 1), date(2026, 3, 1)
    readings = good_oil(d0) + [r if r["param"] != "c2h2" else {**r, "value": 5} for r in good_oil(d1)]
    res = assess(a, readings, [], [], AS_OF)
    assert any(f["key"] == "dga_trend" for f in res["factors"])


def test_tdcg_rise_at_low_levels_is_ignored_as_noise():
    a = make_transformer()
    d0, d1 = date(2025, 3, 1), date(2026, 3, 1)
    later = [r if r["param"] != "co" else {**r, "value": 320} for r in good_oil(d1)]  # TDCG +45 %, still < 720
    res = assess(a, good_oil(d0) + later, [], [], AS_OF)
    assert not any(f["key"] == "dga_trend" for f in res["factors"])


def test_unplanned_repairs_worsen_health():
    a = make_transformer(install_year=2000)
    base = assess(a, good_oil(date(2026, 3, 1)), [], [], AS_OF)
    repairs = [{"date": date(2024, 1, 1), "kind": "CORRECTIVE", "description": "x", "cost_inr": 0}] * 3
    worse = assess(a, good_oil(date(2026, 3, 1)), [], repairs, AS_OF)
    assert worse["health_score"] > base["health_score"]


def test_no_backup_raises_consequence():
    with_b = consequence(make_transformer(has_backup=True))
    without = consequence(make_transformer(has_backup=False))
    assert without["network"] > 10 * with_b["network"]
    assert without["total"] > with_b["total"]


def test_stale_data_flagged():
    a = make_transformer()
    res = assess(a, good_oil(date(2020, 1, 1)), [], [], AS_OF)
    assert res["freshness"]["stale"]


def test_age_uses_mid_year_commissioning():
    assert asset_age(2026, date(2026, 7, 1)) == 0


# --- planted demo cases behave as designed -----------------------------------
def test_planted_cases(by_tag):
    a = {t: r["assessment"] for t, r in by_tag.items()}
    assert a["RDR-TX-02"]["collar_applied"] and a["RDR-TX-02"]["health_score"] >= 7
    assert a["HLD-TX-01"]["band"] in ("HI1", "HI2")      # 47 years old, healthy
    assert a["PNT-TX-01"]["band"] == "HI5"
    assert a["RDR-BAT-01"]["health_score"] >= 8          # IEEE 450 < 80 % capacity
    assert a["KCH-BAT-01"]["freshness"]["stale"]
    assert a["PNT-ISO-11-02"]["freshness"]["stale"]
