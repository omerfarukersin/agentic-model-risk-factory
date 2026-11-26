# Proofline roadmap: after submission

> **Draft, 6 Nov 2026.** Nothing on this page is built. Every item names where it comes from. The quality loop
> (the quality-loop procedure, step 10) revisits this page after submission, and again after the
> finale if we are selected. Accepted limitations (class E) and P3 items from `docs/ISSUES.md` move here.
>
> Size: **S** is under a day, **M** is one to three days, **L** is more than three days.

## 0. If we reach the finale (Tue 24 Nov)
- Freeze a demo tag after the final recording. Keep the offline replay as the fallback for a live demo; fix I-54 so
  that an unrecorded choice at G4 gives a labelled summary, not an empty one.
  Each owner keeps their 60-second explanation (D-025).
- Show the quality loop only as evidence in Q&A, with closure numbers ("how we checked our own work"), never as a
  slide of its own.

**Our answer to "what next?", in this order** (jury review, cycle 1):
1. **A 90-day shadow pilot on one SAS-exit migration wave.** Proofline runs beside the bank's validators, and we
   measure validator hours against a control group (D-018).
2. **Proofline validates its own agents.** Our agents are already inventoried and tiered as models; next, each agent
   card carries the agent's own performance (recall, blocked drafts, evidence-check failures), validated by the same
   pipeline.
3. **Monitoring that triggers re-validation.** Proofline consumes the bank's existing monitoring signals (drift,
   overrides, performance) and reopens the right stage. It does not build another monitoring tool.

## 1. Product depth: what a bank would ask for next
| Item | Why it matters | Source | Size |
|---|---|---|---|
| Re-validation triggers fed by the bank's monitoring signals (drift such as PSI and CSI, overrides, performance) | SS1/23 expects ongoing monitoring; banks already monitor, so Proofline should react to it rather than duplicate it | BLUEPRINT §1.2, D-014, jury review | L |
| Proofline validates its own agents: per-agent performance on the agent cards, run through the same pipeline | We inventory and tier our own agents as models; the next step is evidence of how well each performs | jury review N-J5, I-58 | M |
| Industrial SAS: macro-resolved code, wider coverage of SAS constructs, larger programs | Real bank estates are messier than our three team-written models | jury review | L |
| Rebuild R and Python models too (M2, M3), with the same parity proof | Today only the SAS model is rebuilt | README limitations | L |
| Fairness depth: proxy detection (FAIR-06), intersectional fairness, a joint proxy model | The tests we run today are one characteristic at a time | README, D-014 | M–L |
| Validation depth: sensitivity tests beyond SENS-02, stress tests, challenger and explainability tests for every model type (I-05, I-06, I-07), Gini bands by portfolio (I-04) | Each report lists these under "Not tested in this run" | README, `docs/ISSUES.md` | M |
| Evidence and audit completeness: fact-check and plot evidence, `evidence.added` audit events, a config-hash check on resume (I-17, I-18) | The audit trail should cover every artefact and refuse silently edited thresholds | `docs/ISSUES.md` | S–M |
| G4: let the validator edit a finding's text, not only confirm or reject it | Human control is finding by finding but read-only | D-045 | M |
| Require citations on every narrative paragraph | Deferred because it would withhold most narrative text | D-044 | M |
| More legacy models: M4 (pricing), M1-V, and provided sample code | Shows breadth beyond credit scorecards | D-014, D-010 | M each |
| Context that learns: summarise resolved gate threads and closed findings into each model's `context.md`, drafted by an agent and approved by a person before it is saved | Each review starts from what earlier reviews settled, so the agents ask fewer repeat questions; context changes prompts, so it needs the same human gate | D-063, lead | M |
| A PDF export of the validation report | Banks file PDFs; today we produce Markdown and HTML | D-014 (custom LaTeX template cut) | S–M |
| Review a model held only in the registry: download its artefacts from MLflow or Azure ML into a model folder | Models built in a registry often have no folder in Git; today they show as "Not in Git" and cannot be reviewed | D-065 | M |
| Saved views on the Models page (Tier 1, Fraud, Mine, Overdue, Not in Git), each a card with its pass and fail counts | One click from the portfolio to the slice a committee or owner cares about | Dagster's catalog, lead (14 Nov) | S–M |
| A dependency graph of models, from the inventory's dependencies and downstream uses | Shows which decisions a failing model feeds; the dependency fields are drafted by agents, so the graph needs the owner's confirmation | Dagster's asset lineage, lead (14 Nov) | M |

