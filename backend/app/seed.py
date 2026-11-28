"""
Synthetic but realistic inventory for a fictional north-Indian distribution
utility: 4 substations, ~60 assets, 6 years of test history.

Most assets are generated from a seeded random generator (repeatable). A few
are PLANTED so the demo exercises every branch of the method:

  HLD-TX-01   47-year-old transformer with good test results ("old ≠ bad")
  RDR-TX-02   11-year-old transformer with acetylene rising 2→9→38 ppm (arcing)
  PNT-TX-01   only transformer at its substation (no N-1), paper DP ≈ 260
  KCH-TX-02   wet, acidic oil: cheap oil treatment fixes it (high benefit/cost)
  HLD-TX-02   aged paper + ethylene: replacement needed but low benefit/cost
  RDR-CB-132-01  SF₆ pressure falling towards alarm
  PNT-CB-11-03   breaker past its rated operations with high contact resistance
  HLD-CB-33-02   three unplanned repairs in five years
  KCH-CT-33-01   tan δ jumping 0.48 → 0.82 % (CT near a public road)
  HLD-CT-132-02  tan δ 1.6 % (critical)
  RDR-ISO-33-03  thermography hot-spot ΔT 22 °C
  RDR-BAT-01     battery capacity down to 78 % (IEEE 450 replacement)
  HLD-BAT-01     internal resistance up 45 % (maintenance fixes it)
  KCH-BAT-01     last capacity test in 2021 (stale data -> retest)
  PNT-ISO-11-02  never tested (no data -> retest)
"""
from __future__ import annotations

import random
from datetime import date

from . import db

AS_OF = date(2026, 11, 28)
TEST_YEARS = range(2021, 2027)

SUBSTATIONS = [
    # code, name, voltage, district, customers, hv_kv, n_tx, tx_mva, tx_util
    ("RDR", "Rudrapur", "132/33 kV", "Udham Singh Nagar", 60000, 132, 2, 40, 58),
    ("HLD", "Haldwani", "132/33 kV", "Nainital", 75000, 132, 2, 40, 55),
    ("PNT", "Pantnagar", "33/11 kV", "Udham Singh Nagar", 18000, 33, 1, 10, 85),
    ("KCH", "Kichha", "33/11 kV", "Udham Singh Nagar", 22000, 33, 2, 10, 78),
]

TX_COST = {40: 3_50_00_000, 10: 1_10_00_000}
TX_OIL = {40: 20000, 10: 6000}


def _healthy_tx(rng, year):
    return {"h2": rng.randint(10, 60), "ch4": rng.randint(5, 60), "c2h2": 0, "c2h4": rng.randint(2, 30),
            "c2h6": rng.randint(5, 40), "co": rng.randint(150, 320), "bdv_kv": rng.randint(55, 70),
            "moisture_ppm": rng.randint(8, 17), "acidity_mgkoh": round(rng.uniform(0.02, 0.07), 2),
            "furan_2fal_ppm": round(rng.uniform(0.05, 0.3), 2)}


