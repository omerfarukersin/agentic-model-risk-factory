# Proofline · Blueprint

**Agents draft. Code proves. People sign.**

Trinity Data & AI Hackathon 2026 · Agentic model risk factory challenge
Status: **frozen for build**, after planning council rounds 1–3 · Thu 5 Nov 2026 · Submission due Sat 14 Nov, 23:59 Irish time

> **How to use this document.** This is the plan everyone builds from. §3 (Contracts) is binding: where a spec in `docs/specs/` disagrees with §3 or with `docs/DECISIONS.md`, this document and the log win. The specs keep the detail (formulas, code skeletons, scripts).

---

## 0. The one-page version

**The client problem.** A Tier-1 UK retail bank runs about 250 credit, fraud and pricing models in SAS, R and Python. Under PRA SS1/23 each one needs current documentation and independent validation. The documents are outdated, and each validation takes 8–12 weeks.

**What Proofline does.** It takes a legacy model repository (code, data and an outdated document) and runs five stages, each followed by a human gate:

| Stage | What happens |
|---|---|
| **Discover** | Builds the inventory record and proposes a tier |
| **Document** | Rewrites the documentation with every claim linked to evidence, and flags where the old document has drifted from the code |
| **Redevelop** | Rebuilds the SAS model in Python, with parity proven at four levels |
| **Validate** | Runs deterministic metrics, then an independent validator agent drafts findings |
| **Report** | Produces the SS1/23-aligned validation report, signed by a named person |

**Why it wins.** Four differentiators, each built once and thinly:
1. **Parity that explains itself.** A rebuild that fails parity gets a diagnosis and a fix proposal.
2. **Numbers only from code.** The LLM cannot type a number; placeholders insert values from evidence.
3. **Drift detection with measured recall.** We count how many planted defects the agents catch, including defects planted by an outsider.
4. **A factory that governs itself.** Our agents are tiered in the inventory, and an independent validator works behind an information barrier with named sign-off. This is SS1/23's "effective challenge", built in.

**What we will show.** Three models, one per language, and one legacy model that is a SAS PD scorecard. On camera, a literal port fails parity, the factory explains why in plain English, a named person approves the fix, and the panel turns green. Every number on screen traces to `results/kpis.json`.

**How we will build.** A thin vertical slice first (M1 end to end by Sun 8 Nov), then depth, then the pack. Total scope is about 114 person-hours, which matches capacity (D-013).

---

## 1. Scope

### 1.1 In scope (MVP, D-013)

| Brief requirement | How Proofline meets it |
|---|---|
| Document 3–5 sample models and build their inventory records | M1 (SAS), M2 (R) and M3 (Python): Discover → inventory record; Document → evidence-linked documentation and drift findings |
| Rebuild one SAS or R model in Python, with parity proof | M1: literal port → parity fails → G1 diagnosis → approved fix → L0–L4 pass (Run B). Run A (frozen coefficients) is the production candidate (D-017) |
| Auto-generate a validation report on performance, stability and fairness | Deterministic metric toolkit → RAG ratings → validator agent findings → report with placeholders, coverage appendix and named opinion |
| Humans review at each gate | Five LangGraph interrupts (G1–G5), named sign-offs, hash-chained audit log |

### 1.2 Out of scope (roadmap slide only, D-014)
- The Monitor stage and drift loop.
- M4 (pricing) and M1-V (unless we are ahead on Tue 10).
- An Azure deployment (we show a mapping slide).
- The MLflow prompt registry and DeepEval golden sets.
- Presidio and secret scanning on every payload.
- Semgrep, Bandit and Prompt Shields.
- Reviewer-attention analytics and the second-approver leniency flow.
- Metrics outside the core set.
- Intersectional heat-maps and joint proxy models.
- A custom LaTeX report template.
- More than three UI pages.

---

## 2. Architecture (MVP)

