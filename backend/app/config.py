"""
Methodology constants, thresholds and assumptions.

Everything that is a *judgement call* lives in this file so it can be reviewed,
challenged and changed in one place. Each block says where the number comes
from:  [STD] = taken from a published standard/method,
       [CNAIM] = taken from Ofgem's Common Network Asset Indices Methodology,
       [ASSUMPTION] = engineering assumption, listed in docs/DESIGN_DECISIONS.md.
"""

# ---------------------------------------------------------------------------
# Health score scale  [CNAIM]
# 0.5 = brand-new asset, 5.5 = asset at its expected life, 10 = end of life.
# Higher is WORSE. This is the CNAIM convention; the UI explains it.
# ---------------------------------------------------------------------------
H_NEW = 0.5
H_AT_EXPECTED_LIFE = 5.5
H_MAX = 10.0
H_MIN = 0.5

# Health index bands  [CNAIM, HI1..HI5]  (upper limit inclusive)
HEALTH_BANDS = [
    (4.0, "HI1", "Good: only routine maintenance"),
    (5.5, "HI2", "Some deterioration: monitor"),
    (6.5, "HI3", "Material deterioration: plan intervention"),
    (8.0, "HI4", "Serious deterioration: intervene soon"),
    (99.0, "HI5", "End of serviceable life: intervene now"),
]

# Probability-of-failure curve  [CNAIM]
# PoF = K * (1 + CH + (CH)^2/2! + (CH)^3/3!)   (a truncated exponential)
# C = 1.087 is the CNAIM default. K is per asset type (below).
C_VALUE = 1.087

# Maximum-and-Multiple-Increment (MMI) combination of condition factors [CNAIM]
# The worst factor dominates; the 2nd-worst adds a fraction. This is the core
# defence against "masking" that a weighted average suffers from.
MMI_FACTOR_DIVIDER_1 = 1.5   # [ASSUMPTION] within the range CNAIM uses
MMI_FACTOR_DIVIDER_2 = 1.5   # [ASSUMPTION]
MMI_MAX_COMBINED = 2         # [ASSUMPTION]

# Future ageing: CNAIM caps the forecast ageing rate at 2x the initial rate.
FUTURE_AGEING_CAP_MULTIPLIER = 2.0  # [CNAIM]

# ---------------------------------------------------------------------------
# Asset types. Expected life, K (PoF scale) and consequence inputs.
# K values are a calibration assumption [ASSUMPTION] so that a healthy asset (H~2) has
# an annual PoF of roughly 0.3-1 % and an end-of-life one (H=10) 15-40 %.
# They are NOT CNAIM's GB-calibrated table values.
# ---------------------------------------------------------------------------
ASSET_TYPES = {
    "POWER_TRANSFORMER": {
        "label": "Power transformer",
        "expected_life": 35,          # [ASSUMPTION] typical technical life 35-40 y
        "k": 0.0006,
        "outage_hours_no_backup": 48,  # load can't be transferred, mobile unit needed
        "outage_hours_with_backup": 2,  # switch to parallel transformer (N-1)
        "safety_cost_inr": 1_000_000,  # oil fire / tank rupture risk
        "retest_cost_inr": 40_000,     # DGA + oil + furan lab package
        "test_interval_years": 1,
    },
    "CIRCUIT_BREAKER": {
        "label": "Circuit breaker",
        "expected_life": 30,
        "k": 0.0008,
        "outage_hours_no_backup": 12,
        "outage_hours_with_backup": 1,
        "safety_cost_inr": 300_000,
        "retest_cost_inr": 25_000,     # timing, contact resistance, SF6 check
        "test_interval_years": 2,
    },
    "INSTRUMENT_TRANSFORMER": {
        "label": "CT / PT",
        "expected_life": 30,
        "k": 0.0005,
        "outage_hours_no_backup": 12,
        "outage_hours_with_backup": 1,
        "safety_cost_inr": 800_000,    # porcelain CTs can fail explosively
        "retest_cost_inr": 15_000,
        "test_interval_years": 2,
    },
    "ISOLATOR": {
        "label": "Isolator",
        "expected_life": 25,
        "k": 0.001,
        "outage_hours_no_backup": 8,
        "outage_hours_with_backup": 1,
        "safety_cost_inr": 150_000,
        "retest_cost_inr": 8_000,      # thermography survey share
        "test_interval_years": 1,
    },
    "BATTERY_BANK": {
        "label": "Station battery",
        "expected_life": 10,          # VRLA design life 10 y in practice
        "k": 0.0015,
        # A dead battery means protection can't trip: the consequence is a
        # bus/transformer fault being cleared late. Modelled as a long outage.
        "outage_hours_no_backup": 6,
        "outage_hours_with_backup": 1,
        "safety_cost_inr": 500_000,
        "retest_cost_inr": 20_000,     # discharge (capacity) test
        "test_interval_years": 1,
    },
}

