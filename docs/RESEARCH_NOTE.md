# Research note: how utilities decide what to fix first

**How this research was done.** I did the research with an AI assistant (Claude; see `AI_NOTE.md`): web
searches for regulatory methods, standards and papers, plus reading the source code of an open-source
implementation of the main method. All sources are listed at the end so every claim can be checked.

## The problem
A distribution utility owns thousands of substation assets of very different ages and importance, and gets a
fixed capital budget each financial year. The planner's job is to choose which assets to repair or replace
this year, and to give reasons an engineer, a finance team and a regulator will all accept.

## What the industry does

**From age, to condition, to risk.** The oldest approach replaces equipment at a fixed age and services it at
fixed intervals. It wastes money on old assets that are fine and misses young ones that are failing. Utilities
then moved to acting on test results (condition-based), and now to acting where *probability × consequence*
of failure is largest (risk-based). Risk-based planning is what lets a ₹8 lakh battery and a ₹3.5 crore
transformer be ranked on the same list.

**Ofgem's CNAIM: the reference method.** Every distribution operator in Great Britain reports asset risk to
the regulator using the *Common Network Asset Indices Methodology*. Its main ideas, all used in this project:
- A health score from 0.5 (new) to 10 (end of life). Age gives a starting value along an exponential curve,
  reaching 5.5 at the asset's expected life and capped there. So **age alone never condemns an asset**.
- Test and inspection results act as multipliers on that score. A single severe result can also set a
  *collar*: a minimum score it forces, whatever the other results say.
- Multipliers are combined by **MMI (maximum and multiple increment)**: start from the worst one and add a
  fraction of the next worst. The exact formulas (ageing rate, MMI, the PoF polynomial and its constant
  C = 1.087) were taken from the open-source CNAIM R package, not from memory.
- Probability of failure rises steeply with the health score; consequence is counted in money (financial,
  safety, environmental and customers off supply). Risk = PoF × consequence, in money per year.

**Transformer tests carry most of the information.**
- *Dissolved gas analysis.* Faults break down oil and paper into gases. IEEE C57.104-2008 Table 1 sorts each
  gas into four condition levels. Acetylene matters most: even a few ppm points to arcing. That table assumes
  a single sample with no history; the 2019 revision and recent work (Cinar, 2024) put more weight on how fast
  gases are rising, so the model also checks the change since the previous sample.
- *Paper insulation* only ages one way. The furan (2-FAL) level in oil estimates the paper's degree of
  polymerisation (DP); around DP 200 the paper is finished. Oil treatment cannot reverse this, which decides
  whether a transformer can be treated or must be replaced.
- *Oil quality* (breakdown voltage, moisture, acidity) can be restored by regenerating and drying the oil,
  at a few percent of the cost of a new unit.

**The weakness of simple health indices.** Many published health indices give each test a weight and add
them up. Das and Cheim (2020) ran a sensitivity analysis on this "scoring and weighting" approach and showed
it can hide one serious problem behind several good results. In this project's data, a young transformer
with 38 ppm acetylene averages out as healthy (1.16) but scores 7.0 (HI4) with the CNAIM-style method.
The app shows both numbers side by side.

**Other equipment.** Circuit breakers: SF₆ gas pressure, contact resistance and number of operations.
CTs: tan δ and how quickly it rises, a known warning sign before explosive failure. Isolators:
thermography hot-spot temperature rise. Station batteries: discharge-test capacity, with replacement below
80 % (IEEE 450). If the battery is dead, protection cannot trip, which is why a cheap battery can rank high.

**Turning risk into a budget plan.** An Australian distributor's published risk framework (Endeavour Energy,
2022) shows the same chain used for investment: probability and consequence of failure, annual risk cost,
then investment options compared against that risk.

## How the findings shaped the design
| Finding | Design choice |
|---|---|
| Age is a weak guide on its own | Age sets only the starting health, capped at 5.5; test results move it |
| Weighted averages can hide a fault | Worst-first (MMI) combination plus collars; the plain average is shown for comparison |
| Some damage can't be repaired | Each action only fixes what it physically can; the cheapest action that is enough is chosen |
| Consequences differ enormously | Consequence in ₹, including customers affected and whether a backup transformer can really take the load |
| Budgets are fixed per financial year | Mandatory work first, then retests, then best value for money, until the budget runs out; unfunded work ages and is re-ranked next year |
| Old test data can mislead | Assets with out-of-date tests are retested before any money is spent on them |
| Engineers need to trust the ranking | Every item comes with plain-English reasons, including why cheaper options were rejected |

## Limits
There was no real utility data, so the fleet is synthetic. CNAIM's own calibration tables come from GB
failure history and don't carry over to an Indian network, so the scale constants and multiplier sizes here
are reasoned assumptions on CNAIM's structure. A few thresholds (oil quality, battery, thermography,
the furan–DP formula) were taken from secondary sources and are marked "approx." in the app; they should be
checked against the standards before real use.

## Sources
Primary sources consulted (some through excerpts or abstracts):
1. Ofgem, *DNO Common Network Asset Indices Methodology*, v2.1 (2021). https://www.ofgem.gov.uk/sites/default/files/docs/2021/04/dno_common_network_asset_indices_methodology_v2.1_final_01-04-2021.pdf
2. Utiligize, *CNAIM* R package: source code and reference manual. https://github.com/Utiligize/CNAIM · https://cran.r-project.org/web/packages/CNAIM/refman/CNAIM.html
3. IEEE PES Transformers Committee, Insulating Fluids Subcommittee minutes (2012), reproducing the IEEE C57.104-2008 Table 1 limits. https://grouper.ieee.org/groups/transformers/meetings/S2012-Nashville/Minutes/S12-Fluids.pdf
4. IEEE C57.104-2019 standard page (replaces the 2008 edition). https://standards.ieee.org/ieee/C57.104/7476
5. ABB, *Applying dissolved gas analysis to distribution transformers* (white paper). https://library.e.abb.com/public/583b157139b358c485257c2300640110/Applying%20DGA%20to%20Distribution%20Transformers(4)%20.pdf
6. B. Das and L. Cheim, "Transformer assessment using health index – Part I", *Transformers Magazine* 7(4), 2020. https://hrcak.srce.hr/file/358149
7. M. A. Cinar, "Modified dissolved gas analysis scoring approach for transformer health evaluation considering delta and rate values of dissolved gases in mineral oil", *Energies* 17(16), 2024. https://doi.org/10.3390/en17164161
8. Endeavour Energy, *Asset Risk Model Framework*, November 2022 (submission to the Australian Energy Regulator). https://www.aer.gov.au/system/files/Endeavour%20Energy%20-%2010.22%20Asset%20Risk%20Model%20Framework%20-%20November%202022%20-%20Public.pdf
9. *Power Transformer Health Index and Life Span Assessment: A Comprehensive Review of Conventional and Machine Learning based Approaches*, arXiv 2504.15310. https://arxiv.org/pdf/2504.15310

Used through secondary sources (to be checked against the originals):
10. X. Chendong, "Monitoring paper insulation ageing by measuring furfural contents in oil", 1991 (furan–DP correlation).
11. IEC 60422, *Mineral insulating oils in electrical equipment: supervision and maintenance guidance*.
12. IEEE 450, *Maintenance, testing and replacement of vented lead-acid batteries for stationary applications*.
13. ANSI/NETA MTS, *Standard for Maintenance Testing Specifications* (thermography ΔT bands).
