# Substation Asset Inventory Planner

**Rugged Monitoring · GBPUAT take-home 2026-27 · Software track, build #2 (Asset Inventory Planner)**
Author: Anupam

An inventory of a utility's substation assets (condition, age, maintenance history) and a
**prioritised, budget-constrained 3-year maintenance and replacement plan that explains every ranking**.

The ranking follows the structure UK distribution utilities use for regulatory reporting,
Ofgem's **Common Network Asset Indices Methodology (CNAIM)**:

```
age ─► initial health ─┐
condition tests ─► factors & collars ─► MMI combine ─► health score (0.5–10) ─► probability of failure
                                                                                       × consequence of failure (₹)
                                                                                       = risk (expected ₹ loss / year)
risk ─► cheapest action that restores health ─► tiers (mandatory / data gap / benefit-cost) ─► budget ─► plan
```

| Fleet overview | Asset: why this score |
|---|---|
| ![Overview](docs/screenshots/overview.png) | ![Asset detail](docs/screenshots/detail.png) |

| Plan with reasoning | Inventory |
|---|---|
| ![Plan](docs/screenshots/plan.png) | ![Inventory](docs/screenshots/inventory.png) |

---

## Run it

Requirements: **Python 3.10+**. Node 18+ only if you want to rebuild the frontend.

```bash
cd backend
pip install -r requirements.txt
uvicorn app.main:app --port 8000
```

Open **http://localhost:8000** and sign in. Set the password before starting:

```bash
PLANNER_PASSWORD="choose-a-long-password" uvicorn app.main:app --port 8000
# Windows PowerShell: $env:PLANNER_PASSWORD="choose-a-long-password"
```

If `PLANNER_PASSWORD` is not set, a random one is generated at each start and printed in the server log.

The database (`backend/data/planner.db`) is created and seeded
on first start. The built React app (`frontend/dist`) is committed, so this one command runs everything.

To get exactly the numbers shown in the screenshots and docs, pin the assessment date:

```bash
PLANNER_AS_OF=2026-11-28 uvicorn app.main:app --port 8000     # Windows PowerShell: $env:PLANNER_AS_OF="2026-11-28"
```

### Frontend development (optional)

```bash
cd frontend
npm install
npm run dev        # http://localhost:5173, proxies /api to :8000
npm run build      # rebuilds frontend/dist, served by FastAPI
```

### Tests

```bash
cd backend
pip install -r requirements-dev.txt
python -m pytest -q          # 83 tests: scoring, planner, API end-to-end, login, regressions
```

API docs (Swagger) are at **http://localhost:8000/docs**.

---

## A 3-minute demo path

1. **Overview**: 61 assets across 4 substations, ₹4.2 Cr/yr expected loss, risk matrix (click any dot).
2. **Inventory → `HLD-TX-01`**: 47 years old, yet HI2. Age alone caps health at 5.5; good test results keep it there.
3. **Inventory → `RDR-TX-02`**: only 11 years old, but acetylene went 2 → 9 → 38 ppm. Health 7.0 (HI4).
   The red callout shows a plain average of the same factors would have said **1.16 (healthy)**.
   This is the masking problem the method is built to avoid.
4. **Plan**: mandatory items first, then retests for stale data, then the rest by benefit/cost.
   Expand a row: each one lists its reasons *and* why cheaper actions were rejected
   (e.g. "oil treatment rejected: paper DP 256 is irreversible").
   Drag the budget slider and watch items move between years.
   `HLD-TX-02` is flagged: its replacement costs more than the whole annual budget.
5. **End-to-end**: open `RDR-TX-01` (healthy, HI1), *Record field data → Test results*, enter
   C₂H₂ = 45, H₂ = 900, save. Health jumps to HI4, and the Plan page now shows it as mandatory.
   *Method → Reset demo data* restores the original data.

---

## What's in the box

| Must-have | Where |
|---|---|
| Inventory with condition, age, maintenance history | Inventory page; asset page (test trends, inspections, maintenance log). 61 assets, 5 types, 6 years of history |
| Prioritised replacement / maintenance plan | Plan page: 1–5 year horizon, adjustable annual budget, CSV export |
| Reasoning behind the ranking | Every plan row and asset page lists its reasons; "Why this health score" shows each step of the calculation |

Beyond the must-haves:
- Health **history** re-computed at every date new evidence arrived, plotted against the naive-average alternative.
- **Data-entry** forms (test results, inspections, maintenance) that re-assess immediately and show before → after.
- **Stale-data detection**: retest before spending capital on a guess.
- **Deferral modelling**: unfunded work ages (CNAIM ageing rate) and can become mandatory next year.
- **Risk matrix** (PoF × CoF, log–log).

