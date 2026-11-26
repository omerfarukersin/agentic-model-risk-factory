# Proofline platform: from a demo to a tool that maintains a model repo

**Status:** draft for team review, 12 Nov 2026. A prototype is built on branch `anayaanj/platform` (§8); nothing is
decided until the team signs off. **Owner:** to assign.

This draft reverses part of D-014 (Monitor stage, Azure, MLflow registry, extra UI pages were cut). It needs a team
decision, recorded in `docs/DECISIONS.md`, before any build starts.

## 1. Goal

A bank points Proofline at its GitHub repo of models. Proofline keeps an inventory of every model, runs the five
stages when a model changes or falls due, records the evidence in MLflow, and shows the health of each model and of
the portfolio. People still sign every gate.

## 2. What we reuse

| Exists today | Where | Used for |
|---|---|---|
| Model manifest (`model.yaml`) | `legacy_models/*/model.yaml`, `src/mrf/ingest/manifest.py` | The repo contract: one per model folder |
| Run start, resume and retry; SQLite checkpoints | `src/mrf/graph/runner.py` | Runs triggered by the dashboard, a PR or a schedule |
| Thresholds, tolerances, LLM roles, agent cards | `config/*.yaml` | Defaults that a repo's settings override |
| Optional MLflow tracing | `src/mrf/tracing.py` (`MRF_TRACING=1`) | Extended into run logging and the registry |
| Streamlit app, three pages | `app/` | Adds a Portfolio page |
| Tier rule, severities, opinion floor | `src/mrf/schemas.py`, `src/mrf/stages/validate.py` | Health score inputs; tier-based test profiles |

## 3. Architecture

```
 Model repo (GitHub)                    Proofline                              MLflow
 ┌─────────────────────────┐  scan      ┌──────────────────────────┐  log     ┌──────────────────────┐
 │ proofline.yaml          │ ─────────▶ │ Connector → Inventory    │ ───────▶ │ Experiment per model │
 │ context/global.md       │            │ Settings + Context       │          │ Runs: params,        │
 │ context/<stage>.md      │  PR / cron │ Pipeline (5 stages,      │          │  metrics, artefacts  │
 │ rules/*.yaml            │ ─────────▶ │  5 gates, unchanged)     │          │ Registry: rebuilt    │
 │ models/<id>/model.yaml  │            │ Health score             │ ◀─────── │  model, alias        │
 │ models/<id>/context.md  │ ◀───────── │ Dashboard (Portfolio)    │  read    │  "validated" after G5│
 └─────────────────────────┘  PR comment└──────────────────────────┘          └──────────────────────┘
                                                                     local SQLite, or Azure ML (URI swap)
```

## 4. Components

### A. Repo connector and inventory
- Reads a local clone or a GitHub URL (cloned read-only). Finds every `models/*/model.yaml`.
- Inventory per model: id, name, language, owner (claimed), computed tier, status, last run, last opinion, next
  revalidation, open findings, pending gate.
- Status comes from runs on disk and MLflow, never from the claimed fields.
- **MVP:** local path. **Later:** GitHub URL, GitHub App. **Size:** S–M.

### B. Settings (`proofline.yaml`)
```yaml
llm:
  provider: gemini            # later: azure_openai
  roles: {fast: gemini-3.5-flash-lite, strong: gemini-3.5-flash}
stages:
  monitor: false
profiles:                     # tests per tier (H)
  tier_1: full
  tier_2: core
  tier_3: light
thresholds:                   # overrides config/thresholds.yaml
  - key: fairness.air_red
    value: 0.80
    decision: D-0XX           # required when an override loosens a threshold (docs/RULES.md rule 5)
```
- Code refuses a loosening override without a decision reference. Settings are hashed into the run's evidence and
  audit log.
- **MVP:** file plus validation. **Later:** edit in the app. **Size:** S.

### C. Context and business rules
Two kinds, kept apart:

| Kind | Files | Goes to | Can it change a number or a severity? |
|---|---|---|---|
| Context (words) | `context/global.md`, `context/<stage>.md`, `models/<id>/context.md` | The agents' prompts, wrapped as untrusted data like the legacy files | No. The fact-checker still applies |
| Business rules | `rules:` in `proofline.yaml` | Code, as extra rules | Yes, only stricter than our defaults |

