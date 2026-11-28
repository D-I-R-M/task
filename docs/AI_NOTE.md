<!-- Anupam: fill in every [YOUR …] part yourself, from things you actually did. Delete this comment. -->
# AI note

## Which parts AI produced
I used **Claude** (Anthropic) throughout. It produced:
- the first plan of the project and the choice of CNAIM as the method;
- the backend code (`config.py`, `scoring.py`, `planner.py`, `db.py`, `seed.py`, `main.py`) and the tests;
- the React frontend;
- first drafts of the README, research note and design-decisions document.

[YOUR PART: what you wrote or changed yourself, e.g. thresholds you adjusted, wording, extra tests, features.]

## How I checked it
- **Formulas against the source code of the method, not against the AI's memory.** The CNAIM ageing curve,
  MMI combination, PoF polynomial and C = 1.087 were checked against the open-source CNAIM R package
  (`beta_1.R`, `initial_health.R`, `mmi.R`, `current_health.R`, `pof_transformer_11_20kv.R`).
- **DGA limits** were checked against IEEE working-group minutes that reproduce IEEE C57.104-2008 Table 1.
- **44 automated tests** (`python -m pytest`), including tests for IEEE condition boundaries, the masking
  case, irreversible paper ageing and budget behaviour. One of them found a real flaw in the plan metric (see
  DESIGN_DECISIONS.md, R3).
- **Ran the app and looked at every page**, including entering a test result and watching the asset move
  in the plan. That exposed the noisy DGA trend rule (R4) and a routing bug (R5).
- [YOUR PART: what you checked by hand, e.g. recomputed one asset's health and PoF on paper/spreadsheet,
  read a source, checked a threshold against your coursework or a standard.]

## One place where I overruled it
[YOUR PART. Must be a real decision you made. Write what the AI proposed, what you changed, and why.]