```mermaid
flowchart LR
  subgraph IN[Legacy repo: M1 SAS · M2 R · M3 Python]
    C[Code] --- D[Data + dictionary] --- O[Outdated document]
  end
  IN --> DISC[Discover\ninventory draft + tier proposal]
  DISC --> G1{{G1 · MD confirms facts\nIV approves tier + thresholds hash}}
  G1 --> DOCU[Document\nevidence-linked doc + drift findings]
  DOCU --> G2{{G2 · MD approves}}
  G2 --> RED[Redevelop\nliteral port → parity → G1 detector\n→ LLM diagnosis + patch]
  RED --> G3{{G3 · MD approves fix + parity}}
  G3 --> VAL[Validate\ndeterministic metrics + RAG]
  VAL --> CH[Validator agent\ndraft findings + SS1/23 tags]
  CH --> G4{{G4 · IV confirms findings\nwrites opinion ≥ code floor}}
  G4 --> REP[Report\nplaceholders → values · coverage · checker]
  REP --> G5{{G5 · Approver releases}}
  G5 --> INV[(Inventory · MLflow · audit log)]
```

### 2.1 Product agents (five LLM agents)

| Agent | LLM does | Code does | Tier (C12) |
|---|---|---|---|
| Discover | Drafts at most 10 inventory fields (purpose, use, limitations) | Regex/AST extraction of language, target, inputs and entry point; deterministic tiering | 2 |
| Document | Writes 6 documentation sections and the drift findings, citing evidence | Extracts variables and transforms; diffs the code against the old document | 2 |
| Redevelop | Plain-English diagnosis and a patch proposal after a parity failure | **Literal port**, sandboxed runs, parity L0–L4, detectors G1/G4/G5/G7/G9 | 1 |
| Validator | Drafts finding text and SS1/23 clause tags from the evidence | Computes RAG ratings, severity mapping and the opinion floor | 1 |
| Report writer | Writes the executive summary and a few paragraphs using placeholders | Renders tables, inserts values, runs the free-digit check, builds the coverage appendix | 2 |

### 2.2 Deterministic core

- Repo scanner and extractors.
- The literal porter.
- The parity engine and detectors.
- The metric toolkit, with thresholds in `thresholds.yaml` and `parity.yaml`.
- The evidence store, `{{E:…}}` renderer and free-digit checker.
- A typed `PromptBuilder` that sends no rows.
- The Seatbelt sandbox runner, with an AST import allow-list, timeouts and iteration caps.
- The hash-chained audit log.
- The LLM gateway with record/replay cache and cost ledger.
- The KPI aggregator.

### 2.3 UI (Streamlit, three pages)
1. **Run:** gate panel with evidence chips, plus the parity panel.
2. **Validation and Report:** metric tiles, findings, opinion, the report with clickable evidence, and the coverage appendix.
3. **Inventory:** the models, an **AI agents** tab (agent cards with live metrics) and KPI tiles.

Detail lives in spec 00 (amended per §3), and the Azure mapping is in spec 00 §12.

---

## 3. Contracts (frozen, D-016)

These are binding for code, prompts, tests, docs and slides.