### Asset types and condition inputs

| Type | Condition inputs | Interventions |
|---|---|---|
| Power transformer | DGA (H₂, CH₄, C₂H₂, C₂H₄, C₂H₆, CO, TDCG + trend), BDV, moisture, acidity, furan 2-FAL → DP | Oil regeneration · internal repair · replace |
| Circuit breaker | SF₆ pressure, contact resistance, operations vs rated | Overhaul · replace |
| CT / PT | tan δ (+ trend), insulation resistance | Replace (sealed units) |
| Isolator | Thermography ΔT, contact resistance | Maintain · replace |
| Station battery | Capacity (discharge test), internal resistance | Maintain · replace |

All types also use visual inspection scores and the count of unplanned repairs in the last 5 years.

---

## Project structure

```
backend/
  app/config.py     every threshold, constant and assumption, each tagged [STD] [CNAIM] or [ASSUMPTION]
  app/scoring.py    health → PoF → CoF → risk; pure functions
  app/planner.py    action selection, tiers, budget, multi-year deferral
  app/db.py         SQLite schema + loading (plain sqlite3, no ORM)
  app/seed.py       synthetic fleet incl. planted demo cases
  app/main.py       FastAPI endpoints; also serves the built frontend
  tests/            pytest: scoring, planner, API
frontend/src/
  pages/            Overview, Inventory, AssetDetail, Plan, Method
docs/
  RESEARCH_NOTE.md      what was studied, sources, why this design
  DESIGN_DECISIONS.md   decisions, trade-offs, assumptions, things I changed my mind on
  AI_NOTE.md            how AI was used and checked
```

### API

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/assets?substation=&type=&band=&q=` | Inventory with health, PoF, CoF, risk (sorted by risk) |
| GET | `/api/assets/{id}` | Full assessment, reasons, recommendation, history, records |
| POST | `/api/assets/{id}/readings` | Add test results `{date, values: {param: value}}` → before/after. Re-entering a parameter for the same date corrects it. All three entry routes return 409 for an identical record |
| POST | `/api/assets/{id}/inspections` | Add inspection `{date, score 1-5, notes}` |
| POST | `/api/assets/{id}/maintenance` | Add maintenance `{date, kind, description, cost_inr}` |
| GET | `/api/plan?budget=&years=` | Multi-year plan |
| GET | `/api/summary`, `/api/meta`, `/api/substations` | Dashboard data, method constants |
| POST | `/api/reset` | Restore demo data (the UI asks for confirmation first) |
| POST | `/api/login`, `/api/logout` | Sign in with `{password}` (sets a session cookie) / sign out |
| GET | `/api/session` | `{authenticated}` |

All other `/api` routes return 401 without a session. From a script, keep the cookie:

```bash
curl -c cookies.txt -H "Content-Type: application/json" -d '{"password":"..."}' http://localhost:8000/api/login
curl -b cookies.txt http://localhost:8000/api/summary
```

---

## Key assumptions (full list in [DESIGN_DECISIONS.md](docs/DESIGN_DECISIONS.md))

- **Data is synthetic**: a fictional distribution utility with 4 substations (two 132/33 kV, two 33/11 kV) in Udham Singh Nagar / Nainital. No real utility data was available.
- **K values** (PoF scale per asset type) and the **condition factor values** are calibrated assumptions on the CNAIM structure, not CNAIM's own tables (those are calibrated on GB failure data and don't transfer to an Indian fleet without local failure history).
- **Value of lost load** ₹60/kWh, 1 kW average per customer, oil clean-up ₹400/L, 20 % emergency-replacement premium.
- **N-1** only counts if the remaining transformer can carry the load (utilisation ≤ 60 % here).
- **Costs** of interventions are fixed fractions of replacement cost.
- One shared password, no individual accounts or roles; SQLite. Serve over HTTPS if reachable from a network.

## Limitations / what I'd do next

- Calibrate K and factors against the utility's own failure history (Weibull fit per asset type).
- An exact knapsack optimiser as an option beside the explainable greedy ranking.
- DGA fault-type diagnosis (Duval triangle) to pick the repair, not just flag it.
- Model post-intervention ageing in later plan years; per-substation outage/crew constraints.
- Individual accounts and roles, audit trail for edits, and import from the utility's existing registers (CSV/Excel).
