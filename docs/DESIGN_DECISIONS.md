# Design decisions and trade-offs

Each decision lists the alternatives and why this one was picked. Section 2 covers decisions that
were **revised during the build**, with what triggered each change.

## 1. Decisions

### D1. Follow CNAIM's structure instead of inventing a scoring scheme
**Chosen:** age → initial health → condition factors/collars → MMI → health 0.5–10 → PoF curve → × CoF → monetised risk.
**Alternatives:** a 0–100 weighted "health index" (common in papers), or an ML model.
**Why:** CNAIM is used by every GB distribution operator for regulatory reporting, so it is a proven,
auditable structure. Monetised risk (₹/year) lets one plan compare a ₹8 L battery with a ₹3.5 Cr transformer.
ML was rejected: there are no failure labels, and a planner that can't explain its ranking won't be signed off.
**Cost:** CNAIM's scale (higher = worse) is unfamiliar, so the UI explains it on every page.

### D2. Worst-factor-first (MMI) + collars, not a weighted average
**Why:** with a weighted average, one critical result (C₂H₂ 38 ppm) is diluted by five good ones.
In the seed data `RDR-TX-02` averages to 1.16 (looks new) but is really 7.0 (HI4). The asset page shows
both numbers so a reviewer can see the difference. The critique of weighted scoring in Das & Cheim (2020) and the
MMI function in the CNAIM source code made this decision.
**Cost:** MMI only adds the 2nd-worst factor, so a 3rd mild problem changes nothing (e.g. moisture on `PNT-TX-01`).
That is a deliberate CNAIM property: the worst problems drive the decision.

### D3. Age alone caps initial health at 5.5
A 47-year-old transformer with good tests (`HLD-TX-01`) stays HI2 and is put on the watch list, not
replaced. Replacing on age alone is the most common waste in time-based renewal.

### D4. Choose the cheapest action that restores health
For each asset the planner tries actions from cheapest up (oil treatment → internal repair → replace) and
takes the first that brings health to ≤ 6.0. Each action resets only the factors it can physically fix:
- oil treatment fixes BDV / moisture / acidity, **not** furan/DP. Paper ageing is irreversible, so `PNT-TX-01` (DP ≈ 256) is replaced;
- internal repair fixes the DGA fault but not aged paper;
- CTs are sealed: replace only.
The rejected options are listed in the reasons, which answers the engineer's first question ("why not just treat the oil?").

### D5. Three tiers, then benefit/cost, then budget
1. **Mandatory**: HI5, or a collar ≥ 7 (critical test). Funded in year 1 even above budget, with a warning.
   Safety-critical work shouldn't compete on benefit/cost.
2. **Data gap**: any expected result missing, or older than 2.5 × the test interval → retest (₹8k–40k) before deciding.
3. **Risk-based**: ordered by benefit/cost = annual risk reduction ÷ cost.

**Greedy vs optimal:** a knapsack optimiser could find slightly more risk reduction per budget, but greedy
benefit/cost is standard in utility capex ranking and every position can be explained in one line.
Greedy skips an item that doesn't fit and keeps filling with smaller ones.

### D6. Consequence of failure in ₹
Financial (replacement + 20 % emergency premium) + network (customers × 1 kW × outage hours × ₹60/kWh) +
safety (×2 near public areas) + environmental (oil litres × ₹400, ×2 near water).
**N-1 only counts if real:** two transformers at 78 % load (`KCH`) cannot cover each other, so they get the
long outage. This changes rankings a lot: the same oil problem is worth more at Kichha than at Rudrapur.

### D7. Python/FastAPI + SQLite + React
Scoring is plain, pure Python functions (easy to test and review). SQLite + raw SQL: no server to install,
schema visible in one file. FastAPI gives request validation and Swagger docs. React + Recharts for the UI.
The built frontend is committed and served by FastAPI, so reviewers need only `pip install` + one command.

### D8. Deferral is modelled, not ignored
Unfunded work rolls to next year with health projected by CNAIM's ageing (rate capped at 2 × b₁), so
deferring can turn an item mandatory. An item costing more than the whole annual budget (`HLD-TX-02`,
₹3.5 Cr vs ₹3 Cr) is flagged: it needs separate capital approval.

### D9. Field entries can be partial or wrong
- Each DGA gas is followed on its own: the newest value of each gas counts, and the trend compares it with
  that gas's previous value. Entering one gas cannot hide a fault shown by another. A finding is dated by the
  gas results behind it, not by the latest entry.