| # | Contract | Definition |
|---|---|---|
| **C1** | Names | Repo `proofline`; Python package and CLI `mrf`; model keys `m1`, `m2`, `m3`, each with `inventory_id` (e.g., `CR-PD-0001`) |
| **C2** | Stages and gates | Discover → **G1** (two sign-offs: MD confirms the facts; IV approves the tier and the `thresholds.yaml`/`parity.yaml` hash) → Document → **G2** (MD) → Redevelop → **G3** (MD, named) → Validate + Validator → **G4** (IV; the name must differ from G3; blocks on any open High or Critical finding) → Report → **G5** (Approver). Gate decisions travel as `model_dump()` dicts through `Command(resume=…)` |
| **C3** | Roles | MD = model developer, IV = independent validator, AP = approver. We disclose this as **role-play by the team**, with separation enforced in code (distinct names at G3 and G4) |
| **C4** | Finding severity | `Critical`, `High`, `Medium`, `Low`, `Observation` |
| **C5** | Opinions | `fit_for_use`, `fit_with_conditions`, `fit_for_restricted_use`, `not_fit`. Code computes a **floor** from the findings the IV has confirmed: any Critical → `not_fit`; any High → at best `fit_with_conditions`. The validator agent never proposes an opinion. The IV writes it, and it can never be more lenient than the floor |
| **C6** | Coverage | Labels `Evidenced`, `Partial`, `Gap`, `N/A`, `Out of factory scope`. Coverage % = Evidenced ÷ (all − N/A − Out of scope), and the denominator is always shown. We use a static 45-item SS1/23 mapping, of which 16 documentation items and about 10 validation items are assessed. The wording is always "supports SS1/23 evidence", never "compliant" |
| **C7** | Evidence | ID `E-<run>-<TYPE>-<SLUG>`; types `CODE`, `DOC`, `DATA`, `MET`, `PLOT`, `PAR`, `TEST`, `APPROVAL`, `FC`. In text, `{{E:<TYPE>-<SLUG>}}` inserts the value plus a footnote (numbers), and `[E:<TYPE>-<SLUG>]` cites a non-numeric claim. The run ID is implicit |
| **C8** | Free-digit rule | Any digit in generated text that is not a placeholder is blocked, except for: clause references, section numbers, dates and years, IDs and labels (Tier 1, L1–L4, G1–G5, M1, D-0xx) |
| **C9** | Data splits | `dev`, `holdout`, `oot`. M1's `oot` is a **synthetic covariate shift**, always labelled as such and footnoted wherever its Gini appears. M3's VAL maps to `holdout` |
| **C10** | Parity | **L0** per-row WoE · **L1** coefficients (rtol 1e-6, atol 1e-6) · **L2** probabilities (≤1e-6, or the export precision via DECISIONS) · **L3** points (identical except listed rounding ties) · **L4** decisions (100%). **Run B** (agent re-estimation) is the loop and the demo; **Run A** (frozen coefficients) is the production candidate and a harness test (D-017). Detectors implemented: G1, G4 (including SAS missing-as-smallest), G5, G7 and G9. The catalogue `gotchas.md` documents G1–G12; additions are deferred |
| **C11** | Protected attributes | SEX or nationality as a model input → **Critical**. A proxy flagged by FAIR-06 → High. AGE used directly on a Tier 1 model → **Medium** plus OWNER INPUT (age is permitted with justification under Equality Act Sch. 3 para 20A). Marital status is a **proxy**, not a protected attribute, for services (s.28(1)(b)). The faithful rebuild keeps the champion's inputs, including `W_AGE`. Challengers use the champion's source columns and never SEX, MARRIAGE or EDUCATION; a test enforces this |
| **C12** | Agent tiers | Redevelop and Validator are Tier 1; Discover, Document and Report writer are Tier 2. Rule: any LLM or agentic method sets complexity to 3 |
| **C13** | LLM payloads | Only code, schemas and aggregates with **min_cell 20**. Data profiles show the 1st and 99th percentiles, not min/max. Built by the typed `PromptBuilder`; every payload is logged in the outbound ledger; a secrets regex runs; fictional names are not redacted |
| **C14** | Audit | One append-only, hash-chained table in `factory.db`, exported to `runs/<id>/audit.jsonl`. Each approval stores the name, role, decision, time spent and edit diff |
| **C15** | KPIs | Single source `results/kpis.json`, with separate denominators (D-021) |
| **C16** | Legacy files | Spec 02 is the source of truth for M1: 12 WoE inputs, cut-off drift 540 vs 520, last validated 2019-03-14, `code/m1_pd_scorecard.sas`, `docs/legacy_model_doc.md`. `model.yaml` has **no `notes` field** (`extra="forbid"`). Answer keys live in `tests/fixtures/drift/`. The R twin lives in `scripts/baselines/` |
| **C17** | Thresholds | `thresholds.yaml` and `parity.yaml`. Every value is labelled (R) rule of thumb, (S) statistical convention or (J) our judgement. They are hashed and approved at G1 **before** any results exist, and changing one needs a DECISIONS entry |

---

## 4. Data and legacy portfolio (MVP)