# ---------------------------------------------------------------------------
# Consequence-of-failure economics  [ASSUMPTION]
# ---------------------------------------------------------------------------
AVG_LOAD_KW_PER_CUSTOMER = 1.0      # mixed residential/commercial feeder
VALUE_OF_LOST_LOAD_INR_PER_KWH = 60  # economic cost of unserved energy
EMERGENCY_REPLACEMENT_PREMIUM = 0.2  # failed-in-service costs more than planned
OIL_CLEANUP_INR_PER_LITRE = 400
NEAR_WATER_ENV_MULTIPLIER = 2.0
NEAR_PUBLIC_SAFETY_MULTIPLIER = 2.0

# Duty factor (shortens expected life under heavy loading)  [CNAIM-style, values ASSUMPTION]
# (max utilisation %, factor)
TRANSFORMER_DUTY_FACTOR = [(50, 0.9), (70, 0.95), (100, 1.0), (120, 1.2), (999, 1.4)]
# Location factor  [CNAIM-style, values ASSUMPTION]
LOCATION_FACTOR = {"normal": 1.0, "polluted": 1.15, "coastal": 1.25}

# ---------------------------------------------------------------------------
# Condition-input thresholds.
# A band is (limit, factor, collar, label). For "higher_is_worse" inputs the
# first band whose limit >= value applies; for "lower_is_worse" the first band
# whose limit <= value applies.
#   factor  > 1 worsens health, < 1 improves it, 1 = neutral   [CNAIM concept]
#   collar  = minimum health score this result forces (None = no collar) [CNAIM concept]
#             6.0 = "at least HI3", 7.0 = "at least HI4" (mandatory), 8.0+ = HI4/HI5
# ---------------------------------------------------------------------------

# DGA: IEEE C57.104-2008 Table 1 condition limits (ppm)   [STD]
# condition 1 upper limit, condition 2 upper, condition 3 upper (above = condition 4)
DGA_LIMITS = {
    "h2":   (100, 700, 1800),
    "ch4":  (120, 400, 1000),
    "c2h2": (1, 9, 35),
    "c2h4": (50, 100, 200),
    "c2h6": (65, 100, 150),
    "co":   (350, 570, 1400),
    "tdcg": (720, 1920, 4630),
}
DGA_GAS_LABELS = {"h2": "H₂", "ch4": "CH₄", "c2h2": "C₂H₂", "c2h4": "C₂H₄",
                  "c2h6": "C₂H₆", "co": "CO", "tdcg": "TDCG"}
# condition -> (factor, collar)   [ASSUMPTION mapping onto CNAIM factor scale]
DGA_CONDITION_EFFECT = {1: (0.9, None), 2: (1.15, None), 3: (1.35, 6.0), 4: (1.6, 7.0)}

# DGA trend (delta between the last two samples)  [ASSUMPTION, informed by the
# rate-based approach of IEEE C57.104-2019 and Cinar 2024]
DGA_TREND_C2H2_DELTA_PPM = 2.0   # new acetylene = active arcing
DGA_TREND_TDCG_RISE_PCT = 30.0  # only applied when TDCG is above the Condition 1 limit
DGA_TREND_EFFECT = (1.3, 6.0)