Example rule: `drift_severity: {variables: High}`. The validator agent never receives `models/<id>/context.md`: the
model owner writes it, so it stays on the developer side of the information barrier.
- Context and rules are hashed into evidence, so the report shows which version was used.
- **MVP:** global and per-model context, plus one rule type (adjustment age). **Size:** M.

### D. Dashboard and health score
New **Portfolio** page: one row per model, filters by tier and status, and a process view of who each pending gate
waits on.

Health is shown as components, each Red, Amber or Green, rolled up as "worst of". There is no opaque weighted number.

| Component | Green | Amber | Red |
|---|---|---|---|
| Validation current | Next revalidation more than 90 days away | Within 90 days | Overdue, or never validated |
| Documentation | No open drift items | Open Medium or Low | Open High or Critical |
| Findings | None open above Low | Open Medium | Open High or Critical |
| Opinion | Fit for use | Fit with conditions | Restricted, or not fit |
| Parity (if migrated) | All levels pass | Not run | A level fails |
| Governance | All gates signed | A gate pending | Run escalated |
| SS1/23 coverage | Shown as a count of evidenced items out of assessable items, never rated |

- **MVP:** Portfolio page from runs on disk. **Size:** M.

### E. MLflow, then Azure ML
- One experiment per model. Each Proofline run logs:
  - params: tier, settings hash, context hash, tolerances
  - metrics: Gini, KS, PSI, fairness ratios, parity results by level
  - artefacts: report, model document, parity table, findings, audit log
  - tags: opinion, gate status, signers' roles (never names)
- The rebuilt Python model is registered. Alias `validated` is set only after G5 approves; any change to the model
  removes it.
- **Azure ML:** its workspaces serve the MLflow API, so the move is a tracking URI change. Azure also gives compute,
  managed identity and Azure OpenAI (a bank-hosted model, which closes the provider gap in the RAI note).
- **Why:** the brief names Azure ML and MLflow; the registry turns the gates into a release control, not only a
  record.
- **MVP:** local MLflow logging and registry. **Later:** Azure ML workspace. **Size:** M.

### F. GitHub integration
- **Action on PR:** a PR that touches `models/<id>/` runs Discover and Document in replay or live mode, posts the drift
  items as a comment, and fails the check on a High item.
- **Gates as PR reviews (later):** CODEOWNERS maps roles to people; identities are authenticated, so G3 ≠ G4 is
  checked against real accounts.
- **MVP:** a script the Action calls, run locally. **Size:** M. Gates as reviews: L.

### G. Monitoring trigger (light)
- Reads a monitoring file per model (PSI, Gini over time). A breach of the thresholds reopens Validate.
- Uses the bank's monitoring, it does not build one (ROADMAP §0).
- **Size:** M.

### H. Tier-based test profiles
- Tier 1 runs the full suite, Tier 2 core, Tier 3 light. Closes the SS1/23 gap "depth of review set by tier".
- **Size:** S–M.

## 5. Risks

- **Replay cache.** Any change to a prompt (context, settings, model choice) changes the replay key. The demo would
  need a new recording against the Gemini free-tier quota. Keep context out of the demo models' prompts until
  re-recorded, or record once at the end.
- **Test suite.** 600+ tests and golden snapshots must stay green. New features go behind flags, off by default.
- **Scope.** Submission is 14 Nov. Build only what the demo and the deck need; the rest is the finale story.
- **Team agreement.** D-014 cut part of this. Run it through `planning-council` and record the decision.

## 6. Proposed decisions (pending team sign-off)

| # | Question | Proposal |
|---|---|---|
| 1 | Scope by 14 Nov | A (local path), B, C, D, E (local MLflow) |
| 2 | Scope by 24 Nov | F (PR Action, drift comment), H, Azure ML workspace |
| 3 | Roadmap only | G, gates as PR reviews, GitHub App |
| 4 | Health | Components, worst-of roll-up |
| 5 | Gates | Keep the app forms |
| 6 | Example repo | A separate demo repo; `legacy_models/` and its tests stay as they are |

## 7. Build order

Each step ships on its own, behind a flag, with tests green in replay mode.