| Key | Legacy model | Data (licence) | Language | Role | Planted defects |
|---|---|---|---|---|---|
| **m1** | Credit-card behavioural PD scorecard, 12 WoE inputs | UCI 350 Taiwan default, 30,000 rows (CC BY 4.0) | **SAS** | Rebuild and parity demo; full validation report | 6, including AGE as a direct input, an undocumented 15% COVID overlay (expired Dec 2021, flips 897 decisions), and cut-off drift |
| **m2** | Application scorecard | UCI 573 South German Credit (CC BY 4.0) | **R** | Documentation and drift; a planted leak column; outsider held-out set | 4, including the leak (Gini 0.79 with it, 0.63 without) |
| **m3** | Card fraud gradient-boosting model | ULB credit-card fraud (ODbL + DbCL), real time split | **Python** | Documentation; prompt-injection test | 3, including the injection comment |
| — | Negative control | M4-style offset vs weights (mathematically equivalent) | — | Must **not** be flagged | 1 |

**Supporting work:**
- **Download scripts** with pinned hashes are in `data/get_data.py`. The prepared M1 CSV and the replay cache are committed, so a fresh clone works (CC BY 4.0 permits this with attribution).
- **Baselines:** SAS ODA for M1, labelled "generated by SAS software"; the R twin becomes the baseline of record if SAS is not ready by Sat 7 Nov 12:00 (D-022). Baselines are exported with `BEST32.` and frozen with `SHA256SUMS` and `RUNINFO.yaml`.
- **The outsider set:** a classmate or mentor plants 5 defects in a copy of M2. We run it once and report recall and precision, misses included (D-021).
- Detail: spec 02 (datasets, code skeletons, seeds, procedures). Spec 01's M1 example values are illustrative only.

---

## 5. Validation approach

**Core metric set** (IDs from spec 01 §5; anything else is cut, D-014):

| Area | Metrics |
|---|---|
| Data | DQ-01 schema and codes |
| Discrimination | DISC-01 AUC and Gini (with bootstrap CI), DISC-03 KS |
| Calibration | CAL-02 Brier and BSS, CAL-04 Jeffreys test, CAL-05 calibration-in-the-large. CAL-01 Hosmer–Lemeshow is reported for information only, with its large-n caveat |
| Stability | STAB-01 PSI, STAB-02 CSI |
| Back-testing | BT-01 out-of-sample; BT-02 on the *synthetic* OOT sample, labelled, plus a Medium finding "no genuine out-of-time data" |
| Benchmark | BENCH-01 gradient-boosting challenger (feature rule C11) |
| Explainability | EXPL-01 information value, EXPL-02 signs and monotonicity, SENS-02 monotonicity |
| Fairness | FAIR-02 equal opportunity difference, FAIR-03 and FAIR-04 disparate and adverse impact ratios (0.80 red line), FAIR-05 within-group calibration, FAIR-07 direct use as input. Groups need n ≥ 100 and ≥ 20 defaults, with bootstrap CIs. Plus a **simple refit without AGE** to show the trade-off, and the PMA impact with and without the overlay |

**Findings and opinion.**
- RAG ratings come from code against the approved thresholds, and severity follows from them deterministically.
- The validator agent writes the finding text and the SS1/23 clause tags, and may propose qualitative findings.
- The IV confirms or edits each finding. The opinion floor follows C5.

**The report.**
- Jinja2 renders Markdown and HTML; pandoc's default PDF is optional.
- The executive summary and a few narrative paragraphs come from the LLM, using placeholders only.
- Every table is rendered from data.
- The coverage appendix comes from the static mapping (C6).

---

## 6. Responsible AI essentials

| Risk | Control we build (and show) |
|---|---|
| Invented or swapped numbers | Placeholders (C7), the free-digit checker (C8) and 20 seeded wrong-number tests |
| Biased models slipping through | FAIR core set (§5), C11 severities, the AGE refit, and a protected-feature test on challengers |
| Data leakage to LLM providers | The typed `PromptBuilder` (C13), the outbound ledger and the secrets regex; all data is public or synthetic |
| Prompt injection via code comments | Untrusted content is delimited; the M3 seed plus 2 variants as tests; tool allow-lists; iteration caps |
| Unsafe code execution | macOS Seatbelt sandbox (tested on our Mac), `env -i`, `python -I`, AST import allow-list and timeouts |
| "AI checks AI" collusion | Deterministic RAG; the validator works from whitelisted evidence behind an information barrier (canary test); a named IV different from the MD; a second model provider when approved (D-020) |
| Automation bias at the gates | Evidence chips, flagged items shown first, no "approve all", a rationale required for Amber and Red, and the opinion field starts empty |
| Over-claiming in the pitch | The claims policy in §9.4 |