# Furan -> degree of polymerisation, Chendong (1991): DP = (1.51 - log10(2FAL)) / 0.0035  [STD/literature]
# DP bands (lower is worse). DP ~200 is the accepted end of life of paper.
FURAN_DP_BANDS = [
    (600, 0.9, None, "DP > 600 (paper in good condition)"),
    (450, 1.0, None, "DP 450-600 (normal ageing)"),
    (300, 1.2, None, "DP 300-450 (moderate paper ageing)"),
    (200, 1.4, 6.5, "DP 200-300 (paper near end of life)"),
    (0,   1.6, 8.0, "DP < 200 (paper at end of life)"),
]

# Oil quality, approximating IEC 60422 categories for 72.5-170 kV equipment. [STD, approx.]
# Below 72.5 kV the BDV/moisture limits are relaxed (second table).
OIL_BANDS_HV = {
    "bdv_kv": ("lower_is_worse", [
        (50, 1.0, None, "BDV good (> 50 kV)"),
        (40, 1.1, None, "BDV fair (40-50 kV)"),
        (0, 1.25, None, "BDV poor (< 40 kV)")]),
    "moisture_ppm": ("higher_is_worse", [
        (20, 1.0, None, "Moisture good (< 20 ppm)"),
        (30, 1.1, None, "Moisture fair (20-30 ppm)"),
        (9999, 1.25, None, "Moisture poor (> 30 ppm)")]),
}
OIL_BANDS_MV = {
    "bdv_kv": ("lower_is_worse", [
        (40, 1.0, None, "BDV good (> 40 kV)"),
        (30, 1.1, None, "BDV fair (30-40 kV)"),
        (0, 1.25, None, "BDV poor (< 30 kV)")]),
    "moisture_ppm": ("higher_is_worse", [
        (30, 1.0, None, "Moisture good (< 30 ppm)"),
        (40, 1.1, None, "Moisture fair (30-40 ppm)"),
        (9999, 1.25, None, "Moisture poor (> 40 ppm)")]),
}
ACIDITY_BANDS = ("higher_is_worse", [
    (0.10, 1.0, None, "Acidity good (< 0.10 mgKOH/g)"),
    (0.20, 1.1, None, "Acidity fair (0.10-0.20 mgKOH/g)"),
    (99, 1.25, None, "Acidity poor (> 0.20 mgKOH/g): sludge risk")])

CONDITION_BANDS = {
    # Circuit breaker
    "sf6_pressure_pct": ("lower_is_worse", [          # % of rated filling pressure [ASSUMPTION]
        (97, 1.0, None, "SF₆ pressure normal (≥ 97 % rated)"),
        (93, 1.1, None, "SF₆ slow leak (93-97 %)"),
        (90, 1.3, 6.0, "SF₆ near alarm stage (90-93 %)"),
        (0, 1.5, 7.0, "SF₆ below alarm (< 90 %): lockout risk")]),
    "contact_resistance_pct": ("higher_is_worse", [    # % of commissioning baseline [ASSUMPTION]
        (120, 1.0, None, "Contact resistance ≤ 120 % of baseline"),
        (150, 1.15, None, "Contact resistance 120-150 % of baseline"),
        (200, 1.3, 6.0, "Contact resistance 150-200 % of baseline"),
        (99999, 1.5, 7.0, "Contact resistance > 200 % of baseline")]),
    "operations_pct": ("higher_is_worse", [            # % of rated mechanical endurance [ASSUMPTION]
        (50, 1.0, None, "Operations < 50 % of rated endurance"),
        (80, 1.1, None, "Operations 50-80 % of rated endurance"),
        (100, 1.25, None, "Operations 80-100 % of rated endurance"),
        (99999, 1.4, 6.5, "Operations exceed rated endurance")]),
    # CT / PT
    "tan_delta_pct": ("higher_is_worse", [             # at 10 kV, 20 °C, rule of thumb [ASSUMPTION]
        (0.5, 1.0, None, "tan δ ≤ 0.5 %"),
        (0.7, 1.15, None, "tan δ 0.5-0.7 %: watch"),
        (1.0, 1.35, 6.0, "tan δ 0.7-1.0 %: insulation deteriorating"),
        (99, 1.6, 7.0, "tan δ > 1.0 %: high failure risk")]),
    "ir_gohm": ("lower_is_worse", [                     # [ASSUMPTION]
        (5, 1.0, None, "Insulation resistance > 5 GΩ"),
        (1, 1.1, None, "Insulation resistance 1-5 GΩ"),
        (0, 1.3, None, "Insulation resistance < 1 GΩ")]),
    # Isolator: thermography ΔT bands follow ANSI/NETA MTS style priorities [STD, approx.]
    "thermo_delta_t_c": ("higher_is_worse", [
        (3, 1.0, None, "Hot-spot ΔT ≤ 3 °C"),
        (15, 1.2, None, "Hot-spot ΔT 4-15 °C: probable deficiency"),
        (999, 1.5, 6.5, "Hot-spot ΔT > 15 °C: major deficiency")]),
    # Battery: IEEE 450 recommends replacement below 80 % capacity [STD]
    "capacity_pct": ("lower_is_worse", [
        (90, 1.0, None, "Capacity ≥ 90 %"),
        (85, 1.1, None, "Capacity 85-90 %"),
        (80, 1.3, 6.0, "Capacity 80-85 %: approaching replacement"),
        (0, 1.6, 8.0, "Capacity < 80 %: IEEE 450 replacement criterion")]),
    "internal_resistance_increase_pct": ("higher_is_worse", [  # vs baseline [ASSUMPTION]
        (20, 1.0, None, "Internal resistance rise < 20 %"),
        (40, 1.15, None, "Internal resistance rise 20-40 %"),
        (9999, 1.35, 6.0, "Internal resistance rise > 40 %")]),
}

