# 00 · System architecture and agent design

**Status:** Round 1 draft (proposer: coordinator) · **Date:** Thu 5 Nov 2026 · **Owner role:** Agent engineer

> **Binding amendments after council Round 3 (5 Nov 2026).** Where this spec conflicts with [`../BLUEPRINT.md`](../BLUEPRINT.md) §3 or [`../DECISIONS.md`](../DECISIONS.md), those win.
> - **§4 and §8:** the validator agent **never proposes an opinion**. Code computes the opinion floor from the findings the IV has confirmed, and the named IV writes the opinion (C5). There are five severity levels (C4) and four opinion categories (C5).
> - **§5:** add the `DOC` evidence type (C7).
> - **§6:** numbers enter generated text **only as `{{E:<TYPE>-<SLUG>}}` placeholders**, rendered by code. A free-digit checker with an allow-list replaces matching with rounding (C7, C8).
> - **§7:** Redevelop starts with a deterministic **literal port**. Run B (re-estimation) is the agent loop and the demo; **Run A (frozen coefficients) is the production candidate** (D-015, D-017).
> - **§9:** Gemini is primary: `gemini-3.5-flash` and `gemini-3.5-flash-lite`, with the served version recorded. Reasoning models may ignore temperature, so record/replay is what guarantees reproducibility (D-027).
> - **§4 Monitor, §11, §12:** the Monitor stage is cut. The UI has **three pages** (BLUEPRINT §2.3). Azure is the production target only (D-014, D-027).
> - **§13:** the repo is named `proofline`; the package stays `mrf` (C1).
> - **§14:** the tiers are Redevelop and Validator Tier 1; Discover, Document and Report writer Tier 2 (C12).

This is the backbone the other specs plug into:
[01 validation & SS1/23](01-validation-and-ss123.md) · [02 data & legacy models](02-data-and-legacy-models.md) · [03 Responsible AI & governance](03-responsible-ai-and-governance.md) · [04 pitch, demo & submission](04-pitch-demo-submission.md)

---

## 1. What we are building

An **agentic model risk factory**. It takes a legacy model repository (SAS, R or Python code, the data, and an outdated model document) and produces the following, with a human approving each stage:

1. a tiered **inventory record**;
2. regenerated **model documentation** where every statement is linked to evidence, plus a list of places where the old document no longer matches the code (*documentation drift*);
3. a **Python rebuild** of a legacy SAS/R model with **four-level parity proof**;
4. an **independent validation report** covering performance, calibration, stability, fairness, benchmarking and sensitivity, with severity-rated findings and a validation opinion;
5. an **SS1/23 coverage matrix**, where every requirement links to the evidence that satisfies it;
6. a complete **audit trail**: who approved what, what they edited, how long it took, and what it cost.

*Stretch:* a monitoring loop that detects drift (PSI) and triggers re-validation.

**Non-goals.** We are not building a real bank integration, an authentication system, or a general SAS-to-Python transpiler. We are not giving legal advice.

## 2. Design principles

| # | Principle | What it means in code | Why the jury cares |
|---|---|---|---|
| P1 | **Numbers come from code, words come from the LLM** | Every metric comes from a deterministic Python toolkit. LLM text may only quote numbers stored in the evidence store, and a numeric fact-checker blocks any number it cannot match. | Removes the biggest GenAI risk in regulated reporting: invented figures |
| P2 | **Every claim is linked to evidence** | Generated sentences carry evidence markers such as `[E:MET-GINI-VAL]`, which render as footnotes or links. Mandatory sections with no evidence are flagged. | SS1/23 documentation must be reproducible and auditable |
| P3 | **Parity is evidence** | The rebuilt model is compared with the legacy outputs at four levels: L1 coefficients, L2 probabilities, L3 scores, L4 decisions. The parity report is stored as evidence. | Turns "we migrated it" into proof |
| P4 | **Effective challenge** | The validator agent works behind an information barrier, ideally on a different LLM, and a named human must sign off. | It mirrors SS1/23 Principle 4 (independent validation) |
| P5 | **The factory governs itself** | Our own LLM agents are registered and tiered in the model inventory, using "agent cards". | We hold the factory to the same rules it applies to bank models. That is rare and memorable. |
| P6 | **Deterministic first, LLM second** | Parsers, regex and the "gotcha catalogue" run before any LLM step. The LLM handles intent, translation and narrative. | Makes the system reliable, cheap and testable |
| P7 | **A reproducible demo** | Fixed random seeds, temperature 0, and a cache that records LLM responses and replays them on later runs. | The live demo cannot be derailed by a slow or changed LLM response |

