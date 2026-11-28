<!-- Anupam: draft. Read the sources marked "read" and rewrite this in your own words before submitting. -->
# Research note: how utilities prioritise substation maintenance

## The question
A distribution utility has thousands of ageing assets and a fixed capital budget. Which assets should
it repair or replace this year, and can it defend that choice to a regulator and to its own engineers?

## What I studied

**1. How the industry moved from age to condition to risk.**
Utilities started with *time-based* maintenance (fixed intervals, replace at a fixed age), moved to
*condition-based* (act on test results), and now to *risk-based* (act where probability × consequence
is highest). A transformer can be old and healthy, or young and failing, so age alone is a poor guide.

**2. Ofgem CNAIM, the GB regulatory method (main source).**
All GB distribution network operators must report asset risk with the *Common Network Asset Indices
Methodology*. Its structure, which this project follows:
- Health score 0.5 (new) → 5.5 (at expected life) → 10 (end of life), starting from an exponential age curve.
- Condition results become *modifiers* (factors), plus *caps and collars*: a single bad result can force a
  minimum health score.
- Factors are combined with **MMI (maximum and multiple increment)**: the worst factor plus a fraction
  of the next. The open-source R implementation (Utiligize/CNAIM) was used to get the formulas exactly
  (`mmi.R`, `beta_1.R`, `initial_health.R`, `current_health.R`, `pof_transformer_11_20kv.R`).
- PoF = K·(1 + CH + (CH)²/2! + (CH)³/3!), with C = 1.087 by default.
- Consequence of failure in money: financial, safety, environmental and network components.
- Risk = PoF × CoF, used to compare very different assets.

**3. Transformer condition indicators.**
- *Dissolved gas analysis (DGA)* is the most informative transformer test. IEEE C57.104-2008 Table 1 gives
  4 condition levels per gas (e.g. acetylene: ≤1, 2–9, 10–35, >35 ppm). Acetylene means arcing, the most serious.
  The 2008 table assumes no history. The 2019 revision and recent papers (Cinar 2024) emphasise the
  **change between samples**, so the model also checks the trend.
- *Paper insulation* ages irreversibly. Furan (2-FAL) in oil estimates the degree of polymerisation (DP)
  via the Chendong correlation; DP ≈ 200 is end of life. **Oil treatment cannot fix paper**, which
  decides between "treat" and "replace".
- *Oil quality* (breakdown voltage, moisture, acidity; IEC 60422 categories) **can** be restored by
  regeneration, which is cheap relative to replacement.

**4. Criticism of simple health indices.**
Das & Cheim (2020) show with a sensitivity analysis that the popular "scoring and weighting" health index
*masks* a single serious problem when other results are good. That led me to MMI + collars instead of
a weighted average. The app shows both numbers for each asset.

**5. Other asset types.** Breakers (SF₆ pressure, contact resistance, operation count), CTs (tan δ and its
rate of rise, a precursor of explosive failure), isolators (thermography ΔT bands), station batteries
(IEEE 450: replace below 80 % capacity; a dead battery means protection can't trip).

**6. A utility's risk-model framework** (Endeavour Energy, Australia, 2022) to see how PoF × CoF feeds
investment decisions, including annualised risk cost and the role of CNAIM.

## Why this design
| Finding | Design consequence |
|---|---|
| Age ≠ condition | Age only sets *initial* health, capped at 5.5; tests move it |
| Averaging masks faults | MMI + collars; the naive average is shown for comparison |
| Some damage is irreversible | Each action resets only what it physically fixes; cheapest sufficient action chosen |
| Assets differ hugely in consequence | Monetised CoF including customers affected and real N-1 availability |
| Budgets are fixed and annual | Tiered, greedy benefit/cost plan per financial year with deferral and ageing |
| Decisions on old data are risky | Stale-data detection → retest first |
| Engineers must trust it | Every rank comes with plain-English reasons, including rejected cheaper options |

## Context and limits
Indian distribution utilities plan capital in ₹ crore per financial year (Apr–Mar); the plan uses that.
I had no real utility data: the fleet is synthetic, and K values and factor sizes are calibrated by judgement
on the CNAIM structure (CNAIM's own tables are calibrated on GB failure data and don't transfer without local failure history). Some thresholds are standard values
recalled from secondary sources and should be checked against the standards themselves (marked "approx." in the app).

## Sources
Primary sources consulted:
1. Ofgem, *DNO Common Network Asset Indices Methodology* v2.1 (2021). https://www.ofgem.gov.uk/sites/default/files/docs/2021/04/dno_common_network_asset_indices_methodology_v2.1_final_01-04-2021.pdf
2. Utiligize, *CNAIM* R package, source code. https://github.com/Utiligize/CNAIM · docs: https://cran.r-project.org/web/packages/CNAIM/refman/CNAIM.html
3. IEEE PES Transformers Committee, Insulating Fluids SC minutes (2012), reproducing IEEE C57.104-2008 Table 1 limits. https://grouper.ieee.org/groups/transformers/meetings/S2012-Nashville/Minutes/S12-Fluids.pdf
4. IEEE C57.104-2019 standard page (supersedes 2008). https://standards.ieee.org/ieee/C57.104/7476
5. ABB, *Applying dissolved gas analysis to distribution transformers* (white paper): Table 1 assumes no prior history. https://library.e.abb.com/public/583b157139b358c485257c2300640110/Applying%20DGA%20to%20Distribution%20Transformers(4)%20.pdf
6. B. Das, L. Cheim, "Transformer assessment using health index – Part I", *Transformers Magazine* 7(4), 2020. https://hrcak.srce.hr/file/358149
7. M. A. Cinar, "Modified DGA scoring approach … considering delta and rate values", *Energies* 17(16), 2024. https://doi.org/10.3390/en17164161
8. Endeavour Energy, *Asset Risk Model Framework*, Nov 2022 (AER submission). https://www.aer.gov.au/system/files/Endeavour%20Energy%20-%2010.22%20Asset%20Risk%20Model%20Framework%20-%20November%202022%20-%20Public.pdf
9. *Power Transformer Health Index and Life Span Assessment: A Comprehensive Review* (arXiv 2504.15310). https://arxiv.org/pdf/2504.15310

Used via secondary sources (values to verify against the originals):
10. X. Chendong, "Monitoring paper insulation ageing by measuring furfural contents in oil", 1991 (DP–2FAL correlation).
11. IEC 60422, *Mineral insulating oils in electrical equipment: supervision and maintenance guidance* (oil categories).
12. IEEE 450, *Maintenance, testing and replacement of vented lead-acid batteries* (80 % capacity criterion).
13. ANSI/NETA MTS, thermography ΔT priority bands.