- Entering a parameter (or an inspection) again for the same date replaces the earlier value in the
  assessment. The earlier row stays in the database.
- An entry identical to what is already saved is refused (409), so a double click stores one record. Two
  genuinely separate maintenance events on one day need different descriptions or costs.
- Freshness is checked per parameter. SF₆ pressure is optional because not every breaker has it.
- Values above `PARAMETER_MAX` are rejected as typing or unit errors.

### D10. One shared password in front of all data
- Every data route needs a session; only sign-in, sign-out and the session check are open.
- No default password: `PLANNER_PASSWORD`, or a random one printed in the server log.
- The session cookie is HttpOnly and SameSite=Strict (Secure over HTTPS), lasts 12 hours and is revoked on
  sign-out. Writes from another origin are refused. Five wrong passwords from one address pause sign-in for 5 minutes.
- Sessions are held in memory, so run one server process; a restart signs everyone out.
- **Cost:** no record of who changed what. Behind a proxy that hides client addresses, the pause after wrong
  passwords applies to everyone.

## 2. Decisions revised during the build

| # | First version | Problem found | Change |
|---|---|---|---|
| R1 | "Acceptable after repair" = health ≤ 5.5 | A 30-year-old SF₆ breaker (`RDR-CB-132-01`) was sent to full replacement (₹45 L) because one gas top-up left a ×1.05 reliability factor on an age-capped 5.5. No engineer would do that; an overhaul (₹6.8 L) is the right call. | Target raised to ≤ 6.0: a repair must remove every collar and leave only mild wear. |
| R2 | Collars for "HI3" set at 5.5 | 5.5 is the top of HI2, so a critical result didn't actually trigger an intervention. | HI3-level collars set to 6.0. |
| R3 | Plan headline = sum of each item's annual risk reduction | A test (`test_bigger_budget_avoids_more_risk`) showed a **smaller budget scoring better**: deferred assets are riskier when finally fixed, so fixing late looked like a bigger saving. | Headline is now *risk avoided over the horizon vs a do-nothing baseline that keeps ageing*. Fixing early now always counts the years of avoided risk. |
| R4 | DGA trend: TDCG rise ≥ 30 % between samples ⇒ "active gassing" | Health history showed spikes and drops (0.5 → 6 → 0.5) on healthy transformers: lab noise at tiny gas levels gave large % rises. | Percentage-rise rule only applies above the Condition 1 TDCG limit (720 ppm). New acetylene (≥ 2 ppm rise) always counts. |
| R5 | Built frontend served under `/assets` | Collided with the app's `/assets/:id` route: asset pages 404'd when served by FastAPI. | Built files moved to `/static`. |

## 3. Assumptions

| Area | Assumption |
|---|---|
| Data | Synthetic fleet of a fictional utility; planted cases listed at the top of `backend/app/seed.py` |
| Expected life | Transformer 35 y, breaker 30, CT/PT 30, isolator 25, VRLA battery 10 |
| Duty / location | Transformer life ÷ duty factor (0.9 ≤ 50 % load … 1.4 > 120 %); polluted ×1.15 |
| PoF | CNAIM curve, C = 1.087; K per type calibrated so H≈2 → 0.3–1 %/yr and H=10 → 15–40 %/yr |
| DGA | IEEE C57.104-2008 Table 1 condition limits; condition → factor 0.9 / 1.15 / 1.35 / 1.6 and collars – / – / 6 / 7 |
| Oil | Approximate IEC 60422 good/fair/poor categories, stricter for ≥ 72.5 kV |
| Paper | Chendong: DP = (1.51 − log₁₀ 2-FAL) / 0.0035; DP < 200 = end of life |
| Battery | IEEE 450: replace below 80 % capacity |
| Thermography | NETA-style ΔT bands (≤ 3, 4–15, > 15 °C) |
| Breaker / CT thresholds | Engineering rules of thumb (SF₆ % of rated, contact resistance % of baseline, tan δ 0.5 / 0.7 / 1.0 %) |
| Economics | VoLL ₹60/kWh; 1 kW per customer; oil clean-up ₹400/L; emergency premium 20 %; action costs as % of replacement |
| Plan | Annual budget ₹3 Cr; Indian FY (Apr–Mar), planning starts next FY; a retested asset is re-planned once results arrive |

Every number is in `backend/app/config.py`, so changing an assumption is a one-line edit and the tests show what moved.