## 3. Logical architecture

```mermaid
flowchart LR
  subgraph IN[Legacy model repo]
    A1[Code: SAS / R / Python]
    A2[Data + data dictionary]
    A3[Outdated model document]
  end
  IN --> D[Discover agent]
  D --> G1{{Gate 1 · Model owner\nconfirms inventory + tier}}
  G1 --> DOC[Document agent]
  DOC --> G2{{Gate 2 · Developer\napproves docs + drift findings}}
  G2 --> R[Redevelop agent\ntranslate → run → parity → fix]
  R --> G3{{Gate 3 · Developer\napproves rebuild + parity}}
  G3 --> T[Validation toolkit\ndeterministic metrics]
  T --> V[Independent validator agent]
  V --> G4{{Gate 4 · Named validator\nsigns findings + opinion}}
  G4 --> RP[Report builder\nSS1/23 pack · coverage matrix\nnumeric fact-check]
  RP --> REG[(Inventory + MLflow registry)]
  REG -.stretch.-> M[Monitor agent\nPSI drift]
  M -.re-validation trigger.-> T

  subgraph X[Cross-cutting services]
    E[(Evidence store)]
    AU[(Audit log)]
    L[LLM gateway\nrouting · cache · tracing]
    GR[Guardrails\nschemas · PII scan · sandbox · iteration caps]
  end
```

## 4. Stage-by-stage design

| Stage | Agent (LLM role) | Deterministic tools | Outputs, stored as evidence | Human gate |
|---|---|---|---|---|
| **Discover** | Discover agent (fast model) | File walker, language detector, extractors for `PROC LOGISTIC` / `glm()` / `.fit()`, data profiler, manifest reader (`model.yaml`) | `InventoryRecord` draft: purpose, type, language, target, inputs, owner, dependencies, proposed tier with rationale. Code map `[E:CODE-*]`, data profile `[E:DATA-*]` | **G1:** the model owner confirms the facts and the tier |
| **Document** | Document agent (strong model) | Code chunker, variable and transformation extractor, old-document differ | `ModelDoc` (methodology, variables, transformations, assumptions, limitations) and `DriftFinding[]` (old document vs code). Every sentence cites evidence. | **G2:** the developer edits and approves; edits are stored as diffs |
| **Redevelop** | Redevelop agent (strong coding model) | Python runner in a sandbox, R runner, baseline loader, **parity engine**, **gotcha catalogue** | Python model package (code and tests), `ParityReport` (L1–L4 pass/fail, diffs), iteration log | **G3:** the developer approves each proposed fix and the final parity result |
| **Validate** | none (no LLM) | Metric toolkit: discrimination, calibration, stability, fairness, benchmark challenger, sensitivity, explainability (see spec 01) | `MetricResult[]` `[E:MET-*]`, plots `[E:PLOT-*]`, each with a deterministic RAG rating | none |
| **Challenge** | **Independent validator agent** (different LLM if available) | Read-only access to the evidence store, threshold rules, SS1/23 checklist | `Finding[]` (severity, evidence, recommendation) and a proposed opinion | **G4:** the named human validator accepts or edits each finding and signs the opinion |
| **Report** | Report writer (strong model) | Jinja2 templates, pandoc/XeLaTeX, **numeric fact-checker**, coverage-matrix builder | Validation report (PDF and Markdown), SS1/23 coverage matrix, model documentation PDF, updated inventory record | **G5:** the approver releases the report |
| **Monitor** *(stretch)* | Monitor agent (fast model) | PSI/CSI on a new data batch, performance tracker | Drift alert and a re-validation ticket | The owner decides whether to re-validate |

**Routing rules.** A failed gate sends the work back to the previous agent with the reviewer's comment, at most twice. A third failure escalates to a human with a summary of the differences. Every stage writes to the audit log before and after it runs.

## 5. State and data contracts (Pydantic)