def build(rng: random.Random):
    """Return (substations, assets) where each asset carries its own history."""
    subs, assets = [], []

    def add(sub, tag, typ, name, **kw):
        a = {"tag": tag, "sub": sub, "type": typ, "name": name, "readings": [], "inspections": [],
             "maintenance": [], **kw}
        assets.append(a)
        return a

    def reading(a, d, **params):
        for k, v in params.items():
            a["readings"].append((d, k, v))

    def test_date(y):
        return date(y, rng.randint(2, 4), rng.randint(1, 28))

    for code, name, voltage, district, customers, hv, n_tx, mva, util in SUBSTATIONS:
        subs.append({"code": code, "name": f"{name} {voltage}", "voltage": voltage,
                     "district": district, "customers": customers})
        lv = 33 if hv == 132 else 11
        # N-1 only counts if the remaining transformer can actually carry the load.
        tx_backup = n_tx >= 2 and util <= 60

        # ---- power transformers -------------------------------------------------
        for i in range(1, n_tx + 1):
            tag = f"{code}-TX-0{i}"
            a = add(code, tag, "POWER_TRANSFORMER", f"{mva} MVA {hv}/{lv} kV transformer T{i}",
                    make=rng.choice(["BHEL", "CGL", "Toshiba (TTDI)", "Siemens", "Alstom T&D"]),
                    rating=f"{mva} MVA ONAN/ONAF", voltage_kv=hv,
                    install_year=rng.randint(1996, 2014), replacement_cost_inr=TX_COST[mva],
                    customers_affected=customers if not tx_backup else customers // n_tx,
                    has_backup=tx_backup, utilisation_pct=util + rng.randint(-4, 4),
                    oil_litres=TX_OIL[mva], environment="normal", near_public=False, near_water=False)
            for y in TEST_YEARS:
                reading(a, test_date(y), **_healthy_tx(rng, y))

        # ---- circuit breakers ---------------------------------------------------
        feeders = 4
        for i in range(1, 3 if hv == 132 else 2):
            a = add(code, f"{code}-CB-{hv}-0{i}", "CIRCUIT_BREAKER", f"{hv} kV SF₆ incomer breaker {i}",
                    make=rng.choice(["ABB", "Siemens", "CGL", "Alstom"]), rating="1250 A, 31.5 kA",
                    voltage_kv=hv, install_year=rng.randint(1998, 2016),
                    replacement_cost_inr=45_00_000 if hv == 132 else 12_00_000,
                    customers_affected=customers // 2, has_backup=hv == 132)
        for i in range(1, feeders + 1):
            a = add(code, f"{code}-CB-{lv}-0{i}", "CIRCUIT_BREAKER", f"{lv} kV feeder breaker F{i}",
                    make=rng.choice(["ABB", "Siemens", "CGL", "Schneider"]),
                    rating="800 A, 25 kA" if lv == 33 else "630 A, 25 kA", voltage_kv=lv,
                    install_year=rng.randint(1998, 2018),
                    replacement_cost_inr=12_00_000 if lv == 33 else 5_00_000,
                    customers_affected=customers // feeders, has_backup=False)
        # ---- CTs / PTs ----------------------------------------------------------
        for i in range(1, 3):
            add(code, f"{code}-CT-{hv}-0{i}", "INSTRUMENT_TRANSFORMER", f"{hv} kV CT set, bay {i}",
                make=rng.choice(["TELK", "CGL", "BHEL", "Pfiffner"]), rating="800-400/1 A",
                voltage_kv=hv, install_year=rng.randint(1996, 2016),
                replacement_cost_inr=6_00_000 if hv == 132 else 2_00_000,
                customers_affected=customers // 2, has_backup=False)
        for i in range(1, 3):
            add(code, f"{code}-CT-{lv}-0{i}", "INSTRUMENT_TRANSFORMER", f"{lv} kV CT set, feeder F{i}",
                make=rng.choice(["TELK", "CGL", "Kappa"]), rating="400-200/1 A", voltage_kv=lv,
                install_year=rng.randint(1998, 2018),
                replacement_cost_inr=2_00_000 if lv == 33 else 80_000,
                customers_affected=customers // feeders, has_backup=False)
        # ---- isolators ----------------------------------------------------------
        for i in range(1, 4):
            add(code, f"{code}-ISO-{lv}-0{i}", "ISOLATOR", f"{lv} kV double-break isolator {i}",
                make=rng.choice(["Elpro", "S&S Power", "GR Power"]), rating="1250 A", voltage_kv=lv,
                install_year=rng.randint(2002, 2020), replacement_cost_inr=3_00_000 if lv == 33 else 1_20_000,
                customers_affected=customers // feeders, has_backup=False)
        # ---- station battery ----------------------------------------------------
        add(code, f"{code}-BAT-01", "BATTERY_BANK", f"{220 if hv == 132 else 110} V DC station battery",
            make=rng.choice(["Exide", "Amara Raja", "HBL"]), rating="200 Ah VRLA" if hv == 132 else "100 Ah VRLA",
            voltage_kv=None, install_year=rng.randint(2018, 2022),
            replacement_cost_inr=8_00_000 if hv == 132 else 4_00_000,
            customers_affected=customers, has_backup=False)

    by_tag = {a["tag"]: a for a in assets}

    # ---- generic healthy history for non-transformers ------------------------
    for a in assets:
        if a["type"] == "POWER_TRANSFORMER":
            continue
        for y in TEST_YEARS:
            if a["type"] in ("CIRCUIT_BREAKER", "INSTRUMENT_TRANSFORMER") and y % 2:
                continue
            d = test_date(y)
            age = y - a["install_year"]
            if a["type"] == "CIRCUIT_BREAKER":
                p = {"contact_resistance_pct": rng.randint(98, 115),
                     "operations_pct": min(45, 4 + age * rng.uniform(0.8, 1.6))}
                if "SF₆" in a["name"]:
                    p["sf6_pressure_pct"] = rng.randint(98, 101)
                reading(a, d, **{k: round(v, 1) for k, v in p.items()})
            elif a["type"] == "INSTRUMENT_TRANSFORMER":
                reading(a, d, tan_delta_pct=round(rng.uniform(0.2, 0.42), 2), ir_gohm=rng.randint(8, 40))
            elif a["type"] == "ISOLATOR":
                reading(a, d, thermo_delta_t_c=rng.randint(0, 3), contact_resistance_pct=rng.randint(95, 115))
            elif a["type"] == "BATTERY_BANK":
                reading(a, d, capacity_pct=max(92, 100 - age * rng.uniform(0.5, 1.0)) // 1,
                        internal_resistance_increase_pct=min(15, age * 2))

    # ---- planted cases -------------------------------------------------------
    t = by_tag["HLD-TX-01"]                       # old but healthy
    t.update(install_year=1979, make="BHEL", utilisation_pct=52)
    t["readings"] = [r for r in t["readings"] if r[1] != "furan_2fal_ppm"]
    for y in TEST_YEARS:
        reading(t, date(y, 3, 10), furan_2fal_ppm=round(0.55 + 0.02 * (y - 2021), 2))

    t = by_tag["RDR-TX-02"]                       # young, arcing
    t.update(install_year=2015, make="Siemens")
    t["readings"] = [r for r in t["readings"] if r[0].year < 2024]
    for d, c2h2, h2, c2h4 in [(date(2024, 3, 5), 2, 85, 40), (date(2025, 3, 8), 9, 160, 75),
                              (date(2026, 8, 19), 38, 410, 140)]:
        reading(t, d, h2=h2, ch4=95, c2h2=c2h2, c2h4=c2h4, c2h6=40, co=290, bdv_kv=62,
                moisture_ppm=12, acidity_mgkoh=0.05, furan_2fal_ppm=0.12)
    t["maintenance"].append((date(2026, 8, 12), "CORRECTIVE",
                             "Buchholz alarm; gas sample taken, unit kept in service on reduced load", 35_000))

    t = by_tag["PNT-TX-01"]                       # single transformer, aged paper
    t.update(install_year=1988, make="CGL", utilisation_pct=86)
    t["readings"] = [r for r in t["readings"] if r[1] not in ("furan_2fal_ppm", "moisture_ppm")]
    for y, fal, moist in zip(TEST_YEARS, [2.1, 2.5, 2.9, 3.3, 3.7, 4.1], [24, 26, 27, 29, 31, 33]):
        reading(t, date(y, 2, 14), furan_2fal_ppm=fal, moisture_ppm=moist)

    t = by_tag["KCH-TX-02"]                       # wet acidic oil
    t.update(install_year=1994, make="Alstom T&D")
    t["readings"] = [r for r in t["readings"] if r[1] not in ("bdv_kv", "moisture_ppm", "acidity_mgkoh")]
    for y, bdv, moist, acid in zip(TEST_YEARS, [42, 38, 35, 33, 30, 28], [28, 32, 36, 39, 42, 46],
                                   [0.11, 0.14, 0.17, 0.2, 0.23, 0.26]):
        reading(t, date(y, 4, 2), bdv_kv=bdv, moisture_ppm=moist, acidity_mgkoh=acid)

    t = by_tag["HLD-TX-02"]                       # aged paper + ethylene: replace, low BCR
    t.update(install_year=1985, make="BHEL", utilisation_pct=55)
    t["readings"] = [r for r in t["readings"] if r[1] not in ("furan_2fal_ppm", "c2h4")]
    for y, fal, c2h4 in zip(TEST_YEARS, [0.9, 1.0, 1.15, 1.25, 1.4, 1.55], [45, 52, 58, 63, 68, 72]):
        reading(t, date(y, 3, 21), furan_2fal_ppm=fal, c2h4=c2h4)

    a = by_tag["RDR-CB-132-01"]                   # SF6 leak
    a.update(install_year=1996)
    a["readings"] = [r for r in a["readings"] if r[1] != "sf6_pressure_pct"]
    for d, p in [(date(2022, 5, 1), 99), (date(2024, 5, 3), 96), (date(2025, 11, 2), 94), (date(2026, 9, 9), 92)]:
        reading(a, d, sf6_pressure_pct=p)
    a["maintenance"].append((date(2025, 11, 2), "CORRECTIVE", "SF₆ topped up after low-pressure alarm", 60_000))

    a = by_tag["PNT-CB-11-03"]                    # worn out breaker
    a.update(install_year=1990, make="CGL")
    a["readings"] = [r for r in a["readings"] if r[0].year < 2026]
    reading(a, date(2026, 2, 20), contact_resistance_pct=165, operations_pct=106)

    a = by_tag["HLD-CB-33-02"]                    # unreliable
    a.update(install_year=1996)
    for d, txt in [(date(2022, 7, 14), "Failed to close on command; closing coil replaced"),
                   (date(2024, 6, 2), "Spring charging motor burnt; replaced"),
                   (date(2025, 9, 23), "Slow trip time found during fault; mechanism re-lubricated")]:
        a["maintenance"].append((d, "CORRECTIVE", txt, 45_000))

    a = by_tag["KCH-CT-33-01"]                    # rising tan delta near road
    a.update(install_year=2003, near_public=True)
    a["readings"] = [r for r in a["readings"] if r[1] != "tan_delta_pct"]
    for d, td in [(date(2022, 3, 1), 0.35), (date(2024, 3, 4), 0.48), (date(2026, 3, 6), 0.82)]:
        reading(a, d, tan_delta_pct=td)

    a = by_tag["HLD-CT-132-02"]                   # critical tan delta
    a.update(install_year=1998)
    a["readings"] = [r for r in a["readings"] if r[1] != "tan_delta_pct"]
    for d, td in [(date(2022, 2, 11), 0.9), (date(2024, 2, 9), 1.2), (date(2026, 2, 13), 1.6)]:
        reading(a, d, tan_delta_pct=td)

    a = by_tag["RDR-ISO-33-03"]                   # hot joint
    a["readings"] = [r for r in a["readings"] if not (r[1] == "thermo_delta_t_c" and r[0].year == 2026)]
    reading(a, date(2026, 5, 18), thermo_delta_t_c=22)

    a = by_tag["RDR-BAT-01"]                      # failing battery
    a.update(install_year=2017)
    a["readings"] = [r for r in a["readings"] if r[1] != "capacity_pct"]
    for y, c in zip(TEST_YEARS, [95, 93, 90, 87, 83, 78]):
        reading(a, date(y, 1, 20), capacity_pct=c)

    a = by_tag["HLD-BAT-01"]                      # high internal resistance
    a["readings"] = [r for r in a["readings"] if not (r[1] == "internal_resistance_increase_pct" and r[0].year == 2026)]
    reading(a, date(2026, 1, 25), internal_resistance_increase_pct=45)

    a = by_tag["KCH-BAT-01"]                      # stale data
    a["readings"] = [r for r in a["readings"] if r[0].year <= 2021]

    by_tag["PNT-ISO-11-02"]["readings"] = []      # never tested

    # ---- inspections & preventive maintenance for everyone -------------------
    notes_ok = ["No abnormality", "Clean, no leaks", "Minor paint chipping", "Earthing intact"]
    for a in assets:
        for y in TEST_YEARS:
            a["inspections"].append((date(y, rng.randint(6, 10), rng.randint(1, 28)),
                                     rng.choice([1, 2, 2, 2]), rng.choice(notes_ok)))
            if y % 2 == 0:
                d = min(date(y, rng.randint(9, 12), rng.randint(1, 28)), AS_OF)
                a["maintenance"].append((d, "PREVENTIVE", "Scheduled preventive maintenance",
                                         rng.randint(5_000, 40_000)))
    by_tag["PNT-TX-01"]["inspections"][-1] = (date(2026, 9, 14), 4,
                                               "Oil seepage at radiator flange; silica gel saturated")
    by_tag["HLD-CB-33-02"]["inspections"][-1] = (date(2026, 7, 2), 3, "Mechanism grease hardened; corrosion on linkage")
    return subs, assets


def seed(conn, rng_seed: int = 7) -> None:
    rng = random.Random(rng_seed)
    subs, assets = build(rng)
    db.init_schema(conn)
    for table in ("maintenance_event", "inspection", "condition_reading", "asset", "substation"):
        conn.execute(f"DELETE FROM {table}")
    sub_ids = {}
    for s in subs:
        cur = conn.execute("INSERT INTO substation (code, name, voltage, district, customers) VALUES (?,?,?,?,?)",
                           (s["code"], s["name"], s["voltage"], s["district"], s["customers"]))
        sub_ids[s["code"]] = cur.lastrowid
    for a in assets:
        cur = conn.execute(
            """INSERT INTO asset (tag, substation_id, type, name, make, rating, voltage_kv, install_year,
               replacement_cost_inr, customers_affected, has_backup, utilisation_pct, oil_litres,
               environment, near_public, near_water) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (a["tag"], sub_ids[a["sub"]], a["type"], a["name"], a.get("make"), a.get("rating"),
             a.get("voltage_kv"), a["install_year"], a["replacement_cost_inr"], a["customers_affected"],
             int(a["has_backup"]), a.get("utilisation_pct"), a.get("oil_litres", 0),
             a.get("environment", "normal"), int(a.get("near_public", False)), int(a.get("near_water", False))))
        aid = cur.lastrowid
        conn.executemany("INSERT INTO condition_reading (asset_id, date, param, value) VALUES (?,?,?,?)",
                         [(aid, d.isoformat(), p, float(v)) for d, p, v in a["readings"]])
        conn.executemany("INSERT INTO inspection (asset_id, date, score, notes) VALUES (?,?,?,?)",
                         [(aid, d.isoformat(), s, n) for d, s, n in a["inspections"]])
        conn.executemany("INSERT INTO maintenance_event (asset_id, date, kind, description, cost_inr) VALUES (?,?,?,?,?)",
                         [(aid, d.isoformat(), k, t, c) for d, k, t, c in a["maintenance"]])


if __name__ == "__main__":
    with db.session() as conn:
        seed(conn)
    print(f"Seeded {db.DB_PATH}")