1. Demo repo layout and the connector (A), with `proofline.yaml` validation (B).
2. MLflow run logging and the registry (E).
3. Portfolio page and health components (D).
4. Context and rules (C), then one re-recording of M1 with context on. If the quota or time runs out, C ships
   without changing the recorded demo, and the deck shows it on a non-demo model.

## 8. Built on branch `anayaanj/platform` (12 Nov)

| Item | Where | Status |
|---|---|---|
| A. Repo connection | `MRF_MODEL_REPO`, `config.models_dir()`, `config.data_root()` | Built. M1, M2 and M3 replay from the demo repo with no re-recording |
| B. Settings | `src/mrf/repo/settings.py` | Built: LLM roles, threshold overrides with a decision ID, revalidation policy, rules. Hashed into the G1 config hash |
| C. Context and rules | `src/mrf/repo/context.py`, `PromptBuilder.context()`, `document._bank_floor()` | Built. Recorded as `DOC-CONTEXT-*` evidence with its hash. Not in the replayed demo (it changes prompts) |
| D. Portfolio page | `app/views/portfolio.py`, `src/mrf/repo/health.py` | Built: worst-of health, pending gate and who it waits on |
| E. MLflow | `src/mrf/repo/registry.py`, `mrf mlflow-sync` | Built: one experiment per model, a version per completed run, alias `validated` only after G5 and not "not fit". Local SQLite; Azure ML is a URI change, not tested |
| Demo repo | `../proofline-demo-bank` (local git repo, not pushed) | M1 to M3, `proofline.yaml`, `context.example/` |
| Tests | `tests/repo/` | 22 tests |

Try it:

```bash
export MRF_MODEL_REPO=../proofline-demo-bank
uv run mrf models
uv run mrf run --model m1 --mode replay --approvals tests/fixtures/approvals/m1_demo.yaml
uv run mrf mlflow-sync
uv run streamlit run app/streamlit_app.py      # Portfolio page
uv run mlflow ui --backend-store-uri sqlite:///mlflow.db
```

### Choices made while building, for the team to confirm

1. **Documentation health:** Green once G2 approves the regenerated document; the old document's drift is shown
   as what it replaced. Red while High drift waits for G2.
2. **Revalidation policy:** no default in Proofline. The bank sets months per tier in `proofline.yaml`; without it the
   component is N/A. The demo repo uses 12, 24 and 36 months, labelled as demo values.
3. **Context is untrusted data**, not trusted instructions, so the injection defences still apply.
4. **Rules live in `proofline.yaml`**, not a `rules/` folder: one file, one hash.
5. **MLflow alias:** `validated` for every opinion except "not fit". Restricted use still gets the alias, with the
   opinion as a tag.
6. **MLflow artefacts** include the model folder (code, document, baseline). Signers' names are not sent.

### Known gaps

- Runs from different repos share `runs/`. `run.json` records the repo's folder name, and the Portfolio page shows
  only the connected repo's runs; two repos with the same folder name would mix.
- `parity.json` already stored absolute paths before this branch (baseline and config file paths).
- One golden-snapshot test fails on this machine on `main` too (last-digit differences in M1's report).

## 9. Web app (React + FastAPI), alongside Streamlit

The Streamlit app stays as the fallback: the video, the README images and its tests use it.

| Part | Where |
|---|---|
| API | `src/mrf/api/app.py`: the same runner, gate rules, health, registry and settings code as the CLI. Localhost only, no login |
| Frontend | `web/` (Vite, React, TypeScript, React Router): Portfolio, model detail, runs, gate sign-off, report and evidence, settings and context |
| Tests | `tests/api/` |

Run it:

```bash
cd web && npm install && npm run build && cd ..
MRF_MODEL_REPO=../proofline-demo-bank uv run mrf serve     # http://127.0.0.1:8000
# while editing the frontend: uv run mrf serve, and in web/: npm run dev (forwards /api)
```

What it adds over the Streamlit app: the portfolio matrix, a page per model (health, drift register, findings,
inventory, MLflow versions, runs), editing settings and context with validation, and the sign-off time a reviewer
spends at a gate (sent as `seconds_spent`, so a real sign-off can feed the review-time KPI).

To decide: FastAPI and uvicorn come in through MLflow today. Declare them in `pyproject.toml` with the team's `uv`
version (a local `uv lock` here rewrote the whole lock file's format).