# Visual inspection score 1 (as new) .. 5 (severe defects)   [ASSUMPTION]
INSPECTION_EFFECT = {1: (0.95, None), 2: (1.0, None), 3: (1.1, None), 4: (1.25, None), 5: (1.4, 6.0)}

# Unplanned (corrective) maintenance events in the last 5 years   [ASSUMPTION]
FAILURE_HISTORY_EFFECT = [(0, 1.0), (1, 1.05), (2, 1.15), (999, 1.3)]
FAILURE_HISTORY_WINDOW_YEARS = 5

# A test result older than this multiple of the test interval is "stale":
# the planner schedules a retest before spending money on it.
STALE_DATA_MULTIPLIER = 2.5

# Which condition inputs each asset type uses (for the UI and validation)
TYPE_PARAMETERS = {
    "POWER_TRANSFORMER": ["h2", "ch4", "c2h2", "c2h4", "c2h6", "co",
                          "bdv_kv", "moisture_ppm", "acidity_mgkoh", "furan_2fal_ppm"],
    "CIRCUIT_BREAKER": ["sf6_pressure_pct", "contact_resistance_pct", "operations_pct"],
    "INSTRUMENT_TRANSFORMER": ["tan_delta_pct", "ir_gohm"],
    "ISOLATOR": ["thermo_delta_t_c", "contact_resistance_pct"],
    "BATTERY_BANK": ["capacity_pct", "internal_resistance_increase_pct"],
}

PARAMETER_UNITS = {
    "h2": "ppm", "ch4": "ppm", "c2h2": "ppm", "c2h4": "ppm", "c2h6": "ppm", "co": "ppm",
    "bdv_kv": "kV", "moisture_ppm": "ppm", "acidity_mgkoh": "mgKOH/g", "furan_2fal_ppm": "ppm",
    "sf6_pressure_pct": "% rated", "contact_resistance_pct": "% baseline",
    "operations_pct": "% rated", "tan_delta_pct": "%", "ir_gohm": "GΩ",
    "thermo_delta_t_c": "°C", "capacity_pct": "%", "internal_resistance_increase_pct": "%",
}

# Largest value accepted for each test result. These are not condition limits:
# they only reject typing and unit errors, so they are set well above anything a
# real instrument should report.  [ASSUMPTION]
PARAMETER_MAX = {
    "h2": 100_000, "ch4": 100_000, "c2h2": 100_000, "c2h4": 100_000, "c2h6": 100_000, "co": 100_000,
    "bdv_kv": 120, "moisture_ppm": 1_000, "acidity_mgkoh": 10, "furan_2fal_ppm": 100,
    "sf6_pressure_pct": 150, "contact_resistance_pct": 10_000, "operations_pct": 1_000,
    "tan_delta_pct": 100, "ir_gohm": 100_000,
    "thermo_delta_t_c": 500, "capacity_pct": 150, "internal_resistance_increase_pct": 1_000,
}
MAX_COST_INR = 1e10