**Legal context** (as context, not legal advice):
- SS1/23 never names AI. Its model definition (1.1(a)) and its vendor-model principle (2.6) cover our agents, which is the basis for registering them in the inventory. The PRA's AI roundtable material (Nov 2025, Feb 2026) is our regulator citation.
- Equality Act: age exception in Sch. 3 para 20A; marriage excluded for services by s.28(1)(b).
- The FCA Consumer Duty on "systematically poorer outcomes" (cite the APM 2025 PDF).
- UK GDPR Arts 22A–22D, in force 5 Feb 2026.
- The EU AI Act's high-risk duties for credit scoring apply from 2 Dec 2027.
- Detail: spec 03. The one-page note starts from spec 03 §7 and is updated with real results.

---

## 7. LLM plan (D-020, D-027)

| Role | Provider and model | Status |
|---|---|---|
| Builder agents `strong` and `coder` | Google Gemini `gemini-3.5-flash` (served as 3.6-flash on 5 Nov; we record the served version) | ✅ Tested on 5 Nov |
| Builder agent `fast` | `gemini-3.5-flash-lite`, also the fallback when 3.5-flash returns 503 or 429 | ✅ Tested on 5 Nov |
| Upgrade | `gemini-3.8-flash`. The free tier currently returns 503 under high demand, so only with billing | ⏳ Only if billing is enabled |
| Validator agent | A non-Google model via OpenRouter ($10 credit, training-excluded providers); otherwise local Ollama 8–14B; otherwise Gemini with the wording softened | ⏳ Needs team approval for $10 |
| Azure OpenAI | Student subscription has no model quota, so it is closed for the build; it stays on the target-architecture slide | ❌ Closed (D-027) |
| Final recorded runs | Optional Gemini billing with a €10–20 cap, for rate limits | ⏳ Decide by Fri 12:00 |

- **Reproducibility:** record mode during the build. **Replay mode** for CI, the video and the finale, disclosed on screen. Reasoning models may ignore temperature, so the replay cache is what guarantees identical runs.
- **Agent cards** record the provider, the pinned model ID, the served `modelVersion` and the prompt version.

---

## 8. How we build: the development orchestration

```mermaid
flowchart TB
  subgraph DAY[Daily loop]
    P[PLAN.md checkpoint] --> B[Build\nskills + specialist agents]
    B --> T[Tests in replay mode]
    T --> R[Review agents on risky changes]
    R --> U[Update PLAN ✓ · DECISIONS · AI_USAGE]
  end
  BIG[Big decision?] -->|yes| PC[planning-council skill\npropose → challenge → resolve]
  PC --> DEC[(DECISIONS.md)]
  SUB[Fri 13: pre-submission] --> SP[submission-pack skill\nexl-jury · rai-reviewer · fact-checker]
```

| Helper | Use it when |
|---|---|
| Skill `parity-check` (+ agent `parity-engineer`) | Building or debugging the rebuild and the parity tests |
| Skill `add-legacy-model` | Creating M1–M3, the outsider set, or a provided-code drop-in |
| Skill `ss123-report` (+ agent `mrm-validator`) | Templates, the report, coverage, the checker; reviewing outputs as a bank validator would |
| Agent `rai-reviewer` | Before merging anything that touches LLM calls, data or code execution |
| Agents `devils-advocate`, `fact-checker`, `jury`, `research-scout` | Stress-tests, claim checks, scoring and finding resources |
| Skill `planning-council` | Any decision that costs more than half a day or changes what the judges see |
| Skill `submission-pack` | Every deliverable, and the Fri 13 review |