```python
class FactoryState(TypedDict):  # LangGraph state, checkpointed to SQLite
    run_id: str
    model_id: str
    stage: str
    inventory: InventoryRecord | None
    model_doc: ModelDoc | None
    drift: list[DriftFinding]
    rebuild: RebuildResult | None
    parity: list[ParityResult]
    metrics: list[MetricResult]
    findings: list[Finding]
    opinion: Opinion | None
    report_paths: dict[str, str]
    approvals: list[Approval]
    costs: list[LLMCost]
```

| Model | Key fields |
|---|---|
| `Evidence` | `id`, `run_id`, `type` (CODE, DATA, MET, PLOT, PAR, TEST, APPROVAL, FC), `source`, `locator` (file#L42-L57, metric key), `value` (JSON), `sha256`, `produced_by`, `created_at` |
| `Claim` | `text`, `evidence_ids[]`, `section`, `verified: bool` |
| `ParityResult` | `level` (L1–L4), `metric`, `max_abs_diff`, `tolerance`, `passed`, `evidence_id` |
| `MetricResult` | `id`, `name`, `dataset` (dev/val/OOT), `value`, `threshold`, `rag`, `evidence_id` |
| `Finding` | `id`, `severity` (High/Medium/Low), `title`, `description`, `evidence_ids[]`, `recommendation`, `status` |
| `Approval` | `gate`, `role`, `reviewer`, `decision`, `edit_diff`, `seconds_spent`, `comment`, `timestamp` |
| `AgentCard` | `agent_id`, `purpose`, `llm` and version, `prompt_version`, `tools`, `tier`, `owner`, `limitations`, `monitoring_metrics` |

**Evidence ID scheme:** `E-<run>-<TYPE>-<slug>`, for example `E-0007-MET-GINI-OOT`, `E-0007-CODE-m1_pd.sas#L42-57` or `E-0007-PAR-L2`.

## 6. Evidence store and numeric fact-checker (P1 + P2)

- **Storage:** an SQLite table `evidence`, with artifacts kept under `runs/<run_id>/evidence/`. The SHA-256 of every artifact goes in the audit log, so any later change is detectable.
- **Writing rule:** agents receive the evidence list (ID, name, value) and must cite IDs. They are never given raw data rows.
- **Fact-checker algorithm:**
  1. Extract every number from the generated text: integers, decimals and percentages.
  2. For each number, check it is close to the value of a cited evidence item, allowing for rounding (for example, 0.4137 shown as 41.4% or 0.41). Numbers on an allow-list pass automatically: section numbers, years, and counts from the inventory.
  3. If a number fails, send the error list back to the agent, at most twice. If it still fails, block the report and show the failures at the human gate.
  4. Log the share of numbers verified as `[E:FC-*]`. This is a KPI on our results slide.
- **Unsupported-claim detector:** any sentence in a mandatory section with no evidence marker is flagged for the reviewer.

## 7. Redevelop loop: the "wow" moment

```mermaid
sequenceDiagram
  participant RA as Redevelop agent
  participant PY as Python runner
  participant PE as Parity engine
  participant GC as Gotcha catalogue
  participant H as Developer (Gate 3)
  RA->>PY: generate model_m1.py (statsmodels GLM, same WoE bins)
  PY->>PE: predictions, coefficients, scores
  PE-->>RA: L1 FAIL (all signs flipped) · L2 FAIL (p ≈ 1 − p_sas)
  RA->>GC: match failure signature
  GC-->>RA: "SAS PROC LOGISTIC models P(Y=0) unless DESCENDING / EVENT='1'"
  RA->>H: proposed fix + plain-English explanation (interrupt)
  H-->>RA: approve
  RA->>PY: re-run with event level fixed
  PE-->>RA: L1–L4 PASS (max |Δp| < 1e-6)
  RA->>RA: write ParityReport [E:PAR-*] + tests
```

- **Iteration cap:** 4 attempts. After that the run escalates to a human with a summary of the differences.
- **Gotcha catalogue:** deterministic signatures for known SAS/R/Python mismatches, each paired with a fix template and an explanation. It covers event level, CLASS parameterisation (effect vs reference coding), missing-value handling, WoE sign conventions, score rounding, convergence settings, weight/FREQ statements, and ties at the cut-off. The full list is in spec 01, section 6.

## 8. Independent validator: effective challenge (P4)

- **Information barrier:** the validator is a separate graph node with a fresh context. Its inputs are the approved artifacts plus read-only evidence. It never sees the developer agent's messages or scratch work.
- **Model diversity:** when a second provider is available, the validator runs on a different LLM from the developer agents, and its agent card records which one.
- **How it challenges:**
  1. Questions from the SS1/23-derived checklist.
  2. Deterministic RAG thresholds.
  3. Targeted probes: fairness slices, how much out-of-time performance degrades, sensitivity to small changes in inputs, and agreement with the benchmark model.
- **Output:** findings rated by severity, and a proposed opinion: *Fit for use*, *Fit with conditions* or *Not fit*. The human validator must accept or edit **each** finding, and every decision is logged.

## 9. LLM layer

| Concern | Decision |
|---|---|
| Provider-agnostic | LangChain `init_chat_model("<provider>:<model>")`, with roles mapped to models in `config/llm.yaml`: `fast`, `strong`, `coder`, `validator` |
| Primary and fallbacks | **Open decision.** The organisers prefer Azure OpenAI (Azure for Students). Fallbacks: Gemini API free tier, OpenRouter. Local Ollama is only for small offline tests; 16 GB of RAM limits it to roughly 8–14B models. |
| Structured output | `.with_structured_output(PydanticModel)` everywhere; free-form text only inside report sections |
| Reproducibility | Temperature 0. An SQLite cache keyed by `(model, prompt_hash)`: **record** mode during the build, **replay** mode for the demo video and the live finale. |
| Observability | MLflow 3 tracing (`mlflow.langchain.autolog()`) captures every agent call, with tokens and cost per run. The same tool the organisers prefer for models also covers the agents. |
| Data minimisation | Prompts carry code, schemas and aggregate statistics, **never rows**. A Presidio PII scan on outgoing prompts acts as a backstop. |

## 10. Storage layout

```
runs/<run_id>/
  inventory.json  model_doc.md  drift.json
  rebuild/  (model_m1.py, tests/)   parity.json
  metrics.json  plots/*.png  findings.json  opinion.json
  report.pdf  report.md  coverage.csv  audit.jsonl  evidence/
factory.db   → tables: inventory, evidence, approvals, runs, agent_cards, llm_cache
mlruns/      → MLflow experiments (one per model) + model registry
               (tags: tier, validation_status, parity_status)
```

## 11. UI (Streamlit): six pages

1. **Inventory:** every model with its tier, status, last validation date and owner, plus an **"AI agents"** tab (P5).
2. **Run:** pick a model and run the pipeline. At each gate the artifact is shown with clickable evidence and **Approve / Edit / Reject** buttons; edits are captured as diffs.
3. **Parity:** the four-level panel (red or green), difference tables and the iteration history.
4. **Validation:** metric tiles with RAG ratings, plots, findings and the opinion.
5. **Report:** a PDF preview and the SS1/23 coverage matrix; clicking a cell opens its evidence.
6. **Audit and KPIs:** an approvals timeline, reviewer edit rate, time per stage, LLM cost per model, and the share of numeric claims verified.

## 12. Azure production target (for the architecture slide)

| Local prototype | Azure target |
|---|---|
| LLM gateway (LangChain) | Azure OpenAI / Azure AI Foundry models |
| LangGraph app + Streamlit | Azure Container Apps (agent service + UI) |
| Python sandbox | Azure Container Apps dynamic sessions, or a hardened job container |
| MLflow (local) | **Azure ML workspace** (MLflow-compatible tracking and registry). *Stretch:* point our MLflow at it. |
| SQLite + `runs/` | Azure SQL + Blob Storage (immutable evidence container) |
| Roles at the gates | Entra ID with role-based access (developer / validator / approver) |
| Secrets in `.env` | Key Vault |
| MLflow traces | Azure Monitor / Application Insights |

## 13. Repository structure

```
model-risk-factory/            ← GitHub repo (name TBC with the product name)
  README.md  docs/RULES.md  pyproject.toml  .env.example
  docs/      BLUEPRINT.md · PLAN.md · DECISIONS.md · specs/ · reviews/ · rai-note.md · architecture.png
  legacy_models/  m1_cc_pd_sas/ · m2_german_r/ · m3_fraud_py/ · (m4_pricing_r/)   ← each has model.yaml
  data/      download scripts only (raw data git-ignored)
  src/mrf/
    graph/      pipeline.py (LangGraph), state.py, gates.py
    agents/     discover.py · document.py · redevelop.py · validator.py · report_writer.py · monitor.py
    tools/      repo_scan.py · sas_extract.py · r_extract.py · runners.py · parity.py · gotchas.py
    metrics/    discrimination.py · calibration.py · stability.py · fairness.py · benchmark.py · sensitivity.py
    evidence/   store.py · factcheck.py · coverage.py
    llm/        gateway.py · cache.py · prompts/
    schemas.py  inventory.py  report.py
  app/       streamlit_app.py + pages/
  templates/ model_doc.md.j2 · validation_report.md.j2 · latex/
  tests/     unit (metrics, parity, factcheck) + e2e (M1 thin slice, replay mode)
  .github/workflows/ci.yml           ← ruff + pytest (replay mode, no API keys needed)
```

## 14. Agent cards (P5: registered in our own inventory)

| Agent | Purpose | LLM role | Tools | Autonomy | Human gate | Main failure modes | Monitored by | Tier* |
|---|---|---|---|---|---|---|---|---|
| Discover | Draft the inventory record and tier | fast | repo_scan, extractors, profiler | Draft only | G1 | Missed dependency, wrong tier | G1 edit rate | 3 |
| Document | Draft evidence-linked documentation and drift findings | strong | extractors, differ, evidence | Draft only | G2 | Unsupported claims | Fact-check rate, G2 edit rate | 2 |
| Redevelop | Rebuild in Python until parity passes | coder | runners, parity, gotchas | Loop ≤ 4 | G3 | Overfitting to the test; hidden semantic changes | Parity levels, iterations | 2 |
| Validator | Independent challenge | validator (different LLM) | evidence (read-only), rules | Draft findings | G4 | Missing a weakness; collusion | Findings accepted vs edited | 2 |
| Report writer | Narrative and assembly | strong | templates, fact-checker | Draft only | G5 | Invented numbers | Fact-check rate | 2 |
| Monitor *(stretch)* | Drift alerts | fast | PSI/CSI | Alert only | Owner | False alarms | Alert precision | 3 |

\*Tier proposal: our agents have low materiality because every output passes a human gate, but their complexity is high. Spec 03 finalises the tiers.

## 15. How we build it: the development orchestration

- **Thin vertical slice first.** By Sun 8 Nov, M1 runs end to end from the command line. Each stage is minimal, but every arrow in §3 works. Depth comes next, then the UI.
- **The planning council** (the process that produced this blueprint) becomes a reusable skill: proposers, a devil's advocate, a fact-checker and a jury judge, followed by a decision log. We rerun it for any big decision.
- **Development helpers** (kept outside this repository). Builder specialists: parity-engineer, mrm-validator, rai-reviewer. Reviewers: devils-advocate, fact-checker, jury. Procedures: planning-council, parity-check, add-legacy-model, ss123-report, submission-pack. `docs/RULES.md` holds the rules every session follows.
- **Definition of done** for any feature: tests pass in replay mode, evidence IDs are emitted, the audit log is written, and the README or docs are updated.

## Open questions

1. **LLM access:** which keys does the team actually have (Azure for Students quota, Gemini, OpenAI)? This decides the primary model and whether the validator can run on a different provider.
2. **The organisers' query-window answers:** sample model code, the SAS licence, the parity standard, Azure credits.
3. **Product and repo name:** spec 04 proposes candidates.
4. **Scope of the monitoring stretch:** keep it as an alert-only demo, or cut it?

## What the critics should check

- Is the thin slice realistic by Sun 8 Nov for 3–4 part-time people?
- Is the four-level parity and gotcha-catalogue design technically right for SAS PROC LOGISTIC versus statsmodels?
- Is the numeric fact-checker robust (rounding, percentages, counts) without too many false positives?
- Does the validator's independence hold up to a sceptical model-risk professional?
- Is anything here over-engineered for the time available?
