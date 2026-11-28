# AI note

## Which parts AI produced
I built this project with **Claude** (Anthropic) in a single working session. Claude produced:
- the research: finding the sources, reading the CNAIM source code and the IEEE working-group minutes;
- the method design, based on CNAIM;
- all backend code (`config.py`, `scoring.py`, `planner.py`, `db.py`, `seed.py`, `main.py`), the synthetic
  data set and the 44 tests;
- the React frontend;
- first drafts of every document, including the README, research note, design decisions and this note.

## What I decided
- Which build to do: #2, the Asset Inventory Planner, out of the three options.
- The stack: a Python (FastAPI) backend and a React frontend. Claude had offered Streamlit as a faster
  option; I chose React.
- No deployment: a local run with a README instead.
- Where it lives and how it is delivered: my GitHub repository.

## How it was checked
These checks were run by Claude during the build:
- **Formulas checked against the method's source code, not against the AI's memory.** The CNAIM ageing
  curve, MMI combination, PoF polynomial and C = 1.087 were compared with the open-source CNAIM R package
  (`beta_1.R`, `initial_health.R`, `mmi.R`, `current_health.R`, `pof_transformer_11_20kv.R`).
- **DGA limits** were checked against IEEE working-group minutes that reproduce IEEE C57.104-2008 Table 1.
- **44 automated tests** (`cd backend && python -m pytest`), covering the IEEE condition boundaries, the
  masking case, irreversible paper ageing, the stale-data rule, and budget behaviour. One of them exposed a
  real flaw in the plan's headline metric (see `DESIGN_DECISIONS.md`, R3).
- **The app was run in a browser and every page inspected**, including entering a new test result and
  watching the asset move up the plan. That exposed a noisy gas-trend rule (R4) and a routing bug (R5).

## One place where I overruled it
_To be completed._