**Definition of done:**
- Tests pass in replay mode.
- Evidence IDs are emitted.
- The audit log is written.
- The docs are updated.
- Notable AI help is logged in `docs/AI_USAGE.md`.

---

## 9. Pitch and submission strategy

### 9.1 Identity
- **Name:** Proofline.
- **Tagline:** *Agents draft. Code proves. People sign.*
- **Positioning line:** *"Migration tools move the code. Proofline gets the model signed off."* We present it as the independent, second-line lane alongside migration and model-development tools, never as a rival (D-019).

### 9.2 Business case (D-018)
- The notebook computes tier-weighted validator effort at £500/day (range £400–£700) and subtracts a cost side that includes validating Proofline's own Tier 1 agents.
- The anchor is the re-validation spike a SAS exit creates.
- The slide title shows a range; the indicative figure is ~£1.25m gross, with the notebook deciding the final numbers.
- It closes with a 90-day pilot attached to a migration wave, run in shadow mode, with a go/no-go threshold.
- Vendors' marketing figures are never used to support our assumptions.

### 9.3 Demo design (D-015)
1. Open on the real product within 5 seconds.
2. **Business finding first:** the document says no adjustments, but the code still applies a 15% COVID overlay that should have expired in Dec 2021, and it flips 897 decisions.
3. **The parity moment:**
   - the literal port fails;
   - we show the decisions it would have reversed;
   - the deterministic G1 signature appears, with the plain-English diagnosis citing the SAS log;
   - a named approval at G3;
   - L0–L4 turn green.
4. Validation: the age findings (direct use is Medium; the disparity follows the thresholds) and the opinion floor.
5. Close on the inventory with the AI agents tab and the KPI tiles.

We say "replay mode" and "planted test" out loud. The finale format we recommend is pitch → 5-minute live demo → pitch (spec 04 §6).

### 9.4 Claims policy (the jury's red flags, made rules)
1. Every number traces to `kpis.json` or a run ID. No unfilled placeholders anywhere.
2. Recall always states who planted the defects and who scored them.
3. Coverage % always shows its denominator.
4. No feature appears in the video unless it is in the repo.
5. Separation of duties is called role-play, enforced by code.
6. The OOT Gini rise is footnoted as a synthetic shift.
7. Other vendors' products are described exactly as their makers describe them.
8. Every owner can explain their area in 60 seconds (D-025).

### 9.5 The pack
- A deck of at most 10 slides (spec 04 §4, updated per D-018 and D-019).
- A video of at most 2:55.
- A README that works from a fresh clone, with an "AI usage" section and a leaders' glossary.
- A one-page architecture diagram and a one-page Responsible AI note.
- The email goes out **by Sat 14 Nov, 18:00** (skill `submission-pack`).

---

## 10. Top risks

| Risk | Mitigation | Trigger |
|---|---|---|
| Free-tier rate limits during record runs | Replay cache; a Gemini billing cap of €10–20 | Fri 6, 12:00 |
| No SAS ODA access in time | The R twin becomes the baseline of record, disclosed | Sat 7, 12:00 |
| Scope slips | Dated cut-lines in `PLAN.md` §3 | Every evening at 20:00 |
| Integration late | Thin slice by Sun 8, 20:00 | Sun 8 |
| Live demo failure | Replay mode, a recorded fallback video, a second-Mac dry run | Mon 9 |
| Team can't explain the depth | 60-second drills and a leaders' glossary | Thu 12 – Fri 13 |

---

## 11. Document map

| Document | Purpose |
|---|---|
| `docs/BLUEPRINT.md` | This plan: scope, architecture, **contracts** |
| `docs/PLAN.md` | Day-by-day tasks, owners, checkpoints, cut-lines |
| `docs/DECISIONS.md` | Every decision and its reason (D-001 onwards) |
| `docs/specs/00–04` | Detail: architecture · validation and SS1/23 · data and legacy models · Responsible AI · pitch and submission |
| `research_notes/` | Background research with sources |
| `docs/RULES.md` | The rules every change follows |