## 2. Production safety and deployment
| Item | Why it matters | Source | Size |
|---|---|---|---|
| GitHub webhooks for remediation: GitHub calls a public Proofline endpoint when a fix PR is merged or an issue closes (signature checked with the webhook secret), replacing the sync on page load; in a bank, a GitHub App the admin approves per repo instead of a token | Status updates the moment a fix lands, with no personal account involved; today the sync pulls when the board or Overview loads (D-063) | D-063, lead | M |
| Authentication, user roles and named sign-on at every gate | Today gate names are typed and only role-play separation is enforced | RAI note draft | M |
| Real sandbox isolation outside macOS (a container or VM) | On Linux, generated code runs in a subprocess fallback with no isolation | D-044 | M |
| Bandit, Semgrep, gitleaks and Prompt Shields in CI; a stricter AST gate (no URL reads, no free file writes) | Defence in depth for generated code and secrets | D-014, D-044 | S–M |
| Presidio and secret scanning on every payload | Today a secrets check and a name blocklist run on every prompt | D-014 | S |
| A paid or bank-hosted LLM under data-processing terms, with the validator agent on a different provider | The free tier's data terms are unconfirmed, and one provider weakens the information barrier | RAI note draft, D-029 | M |
| An Azure deployment | We show only a mapping slide | D-014 | L |
| A prompt registry and golden evaluation sets (MLflow, DeepEval) | Versioned prompts with regression scores | D-014 | M |

## 3. Evidence that it works
- Blind defect recall on defects planted by an outsider (D-021), if it was not finished before submission.
- Larger mutant and seeded-number sets, written by someone who did not build the agents.
- The 3-hour manual control (D-021), timed with real effort rather than scripted review times, to measure the
  time Proofline saves.
- Real model validators review a generated report, and we measure how often they agree with its findings.
- Record-versus-replay reproducibility checked across platforms in CI.
- Discover drafts a model's intended use from the bank context when the code states none (M9's "Used in UK retail
  banking…"); have it write an owner question instead, then re-record (D-074).
- Frequency and severity models (scikit-learn's Poisson/Tweedie insurance examples): Validate metrics beyond PD models.
- Monitoring as spec 01 §8 sets it (D-073): graded responses (two Ambers in a row escalate; a Red calibration
  first opens a recalibration review), outcome metrics quarterly on matured vintages, the inventory's `monitoring`
  field (SS-1.2c3), and SS-4.4 and SS-5.3 moved into the coverage matrix as Partial, with the denominator change disclosed.
- Verify M1's missing-input edge cases on real SAS (D-072): run `scripts/edge_cases.py write m1`, then
  `sas_oda_run.py --data`, then `edge_cases.py freeze`; or let Redevelop call SAS OnDemand itself when a saved
  login exists, caching the result like an LLM recording (never from the hosted demo: academic-use terms).

## 4. Business
- Keep the business-case notebook (D-018) up to date: central case, ranges, the cost side, and the SAS-exit
  re-validation spike as the anchor.
- A pilot in shadow mode, tied to one migration wave (D-018).
- Regulatory mapping beyond SS1/23, only after a fact-check.

## 5. Team and process: the retrospective
Hold it within a week of submission. Ask three questions: what should we **keep**, **stop** and **start**? Then
move the answers into `docs/RULES.md`, the skills or this page.