# Used in explanation strings.
PARAMETER_LABELS = {
    "h2": "H₂", "ch4": "CH₄", "c2h2": "C₂H₂", "c2h4": "C₂H₄", "c2h6": "C₂H₆", "co": "CO",
    "bdv_kv": "Breakdown voltage", "moisture_ppm": "Moisture", "acidity_mgkoh": "Acidity",
    "furan_2fal_ppm": "Furan 2-FAL", "sf6_pressure_pct": "SF₆ pressure",
    "contact_resistance_pct": "Contact resistance", "operations_pct": "Operations",
    "tan_delta_pct": "tan δ", "ir_gohm": "Insulation resistance", "thermo_delta_t_c": "Thermography ΔT",
    "capacity_pct": "Capacity", "internal_resistance_increase_pct": "Internal resistance",
}

# Not every asset of a type has these (only SF₆ breakers have gas pressure), so a
# missing result does not count as a data gap. Once measured, it can go stale.
OPTIONAL_PARAMETERS = {"sf6_pressure_pct"}

# ---------------------------------------------------------------------------
# Interventions. `fixes` = condition factors the action resets to neutral.
# Replacement resets everything including age.  Costs are a fraction of the
# replacement cost.  [ASSUMPTION]
# Note: oil treatment does NOT fix furan/DP. Paper ageing is irreversible.
# ---------------------------------------------------------------------------
ACTIONS = {
    "POWER_TRANSFORMER": [
        {"code": "OIL_TREATMENT", "label": "Oil regeneration & drying",
         "cost_fraction": 0.04, "fixes": ["bdv_kv", "moisture_ppm", "acidity_mgkoh"]},
        {"code": "INTERNAL_REPAIR", "label": "Internal inspection & repair of active fault",
         "cost_fraction": 0.25, "fixes": ["dga", "dga_trend", "inspection",
                                          "bdv_kv", "moisture_ppm", "acidity_mgkoh"]},
    ],
    "CIRCUIT_BREAKER": [
        {"code": "OVERHAUL", "label": "Overhaul: reseal SF₆, dress contacts, service mechanism",
         "cost_fraction": 0.15, "fixes": ["sf6_pressure_pct", "contact_resistance_pct", "inspection"]},
    ],
    "INSTRUMENT_TRANSFORMER": [],   # sealed units: replace, not repair
    "ISOLATOR": [
        {"code": "MAINTAIN", "label": "Clean, lubricate & re-tension contacts",
         "cost_fraction": 0.05, "fixes": ["thermo_delta_t_c", "contact_resistance_pct", "inspection"]},
    ],
    "BATTERY_BANK": [
        {"code": "MAINTAIN", "label": "Re-torque links, clean, equalising charge",
         "cost_fraction": 0.03, "fixes": ["internal_resistance_increase_pct", "inspection"]},
    ],
}
REPLACE_ACTION = {"code": "REPLACE", "label": "Replace", "cost_fraction": 1.0, "fixes": ["*"]}

# Intervention trigger and target  [ASSUMPTION]
INTERVENE_ABOVE_H = 5.5  # worse than HI2 (i.e. HI3+) -> plan an intervention
# A repair is accepted if it leaves health <= 6.0: i.e. it removes every
# condition collar and leaves only mild age-related wear. With 5.5 the
# planner replaced a 30-year-old SF6 breaker because of one gas top-up, which
# is not what an engineer would do (see DESIGN_DECISIONS.md, R1).
TARGET_H_AFTER = 6.0
MANDATORY_ABOVE_H = 8.0  # HI5 -> must do in year 1 regardless of benefit/cost
MANDATORY_COLLAR = 7.0   # a critical test result -> must do in year 1

DEFAULT_ANNUAL_BUDGET_INR = 3_00_00_000   # ₹3 crore / year
DEFAULT_PLAN_YEARS = 3
