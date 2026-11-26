# Spec 01: Validation methodology and PRA SS1/23 mapping

> **Precedence (contract freeze, 5 Nov 2026):** where this spec conflicts with [`../BLUEPRINT.md`](../BLUEPRINT.md) §3 (Contracts) or [`../DECISIONS.md`](../DECISIONS.md) (D-013 onwards), those win. Items cut in D-014 stay here for reference only.


Draft v0.1, 5 Nov 2026. Proposer: validation and SS1/23. Status: for council critique.

**Clause source.** All clause references were checked against the text of the SS1/23 PDF dated 16 April 2026 (published and effective 23 April 2026) ([PDF](https://www.bankofengland.co.uk/-/media/boe/files/prudential-regulation/supervisory-statement/2026/liaf0126app5.pdf)). "3.5(b)(ii)" means a sub-principle in section 4 of the SS. Introductory paragraphs are written "Intro 2.14". "Tier 1–3" always means *model* tier, not the bank's size.

**Alignment.** This spec follows spec 00 (evidence IDs `E-<run>-<TYPE>-<slug>`, gates G1–G5, `runs/<run_id>/` file names) and spec 03 (fairness thresholds, `thresholds.yaml` and `parity.yaml` approved at G1, agent tiers). The parity-check and ss123-report skills defer to this spec's §3–§7. Conflicts that remain are listed in §9.

## Key decisions

1. **One backbone.** The 45-item checklist in section 1 (IDs `SS-…`) drives three things: the documentation completeness score, the report's coverage matrix and the clause tags on findings.
2. **We validate the Python rebuild**, because it is the production candidate. Parity ties it to the legacy model, so the conceptual findings apply to both.
3. **Parity runs twice.** Run A scores with the frozen legacy parameters, which tests the scoring code. Run B scores with Python's own re-estimates, which tests estimation and replicability (3.5(a)). There are pass criteria at four levels, and aggregate metrics never count as parity.
4. **Thresholds live in `thresholds.yaml` and tolerances in `parity.yaml`.** Both are registered before any result exists, and the independent validator approves them at G1 (spec 03 §5). Each value is labelled (R) rule of thumb with a source, (S) significance convention or (J) our judgement. None comes from a regulator: SS1/23 makes firms set their own (2.1(c)(iv), 2.3(c)(vi)).
5. **Code decides, humans sign.**
   - The toolkit recomputes every metric in a separate validation run from approved artefacts.
   - The validator agent narrates the results and proposes findings.
   - Code computes an opinion floor from the findings the human has confirmed.
   - The named human validator writes the opinion.
6. **Honest coverage.** Firm-level governance clauses are marked "Out of factory scope", with a supporting artefact, rather than shown green. We say "supports SS1/23 evidence", never "SS1/23 compliant".

## 1. SS1/23 requirements checklist

**AI in the 2026 text.** The text never says "artificial intelligence", "machine learning", "generative" or "LLM" (checked by full-text search of the PDF). AI is covered implicitly:
- the model definition includes qualitative outputs (1.1(a));
- complexity factors apply to "newly advanced approaches or technologies": alternative and unstructured data, interpretability, explainability, transparency, and "designer or data bias" (1.3(c)(i)–(ii));
- policies must be reviewed for "new and advancing technologies" (2.3(a));
- "dynamic models", meaning models that "adapt, recalibrate, or otherwise change autonomously", need re-testing after material change (3.3(c), fn 19).

The [BoE page](https://www.bankofengland.co.uk/prudential-regulation/publication/2023/may/model-risk-management-principles-for-banks-ss) says the principles cover AI risks "to the extent that it applies to the use of models more generally". LIAF01/26 changed SS1/23 only by adding Intro 1.9: the expectations are not conditions for internal-model approval, and newly approved firms get 12 months to comply. Separately, internal-model firms now self-assess stress-test model risk against SS1/23 instead of SS3/18 ([LIAF01/26](https://www.bankofengland.co.uk/prudential-regulation/publication/2026/april/low-impact-amendments-finalisation-april-2026)). *Inference:* our agents meet the 1.1(a) model definition, and hosted LLMs are third-party vendor models under 2.6. That is the textual basis for P5.

**Column keys.**
- Stage: Disc, Doc, Redev, Val, Rep, Mon, or Self (the factory governing itself).
- Mode: Auto (code or agent, with no human decision); Agent→H (an agent drafts and a human approves at a gate); H (human only).

| ID | Clause | Requirement in plain words | Evidence artefact we produce | Stage | Mode |
|---|---|---|---|---|---|
| SS-1.1 | 1.1(a) | Use the PRA model definition to set MRM scope; qualitative outputs count | "Model or not" record per discovered artefact, with criteria met and rationale | Disc | Agent→H |
| SS-1.1b | 1.1(b)–(c) | Complex deterministic rules that are not models still need documented controls | DQM register (e.g., M1 cut-off rules in SAS) | Disc | Agent→H |
| SS-1.2a | 1.2(a)–(b) | Complete firm-wide inventory covering models in use, in development and decommissioned, with interdependencies | Inventory record (section 2), dependency graph | Disc | Agent→H |
| SS-1.2c1 | 1.2(c)(i) | Purpose, product, intended vs actual use, operating boundaries | `intended_use`, `actual_use`, `use_mismatch`; boundaries computed from development data (fn 7) | Disc, Doc | Auto (bounds); H (actual use) |
| SS-1.2c2 | 1.2(c)(ii) | Assumptions and limitations | Limitation register, every item cited | Doc | Agent→H |
| SS-1.2c3 | 1.2(c)(iii) | Validation findings, dates indicators were last updated, open remediation | Findings and KPI snapshot (`as_of`) written back to the inventory | Val, Rep | Auto |
| SS-1.2c4 | 1.2(c)(iv) | Named validators, last validation date, future frequency | Sign-off record; `next_validation_due` set from the tier | Rep | H sign-off; Auto dates |
| SS-1.3a | 1.3(a)–(c) | Tier from materiality (size and qualitative) and complexity (data, method, implementation, use, interpretability, bias) | Tiering worksheet (section 2.2) with inputs and rule version | Disc | Agent→H |
| SS-1.3d | 1.3(d) | The tiering approach itself is reviewed periodically | Versioned tiering config and change log | — | H (out of factory scope) |
| SS-1.3e | 1.3(e) | Tier independently reassessed at each validation | Validator re-scores the tier without seeing the developer's tier; a mismatch becomes a finding | Val | Agent→H |
| SS-2.1 | 2.1(c)(iv) | Risk appetite includes performance thresholds and error tolerance | `thresholds.yaml` and `parity.yaml`, hashed and approved at G1 | Config | H approves; Auto applies |
| SS-2.2 | 2.2(b)(iii)–(iv); Intro 2.14 | Ensure effective challenge and independent validation | Information barrier, validator agent, named human validator, audit log | Val | Agent→H |
| SS-2.3 | 2.3(c)(iii),(v),(vi) | Written standards for development, validation and monitoring, including thresholds, recalibration criteria and back-testing | This spec, the thresholds file and section 8 triggers | — | H authors; Auto applies |
| SS-2.4 | 2.4(a),(c)–(f) | Owner, users and developers documented; validators have expertise and standing | Inventory role fields; validator identity on sign-off | Disc, Rep | H |
| SS-2.5 | 2.5(b) | Internal audit can verify controls | Append-only audit trail export: approvals, edits, evidence hashes | All | Auto |
| SS-2.6 | 2.6(b)(i)–(iii) | Vendor models: validated to the firm's standard, own use validated, monitored with own outcomes | Hosted LLMs registered as vendor models (P5); agent evaluation suite on every run | Self | Agent→H |
| SS-3.1 | 3.1(a)–(b) | Clear purpose and design objectives; technique backed by research or practice; compared with alternatives | Doc D2/D4; conceptual-soundness tests EXPL-01–03; challenger | Doc, Val | Agent→H |
| SS-3.1c | 3.1(c) | Communicate merits, limitations and sensitivities | Sensitivity results and limitation register | Val | Auto |
| SS-3.2a | 3.2(a),(c) | Data suitable and representative; if not, assess the impact and reflect it in the tier | Data profile; representativeness statement (Taiwan 2005 is not a UK book), which becomes a finding | Doc, Val | Agent→H |
| SS-3.2b | 3.2(b) | No inappropriate bias in the data; privacy-compliant | DQ-03 group representation, FAIR-06 proxies, licence/PII check | Val | Auto |
| SS-3.2d | 3.2(d)–(e) | Data adjustments and proxies documented, validated and recorded in the inventory; alternative data recorded | Transformation log extracted from code; inventory fields | Disc, Doc | Auto |
| SS-3.3a | 3.3(a), 3.5(b)(iii) | Clear quality tests; outline of the monitoring pack | Monitoring pack (metrics, thresholds, frequency) in doc D6 | Doc | Agent→H |
| SS-3.3b1 | 3.3(b)(i) | Backward-looking tests across a range of conditions | BT-01 out-of-sample; BT-02 out-of-time where dates exist; a finding where they don't | Val | Auto |
| SS-3.3b2 | 3.3(b)(ii) | Forward-looking scenarios; sensitivity analysis to set operating boundaries | SENS-01–04, STRESS-01 | Val | Auto |
| SS-3.3b3 | 3.3(b)(iii) | Comparison with challenger models | BENCH-01–03 | Val | Auto |
| SS-3.3c | 3.3(c) | Material change: parallel outcomes analysis of before vs after against actual outcomes | Parity report (section 6), with both models scored against actual defaults | Redev | Agent→H |
| SS-3.4 | 3.4(a)–(g) | Expert-judgement adjustments justified, recorded in the inventory and governed | Adjustment register detected from code (overrides, caps, floors, manual cut-offs) | Doc | Auto detect; H justifies |
| SS-3.5a | 3.5(a) | A third party could understand the model and replicate its estimates | Generated documentation plus Run B replication within section 6 tolerances | Doc, Redev | Agent→H |
| SS-3.5b | 3.5(b)(i)–(iv) | Documentation covers data, methodology, performance tests, limitations and expert judgement | Doc sections D3, D4, D6, D8 with evidence; completeness score | Doc | Agent→H |
| SS-3.6 | 3.6(a)–(b) | Tested systems with quality and change control; implementation test results documented | pytest report, git SHA, lock file, MLflow run | Redev | Auto |
| SS-4.1 | 4.1(a)–(e) | Objective validation, independent of developers and owners | Validator agent behind an information barrier; human validator is neither developer nor owner | Val | Agent→H |
| SS-4.2a | 4.2(a)(i)–(iii) | Review all components and conceptual soundness; critically analyse development evidence and data | Report §3–§5; coverage matrix by component | Val | Agent→H |
| SS-4.2a4 | 4.2(a)(iv) | Evaluate qualitative judgements | Review of the adjustment register and OWNER INPUT items | Val | H |
| SS-4.2a5 | 4.2(a)(v) | Additional testing; review the developer's sensitivity analysis | The toolkit re-runs the suite in a separate validation run; the validator agent adds probes (fairness slices, boundaries) | Val | Auto |
| SS-4.2b | 4.2(b) | Depth of review set by tier | Test profile chosen by tier (Tier 1 runs the full suite) | Val | Auto |
| SS-4.3 | 4.3(a)(i)–(iii) | Verify inputs; code that is accurate, controlled and auditable; reporting outputs | DQ tests; four-level parity; numeric fact-checker log | Redev, Val, Rep | Auto |
| SS-4.4 | 4.4(a)–(e) | Monitor against development thresholds using benchmarking, sensitivity, override analysis and parallel outcomes; frequency set by tier | Monitoring plan (section 8); drift monitor (stretch) | Mon | Auto |
| SS-4.5 | 4.5(a)–(b) | Periodic revalidation at a tier-based frequency | `next_validation_due`; triggers | Rep, Mon | Agent→H |
| SS-5.1 | 5.1(a)–(g) | PMAs governed; results reported with and without PMAs; independent review | PMA register; every metric computed with and without each PMA | Val | Auto calc; H approves |
| SS-5.2 | 5.2(a)–(b) | Restrict use when deficiencies are significant; track remediation in the inventory | Proposed restriction per finding; `use_restrictions` field, decided at G5 | Rep | Agent→H |
| SS-5.3 | 5.3(a)–(b), fn 23 | Exceptions escalated: unvalidated use, use outside purpose, persistent breaches, back-tests inconsistent with outcomes | Exception flags (`use_mismatch`, overdue validation, red monitoring) | Disc, Mon | Auto detect; H escalates |
| SS-AI.1 | 1.1(a), fn 4 | LLM agents whose outputs inform decisions meet the model definition | Factory agents inventoried and tiered (P5) | Self | H confirms |
| SS-AI.2 | 1.3(c)(i)–(ii) | Complexity uplift for advanced techniques | Complexity factors F2, F5 and F6 scored for agents | Disc | Auto |
| SS-AI.3 | 3.3(c), fn 19 | Models that change autonomously must be re-tested | Pinned LLM versions; any provider version or prompt change counts as material and re-runs the agent evaluation suite | Self | Auto |
| SS-AI.4 | 2.3(a) | Policies reviewed for new technologies | Factory AI-use policy (RAI note) | — | H |

## 2. Model inventory record schema

The record is a Pydantic `InventoryRecord`, stored in SQLite (`inventory`, with JSON columns for nested fields). Key fields are mirrored as MLflow registered-model tags (`ss123.tier`, `ss123.validation_status`, `ss123.next_validation_due`), and every change writes an audit event. M1 values are illustrative. *Assumption:* the bank's figures are fictional.

| Field | Type | M1 example | SS1/23 |
|---|---|---|---|
| `model_id` | str, `^[A-Z]{2}-[A-Z]{2,4}-\d{4}$` | `CR-PD-0001` | 1.2(a) |
| `name` | str | "Cards behavioural PD scorecard (M1)" | 1.2(c)(i) |
| `version`, `candidate_version` | semver str | `2.3.0-sas`, `3.0.0-py` | 2.3(c)(viii) |
| `lifecycle_status` | enum: development, in_use, decommissioned | `in_use` | 1.2(a) |
| `model_type` | enum: pd_scorecard, fraud_classifier, pricing_glm, llm_agent, dqm | `pd_scorecard` | 1.1 |
| `risk_type`, `portfolio` | enum; str | `credit`; "UK credit cards, existing customers" | 1.2(c)(i) |
| `intended_use`, `actual_use` | str with evidence IDs | Doc: "credit-limit management"; code: score also feeds limit-freeze rule `DQM-LIM-0001` | 1.2(c)(i) |
| `use_mismatch` | bool + note | `true`: actual use is wider than documented (OWNER INPUT REQUIRED) | 1.2(c)(i), 5.3 |
| `decision_role` | enum: automated, human_review, advisory | `automated` | 1.3(b)(ii) |
| `target_definition` | str | "default payment next month = 1 (1-month horizon)" | 3.5(b)(ii) |
| `methodology` | str | "Logistic regression (PROC LOGISTIC, Fisher scoring) on WoE bins plus 1 CLASS variable; 600 points at 50:1 odds, PDO 20" | 3.5(b)(ii) |
| `features` | list{name, role, type, binning_ref} | 12 inputs, incl. `PAY_0`, `LIMIT_BAL`, `EDUCATION` (CLASS) | 3.5(b)(ii) |
| `implementation` | {language, code_paths[], git_sha, env_lock} | `SAS 9.4 (ODA)`, `legacy/m1/m1_build.sas`, `3f2a9c1` | 3.6 |
| `data_sources` | list{name, licence, rows, period, sha256} | UCI 350, CC BY 4.0, 30,000 rows, Apr–Sep 2005 | 3.2, 3.5(b)(i) |
| `data_adjustments_proxies` | list{text, evidence} | "EDUCATION codes 0, 5, 6 mapped to 'other'" [E:CODE-m1_pd.sas#L41] | 3.2(d) |
| `alt_unstructured_data`, `interconnected_sources` | bool; list | `false`; `[]` | 3.2(e) |
| `operating_boundaries` | {feature: [min, max] or category set} | `LIMIT_BAL` [10,000, 1,000,000]; `AGE` [21, 79] (computed at build time; expected values) | 1.2(c)(i), fn 7 |
| `assumptions` | list{text, evidence} | "Six-month repayment history predicts next-month default" | 1.2(c)(ii) |
| `limitations` | list{text, evidence, finding_id} | "No out-of-time data"; "Taiwan 2005 population is not a UK book" | 1.2(c)(ii) |
| `model_adjustments_pmas` | list{id, rationale, formula, approved_by, impact_with_without} | `[]`, or a planted overlay (section 9) | 3.4(c), 5.1 |
| `interdependencies` | {upstream[], downstream[]} | `{[], [DQM-LIM-0001]}` | 1.2(b) |
| `roles` | {owner, developers[], users[], approval_authority} | Owner: OWNER INPUT REQUIRED; approval: "Model Risk Committee" | 2.4(c)–(e) |
| `validator` | {human_name, agent_id, llm, independent} | `<team member>`, `A4-validator 0.3.0`, `<model id>`, `true` | 1.2(c)(iv), 4.1(d) |
| `materiality` | {exposure_gbp, customers, use_class, score} | £3.1bn, 1.2m, "automated decisions about individuals", 3 | 1.3(b) |
| `complexity` | {F1–F6, score} | 2, 1, 2, 2, 1, 3 → 2 | 1.3(c) |
| `tier` | {proposed, confirmed, confirmed_by, date, rule_version} | 1, null, null, null, `tiering-v0.1` | 1.3(a),(e) |
| `validation_status` | enum: not_validated, in_validation, fit, fit_with_conditions, restricted, not_fit | `in_validation` | 1.2(c)(iii) |
| `last_validated`, `next_due`, `frequency_months` | date, date, int | `2021-06-30` (simulated); sign-off + 12 months; 12 | 1.2(c)(iv), 4.5 |
| `monitoring` | {frequency, indicators{test_id: evidence_id}, as_of} | monthly, `{STAB-01: E-0007-MET-PSI-VAL}`, `2026-11-10` | 1.2(c)(iii), 4.4(d) |
| `findings` | list{id, severity, status, due} | `F-M1-004`, High, open, `2027-02-11` | 1.2(c)(iii), 5.2(b) |
| `use_restrictions`, `exceptions` | list, list | `[]`; "validation overdue (last 2021-06-30; Tier 1 cycle 12 months)" | 5.2, 5.3 |
| `documentation` | {legacy_doc, legacy_completeness, doc_version, completeness, drift_flags[]} | `docs/legacy/M1_2019.pdf`, measured, `0.3`, measured, `DRIFT-01 cut-off 540 vs 560` | 3.5 |
| `evidence`, `audit` | list of IDs; list{actor, action, ts, sha256} | — | P2, 2.5 |

### 2.2 Tiering rule (materiality × complexity → Tier 1–3)

**Materiality M (1–3)** is the higher of the quantitative and qualitative scores. *Assumption:* the bands suit a retail bank with about 250 models.

| Score | Quantitative | Qualitative |
|---|---|---|
| 3 | Exposure ≥ £1bn, or ≥ 250k customers | Regulatory capital, financial reporting, automated decisions about individuals, consumer pricing |
| 2 | £100m–£1bn, or 25k–250k customers | Decision support with human review |
| 1 | Below those bands | Internal MI; no customer impact |

**Complexity C (1–3)** is the mean of six factor scores, rounded half up. C is at least 2 whenever F5 or F6 scores 3.

| Factor (1.3(c)) | 1 | 2 | 3 |
|---|---|---|---|
| F1 Data | Clean, structured, internal | Quality issues, undocumented codes, external data | Alternative or unstructured data |
| F2 Method | GLM, logistic, scorecard | Tree ensembles | Deep learning, LLM, agents |
| F3 Implementation | One tested pipeline | Legacy SAS, EUC, manual hand-offs | Real-time, multi-system or third-party API |
| F4 Use | Ad hoc | Periodic batch | Real-time, or feeds other models |
| F5 Interpretability, explainability, transparency | Readable coefficients or points | Needs post-hoc explanation | Opaque or non-deterministic |
| F6 Bias potential | No person-level data | Person-level data, no protected or proxy fields | Protected or proxy attributes in data or model |

**Tier** comes from M × C: Tier 1 if ≥ 6; Tier 2 if 3–4; Tier 3 if ≤ 2. In matrix terms, High×High, High×Medium and Medium×High give Tier 1; Medium×Medium, High×Low and Low×High give Tier 2; everything else gives Tier 3.

**Worked example, M1.**
- Materiality: exposure £3.1bn and 1.2m accounts (*Assumption*) score 3; automated limit decisions score 3. M = 3.
- Complexity:
  - F1 = 2: undocumented codes (EDUCATION 0/5/6, MARRIAGE 0, PAY −2) are widely reported in the UCI data; DQ-01 will confirm.
  - F2 = 1: logistic regression on WoE.
  - F3 = 2: legacy SAS with a manual hand-off.
  - F4 = 2: monthly batch.
  - F5 = 1: points table.
  - F6 = 3: SEX, AGE and MARRIAGE are in the data.
- Mean = 11/6 = 1.83, which rounds to 2; the floor is also 2 because F6 = 3. So C = 2.
- M × C = 6, giving **Tier 1**.

Illustrative results for the other models:
- M2 (application, R): 2 × 2 = 4, Tier 2.
- M3 (fraud, real-time GBM): 3 × 2 = 6, Tier 1.
- M4 (pricing GLM): Tier 2.
- LLM agents always have C = 3 (F2 = F5 = 3):
  - Redevelop and Validator: M = 2, because they sway approval of Tier 1 models. 2 × 3 = 6, **Tier 1**.
  - Discover and Document: M = 1, because every output is confirmed at a gate and fact-checked. 1 × 3 = 3, **Tier 2**.
  - This matches spec 03 §4 except for the Monitor agent: spec 03 puts it in Tier 3, but this rule gives Tier 2 (§9).

**Frequencies by tier.** *Assumption:* common practice. SS1/23 requires tier-based frequency (4.4(d), 4.5(b)) but sets no numbers.

| Tier | Revalidation | Monitoring |
|---|---|---|
| 1 | Every 12 months | Monthly |
| 2 | Every 24 months | Quarterly |
| 3 | Every 36 months | Semi-annually |

## 3. Model documentation template (Document agent)

**Rules.**
- **Evidence IDs and the fact-checker** are defined in spec 00 §5–§6. IDs follow `E-<run>-<TYPE>-<slug>` and are cited in text as `[E:MET-GINI-VAL]`.
- **Evidence types.** This template needs CODE, DATA, MET, PLOT, PAR, TEST and APPROVAL, plus one type that spec 00 does not yet have: **DOC**, a passage of the legacy document with file and section. Drift findings must cite the old text.
- **Factual sentences.** Every factual sentence carries at least one evidence ID.
- **Numbers** are written as placeholders, e.g. `{{ev:M1.val.gini}}` (spec 03 §0). The renderer fills them in and the fact-checker rejects any free digit. Dates, clause numbers and section numbers are whitelisted.
- **Unknowns** become `OWNER INPUT REQUIRED: <question>` and are never invented.
- **Drift.** A conflict between the legacy documentation and the code becomes `DRIFT-nn`, with both citations. The code shows what the model does, the documentation shows what was intended, and the owner resolves the conflict.

| # | Section | Must contain | Must cite | SS1/23 |
|---|---|---|---|---|
| D0 | Document control | Model ID and version, doc version, generator (agent, LLM, prompt hash), reviewers, approval state, change log | APPROVAL | 3.5(a) |
| D1 | Summary | Purpose, tier, key limitations, open items; only facts restated from D2–D10 | Source sections' IDs | — |
| D2 | Purpose, scope and use | Product, population, intended vs actual use, decision role, design objectives (target metrics, fn 16) | DOC, CODE (where outputs are consumed), owner input | 3.1(a), 1.2(c)(i) |
| D3 | Data | Sources, licence, period, sampling, target definition, exclusions, DQ results, adjustments and proxies, protected attributes present, representativeness | DATA, CODE, TEST (DQ-01–03) | 3.2, 3.5(b)(i) |
| D4 | Methodology | Equation; binning and WoE tables; variable selection (frozen); estimation algorithm and convergence; coefficients with SEs; scaling; cut-offs; rationale against alternatives | CODE, MET, PLOT | 3.1(b), 3.5(b)(ii) |
| D5 | Implementation | Code inventory, run steps, dependencies, hashes, scoring flow, controls, implementation test results | CODE, TEST | 3.6 |
| D6 | Performance and monitoring pack | Development results (DISC, CAL, STAB), monitoring metrics, thresholds, frequency, rationale | MET, thresholds-file version | 3.3(a), 3.5(b)(iii) |
| D7 | Operating boundaries and sensitivity | Range or category set for each variable; handling of out-of-range inputs; key sensitivities | DATA, MET (SENS) | 1.2(c)(i), 3.1(c) |
| D8 | Limitations and expert judgement | Limitation register; overrides, caps and floors found in code; conservatism; PMAs with and without their impact | CODE, MET | 3.4, 3.5(b)(iv), 5.1 |
| D9 | Documentation drift | Each DRIFT-nn: legacy statement, code behaviour, impact, resolution | DOC + CODE | 3.5(a) |
| D10 | Open items | OWNER INPUT REQUIRED items, with owner and due date | — | 2.4(c)(ii) |

**Completeness score (Business Impact KPI).** This is the share of 16 documentation items that have at least one valid evidence link and no open OWNER INPUT. The 16 items are SS-1.2c1, 1.2c2, 1.2c4, 1.3a, 2.4, 3.1, 3.1c, 3.2a, 3.2b, 3.2d, 3.3a, 3.4, 3.5a, 3.5b, 3.6 and 5.1. We score the legacy documentation and the generated documentation on the same list, and report measured numbers only.

## 4. Validation report template

| § | Section | Contents | Populated by | SS1/23 |
|---|---|---|---|---|
| 1 | Executive summary and opinion | Opinion category, top findings, restrictions, tier confirmation, next revalidation date | Section 7 rules; findings register | 4.1(b), 5.2 |
| 2 | Scope, inventory check, tier reassessment | What was validated (Python v3.0.0, linked by parity to SAS v2.3); verification of inventory fields; blind tier re-score | Inventory diff; tiering worksheet | 1.2, 1.3(e), 4.2(b) |
| 3 | Conceptual soundness | Suitability of the method for its purpose; industry practice; coefficient signs, monotonicity, IV, VIF; target definition and horizon | EXPL-01–03 | 3.1, 4.2(a)(ii) |
| 4 | Data | DQ results, representativeness, proxies and adjustments, handling of protected attributes, privacy and licence | DQ-01–03, FAIR-06 | 3.2, 4.2(a)(iii), 4.3(a)(i) |
| 5 | Implementation and parity | Four-level parity; explained differences; code review notes; one-command reproducibility and hashes | Section 6 parity report | 3.3(c), 3.6, 4.3(a)(ii) |
| 6 | Discrimination and back-testing | AUC, Gini and KS with CIs on dev, val (holdout) and OOT samples; Gini by segment; overfit check | DISC-01–04, BT-01–02 | 3.3(b)(i), 4.2(a)(v) |
| 7 | Calibration | HL; Brier and BSS; binomial and Jeffreys tests by grade; A/E; slope; calibration plot | CAL-01–05 | 3.3(b)(i), 2.3(c)(vi) |
| 8 | Stability | PSI (development vs holdout; development vs drift scenario); CSI; score-shift attribution | STAB-01–03 | 3.3(b)(ii), 4.4(c)(ii) |
| 9 | Sensitivity, boundaries, explainability | Input shocks, monotonicity, boundary breaches, parameter uncertainty, stress scenario, reason codes | SENS-01–04, STRESS-01, EXPL-04 | 3.1(c), 3.3(b)(ii) |
| 10 | Benchmarking | ML challenger and alternative binning: ΔAUC with CI, rank and decision agreement, SHAP comparison | BENCH-01–03, EXPL-05 | 3.1(b), 3.3(b)(iii) |
| 11 | Fairness and customer outcomes | DPD, EOD, DIR and AIR by group; calibration within groups; proxies; legal mapping | FAIR-01–07 | 3.2(b), 1.3(c)(ii) |
| 12 | Limitations, PMAs, findings, monitoring plan | Limitation register; metrics with and without PMAs; findings with severity, owner and due date; restrictions; triggers; next revalidation date | Sections 7 and 8 | 3.4, 4.4, 4.5, 5.1–5.3 |

**Appendices.**
- A: SS1/23 coverage matrix.
- B: evidence register.
- C: reviewer edits and approvals.
- D: factory provenance (LLM, versions, prompt hashes) and agent evaluation results (P5).

**Coverage matrix columns.**
- Checklist ID and clause.
- Coverage: Evidenced, Partial, Gap, N/A, or Out of factory scope.
- Evidence IDs.
- Report section.
- Test RAG, where the clause is test-based.
- Reviewer note.

Coverage % = Evidenced ÷ (all items − N/A − Out of scope). Coverage and RAG are separate: a Red test can be fully evidenced. The ss123-report skill currently uses the labels "met / partly met / not met". These labels should replace them, because "met" reads as a compliance claim.

**Independence controls (P4).**
- **What the validator agent sees:** the inventory record, the generated documentation, the legacy and Python code, the data, the parity report and a read-only evidence store.
- **What it does not see:** the developer agent's prompts, messages, reasoning or rejected drafts.
- **Re-performance:** the toolkit recomputes every metric in a separate validation run from the approved artefacts. It never reuses metrics from the Document or Redevelop stages. If a figure quoted in the model documentation differs from the re-performed value by more than 1e-9, that is a finding.
- **No editing:** it cannot change developer artefacts.
- **Optional:** it can run on a different LLM family.
- **Human validator:** must be neither the developer nor the owner (4.1(d), Intro 2.14).

## 5. Metric and test suite

**Conventions.**
- y = 1 means default. PD = P(y = 1). A higher score means lower risk.
- In fairness tests, the favourable outcome is "approve" and a qualified applicant is one with y = 0.
- Grades are adjacent score deciles, merged until each grade has at least 10 expected defaults and 10 expected non-defaults.
- Confidence intervals come from a stratified bootstrap: B = 1,000, seed 42, percentile 95%.
- Splits are set in spec 02. The default is a stratified 70/30 dev/val split with seed 42.
- Per-grade and per-group p-values are Holm-adjusted (`statsmodels.stats.multitest.multipletests(method="holm")`).
- **Fairness thresholds are owned by spec 03 §3.2**, and the values below match it:
  - a group is evaluated only if n ≥ 100 with ≥ 20 defaults;
  - a fairness RED needs the whole 95% CI beyond the threshold; otherwise the result is AMBER "inconclusive".
- RAG is written as G / A / R.
- No public UK source sets numeric validation thresholds. The values below are conventions (R), significance conventions (S) or our judgement (J).
- † marks stretch items.

| ID | Metric | Definition / formula | Implementation | RAG (G / A / R) | Applies to |
|---|---|---|---|---|---|
| DQ-01 | Schema and codes | Types, ranges, codes outside the data dictionary (e.g., EDUCATION not in {1,2,3,4}) | pandas or pandera | A: any undocumented code; R: unexplained schema break (J) | All |
| DQ-02 | Missing values and duplicates | Missing rate per column; duplicate IDs | pandas | < 1% / 1–5% / > 5% missing (J) | All |
| DQ-03 | Group representation | n and default rate per protected group | pandas | A if any group has n < 100 or < 20 defaults; such groups are not scored (J, spec 03) | PD, pricing |
| DISC-01 | AUC, Gini | AUC = P(score of a bad > score of a good); Gini = 2·AUC − 1 (= accuracy ratio) | `sklearn.metrics.roc_auc_score`, bootstrap CI | Behavioural PD: Gini ≥ 0.50 / 0.40–0.50 / < 0.40. Application PD: ≥ 0.40 / 0.30–0.40 / < 0.30. Relative drop vs development: < 5% / 5–10% / > 10% (J) | PD; fraud (supplementary) |
| DISC-02† | AUC change test | S = (AUC_dev − AUC_cur)/s, one-sided ([ECB 2019 §2.5.4.1](https://www.bankingsupervision.europa.eu/activities/internal_models/shared/pdf/instructions_validation_reporting_credit_risk.en.pdf)) | write ourselves | p ≥ 0.05 / 0.01–0.05 / < 0.01 (S) | PD (monitoring) |
| DISC-03 | KS | max over s of abs(F_bad(s) − F_good(s)) | `scipy.stats.ks_2samp(s[y==1], s[y==0]).statistic`; cross-check `toad` | ≥ 0.30 / 0.20–0.30 / < 0.20 (J) | PD, fraud |
| DISC-04 | Gini by segment | DISC-01 within age and limit bands | same | A if any segment < 0.75 × portfolio Gini (J) | PD |
| CAL-01 | Hosmer–Lemeshow | H = Σ_g (O_g − E_g)² / (E_g(1 − E_g/n_g)); df = g − 2 on development data, g on holdout | write ourselves (`scipy.stats.chi2.sf`) | p ≥ 0.05 / 0.01–0.05 / < 0.01 (S). Rejects trivially at large n; read with CAL-04/05 | PD |
| CAL-02 | Brier, BSS | Brier = mean((p − y)²); BSS = 1 − Brier/(ȳ(1 − ȳ)) | `sklearn.metrics.brier_score_loss` | R if BSS ≤ 0; otherwise compare with challenger (J) | PD, fraud |
| CAL-03 | Binomial test by grade | H0: PD_g ≥ true default rate; p = P(X ≥ D_g) with X ~ Bin(N_g, PD_g) | `scipy.stats.binomtest(D, N, PD, alternative="greater")` | Per grade, Holm-adjusted p ≥ 0.05 / 0.01–0.05 / < 0.01 (S). Section R if the portfolio test or ≥ 2 grades are R (J) | PD |
| CAL-04 | Jeffreys test | p = Beta_cdf(PD_g; D + ½, N − D + ½), per grade and portfolio ([ECB 2019 §2.5.3.1](https://www.bankingsupervision.europa.eu/activities/internal_models/shared/pdf/instructions_validation_reporting_credit_risk.en.pdf)) | `scipy.stats.beta.cdf` | as CAL-03 (S) | PD |
| CAL-05 | Calibration-in-the-large | A/E = observed DR / mean PD; slope from logit(y) ~ logit(p) | numpy; `statsmodels` GLM Binomial | abs(A/E − 1) ≤ 10% / 10–20% / > 20%; slope 0.9–1.1 is green (J) | PD |
| STAB-01 | PSI | Σ_i (a_i − e_i)·ln(a_i/e_i) over development-decile bins; empty bins floored at 1e-4 | write ourselves; cross-check `optbinning` `ScorecardMonitoring`, `toad` | < 0.10 / 0.10–0.25 / ≥ 0.25 (R: [Yurdakul 2018](https://scholarworks.wmich.edu/dissertations/3208/)); bootstrap CI reported because the cut-offs depend on sample size ([Potgieter et al.](https://arxiv.org/abs/2303.01227)) | All |
| STAB-02 | CSI | PSI for each characteristic on the model's own bins | same | as STAB-01 (R) | PD, pricing |
| STAB-03 | Score-shift attribution | Σ_i (a_i − e_i)·points_i for each characteristic | write ourselves | Information only | PD |
| BT-01 | Out-of-sample | DISC and CAL on the holdout; overfit = relative Gini drop from train to holdout | `train_test_split(stratify=y)` | < 5% / 5–10% / > 10% (J) | All |
| BT-02 | Out-of-time | Same tests on a later period | split by time | as DISC/CAL | Fraud only (ULB `Time`, PaySim `step`); not possible for PD or pricing, so a finding is raised automatically |
| BENCH-01 | ML challenger | `HistGradientBoostingClassifier` (fixed hyperparameters, 5-fold CV) on raw features; ΔAUC with paired bootstrap CI | scikit-learn | ΔAUC < 0.02 / 0.02–0.05 / > 0.05 with CI excluding 0 (J) | PD, fraud (pricing: Poisson loss) |
| BENCH-02† | Alternative binning | `optbinning.BinningProcess` + logistic: same theory, different implementation (3.3(b)(iii)) | optbinning | A if Gini differs by > 0.03 (J) | PD |
| BENCH-03 | Rank and decision agreement | Spearman ρ of scores; swap set = % of decisions that change at an equal approval rate | `scipy.stats.spearmanr` | A if swap set > 10% (J) | PD, fraud |
| SENS-01 | One-at-a-time shocks | Shock each continuous input by ±10% and ±20%; measure Δ mean PD (relative) and Δ approval rate (pp) | write ourselves | A if one 10% shock moves PD > 10% or approval > 2 pp; R if > 25% or > 5 pp (J) | PD, pricing |
| SENS-02 | Monotonicity | Worsen delinquency (PAY_x + 1); PD must not fall | write ourselves | R if any account's PD falls (J) | PD |
| SENS-03 | Boundary breaches | % of records outside development ranges or with unseen categories (fn 7) | write ourselves | < 1% / 1–5% / > 5% (J) | All |
| SENS-04† | Parameter uncertainty | β_j ± 1.96·SE_j → Δ approval rate | write ourselves | Information only (3.4, fn 20) | PD, pricing |
| STRESS-01† | Forward-looking scenario | 10% of accounts one delinquency bucket worse, bills +10% | write ourselves | Information only (illustrative) | PD |
| EXPL-01 | Information value | IV = Σ (g_i − b_i)·ln(g_i/b_i) | write ourselves | < 0.02: drop; > 0.5: check for leakage (R: Siddiqi, prior knowledge) | PD |
| EXPL-02 | Signs and monotonicity | Convention WoE = ln(g_i/b_i), so WoE coefficients must be negative in a PD model | write ourselves | R on any wrong sign (J) | PD |
| EXPL-03 | Multicollinearity | VIF | `statsmodels.stats.outliers_influence.variance_inflation_factor` | ≤ 5 / 5–10 / > 10 (R) | PD, pricing |
| EXPL-04 | Reason codes | Top 3 characteristics by points shortfall from their maximum, for every decline | write ourselves | R if any decline lacks a reason | PD |
| EXPL-05† | SHAP comparison | Challenger mean abs(SHAP) ranking vs champion IV ranking (Spearman) | `shap.TreeExplainer` | A if a top-5 challenger driver with IV > 0.1 is missing from the champion (J) | PD, fraud |
| FAIR-01 | Demographic parity difference | max_g AR_g − min_g AR_g (AR = approval rate) | `fairlearn.metrics.demographic_parity_difference(y_true, approve, sensitive_features=s)` | ≤ 0.05 / 0.05–0.10 / > 0.10 (J) | PD |
| FAIR-02 | Equal opportunity difference | max − min over groups of P(approve given y = 0) | `fairlearn.metrics.equal_opportunity_difference(1 − y, approve, sensitive_features=s)`; **flip the label** | ≤ 0.05 / 0.05–0.10 / > 0.10 (J) | PD |
| FAIR-03 | Disparate impact ratio | min_g AR_g / max_g AR_g | `fairlearn.metrics.demographic_parity_ratio` | ≥ 0.90 / 0.80–0.90 / < 0.80. The red line is the four-fifths rule (R, [29 CFR 1607.4(D)](https://www.law.cornell.edu/cfr/text/29/1607.4)); the amber band is (J) | PD |
| FAIR-04 | Adverse impact ratio | AR_g / AR_ref for each group; ref = most-favoured or designated group (e.g., male, age 35–44) | `MetricFrame(metrics=selection_rate).by_group` | as FAIR-03, per group | PD |
| FAIR-05 | Within-group calibration and discrimination | O/E defaults per group (CAL-04/05 per group); AUC per group | own code + `scipy.stats.binomtest`; `MetricFrame` + `roc_auc_score` | O/E within 0.9–1.1 / outside it / outside 0.8–1.25; AUC gap ≤ 0.03 / 0.03–0.05 / > 0.05 (J, spec 03) | PD |
| FAIR-06 | Proxy analysis | Cramér's V between each binned feature and each protected attribute; joint proxy test: a cross-validated logistic model predicting the attribute from all model inputs | `scipy.stats.contingency.association(method="cramer")`; `LogisticRegressionCV` + `roc_auc_score` | Flag V ≥ 0.30; flag joint AUC ≥ 0.70 (J, spec 03) | PD, pricing |
| FAIR-07 | Direct use as input | Static scan of the feature list | write ourselves | SEX or nationality as input is RED, which becomes a Critical finding. AGE as input is AMBER plus an OWNER INPUT for para 20A evidence | PD, pricing |
| FR-01–03† | Fraud | PR-AUC (`average_precision_score`); recall and precision at an alert budget (top 0.5%); alert-rate PSI | scikit-learn, STAB-01 | Relative drop vs development: > 10% A, > 20% R (J) | Fraud |
| PR-01–03† | Pricing | Exposure-weighted Poisson deviance (`mean_poisson_deviance(..., sample_weight=exposure)`); A/E by decile and factor level; normalised Gini and double lift against a Poisson HGB | scikit-learn; write ourselves | A/E within ±5% / 5–10% / > 10% (J) | Pricing |

**Fairness groups.**
The groups follow spec 03 §3.1:
- **Taiwan:** SEX; age band (< 25, 25–34, 35–44, 45–54, 55+); MARRIAGE; and EDUCATION for proxy analysis only (education is not a protected characteristic).
- **German:** age; the personal-status code `famges`, from which sex cannot be recovered; foreign worker, which has small n.
- **ULB fraud:** no protected attributes, so fairness is recorded as "not testable".
- **Cut-off:** decisions use the legacy cut-off plus a ±5 pp sweep. If a model has no cut-off, the riskiest 20% are declined (*Assumption*).

**Legal notes.**
- **Four-fifths rule.** This is US employment guidance, and we use it only as a screening flag.
- **Indirect discrimination.** Under the Equality Act it can be objectively justified as "a proportionate means of achieving a legitimate aim" ([s.19](https://www.legislation.gov.uk/ukpga/2010/15/section/19)). A Red result therefore becomes a finding that calls for justification, not a legal conclusion.
- **Age.** Financial services may differentiate by age only where the risk assessment uses relevant information from a source on which it is reasonable to rely ([Sch 3 para 20A](https://www.legislation.gov.uk/ukpga/2010/15/schedule/3/paragraph/20A)).
- **Marital status.** Part 3 (services) does not apply to marriage and civil partnership ([s.28(1)(b)](https://www.legislation.gov.uk/ukpga/2010/15/section/28)), so we monitor it as a Consumer Duty outcome only.
- **Sex.** We found no financial-services exception for sex in credit. *Assumption:* the RAI owner confirms this.

**RAG to findings.**
- **Red** creates a draft finding, High by default.
- **Critical** applies to:
  - an unexplained L4 parity mismatch;
  - SEX used as an input (FAIR-07);
  - target leakage confirmed by a human.
- **Amber** gives Medium on a Tier 1 model and Low on Tier 2–3.
- **Section RAG** is the worst test RAG in the section (J).
- **Expected severities for spec 03's planted-defect mutants (C20):**

  | Mutant | Detected by | Severity |
  |---|---|---|
  | Coefficient sign flip | EXPL-02 | High |
  | Target-leak feature | EXPL-01 and human confirmation | Critical |
  | SEX added as input | FAIR-07 | Critical |
  | Intercept shift | CAL-05 | High |
  | Drifted sample | STAB-01 | High |

**Testing our own calculator (4.3(a)(ii) applied to the factory).**
- Each metric's unit test compares it with an independent implementation on fixed fixtures (spec 03 C18):
  - AUC against `scipy.stats.mannwhitneyu` (U/(n₁n₀));
  - KS against `toad`;
  - PSI against `optbinning`;
  - Jeffreys against the ECB formula;
  - fairness against `MetricFrame`.
- *Effort estimate (inference):* about 2 person-days for the toolkit and its tests, about 2 for parity, and about 1.5 for the templates.

## 6. Parity test specification

**Golden inputs from the legacy run.** These are the add-legacy-model skill's files in `legacy_models/<id>/baseline/`, checksummed in `SHA256SUMS`:
- **`coefficients.csv`**, from `ods output ParameterEstimates=pe ConvergenceStatus=cs ResponseProfile=rp;`. Export it after `format _numeric_ best32.;`, because default display formats drop digits. For the R model, use `sprintf("%.17g")`, because `write.csv` keeps only 15 significant digits.
- **`scored.csv`**: one row per record across dev, val and scoring files. Columns: ID, raw inputs, bin and WoE for each characteristic, linear predictor, PD, points for each characteristic, total score and decision.
- **`bins.csv` and `scaling.json`**: the bin edges and WoE constants, and the PDO, base score and odds.
- **The SAS log**, parsed for "Probability modeled is …", convergence status, deleted observations and separation warnings.

The tolerances below go into `parity.yaml`, which is approved at G1. Changing any of them needs a `docs/DECISIONS.md` entry (docs/RULES.md rule 5). The one pre-agreed exception is gotcha G12: if a baseline, for example provided code, was exported at limited precision, the L2 tolerance becomes half a unit of the last exported digit, with a DECISIONS entry.

**Two runs.**
- **Run A (frozen):** Python scoring with the legacy coefficients. This isolates implementation: binning, WoE, scaling, rounding and cut-off.
- **Run B (refit):** Python re-estimates on the same development rows with the frozen variable list. This tests estimation and 3.5(a) replicability.
- *Assumption:* Run B is the production candidate; the coordinator should confirm.

| Level | Compared | Run A tolerance | Run B tolerance |
|---|---|---|---|
| L0 (pre-check) | Record IDs and N; bin of each record for each characteristic; WoE | IDs and N identical; bins 100%; max abs WoE difference ≤ 1e-12 | same |
| L1 Coefficients | Each β_j, mapped by name and level; SE_j | n/a (copied) | `numpy.testing.assert_allclose(b_py, b_sas, rtol=1e-6, atol=1e-6)`; SE rtol 1e-4 |
| L2 PDs | PD per record, all files | max abs difference ≤ 1e-10 | ≤ 1e-6 |
| L3 Scores | Points per characteristic and total score | Identical except rounding ties (unrounded value within 1e-9 of .5) | Identical except ties within 1e-6 of .5; ties ≤ 0.1% of N, each one listed |
| L4 Decisions | Approve, decline (refer) at the legacy cut-off | 100% agreement | 100% agreement |

**Supplementary checks.** These are reported but never sufficient on their own:
- ΔAUC and ΔKS ≤ 1e-6;
- PSI between legacy and Python scores < 1e-4;
- Spearman ρ ≥ 0.999999;
- both models scored against actual holdout defaults, which is 3.3(c) parallel outcomes analysis.

**Parity status.**
- **PASS:** every level is within tolerance.
- **PASS-EXPLAINED:** L1 or L2 is outside tolerance, but L3 meets the tie rule, L4 is 100%, and every deviation matches a benign signature and has human approval.
- **FAIL:** anything else. FAIL blocks Validate at gate G3.

SAS stops when GCONV ≤ 1e-8. If Run B fails L1, re-run both sides with `GCONV=1E-12` and Python `tol=1e-12`, and report the result as "explained: legacy convergence". *Assumption:* the tolerances will be checked on real exports on day 1.

**Known default differences.**

| Issue | SAS PROC LOGISTIC | R `glm` | statsmodels | Symptom | Automated detection → reported as |
|---|---|---|---|---|---|
| Event modelled (G1) | First ordered level: Y = 0 for a 0/1 target (ORDER=FORMATTED), unless `EVENT='1'` or `DESCENDING` | P(y = 1) | P(endog = 1) | Every β, including the intercept, flips sign; PD_py ≈ 1 − PD_sas | Parse "Probability modeled is"; test β_py ≈ −β_sas → *fixed: event level* |
| CLASS coding (G2) | `PARAM=EFFECT`, `REF=LAST` | `contr.treatment`, first level as reference | Formula API: treatment, first sorted level. We build design matrices explicitly instead | Class β and intercept differ; PDs identical | L1 fails, L2 passes; re-express in effect coding and compare again → *explained: parameterisation* |
| Level order (new G13) | ORDER=FORMATTED (sorted by formatted value) | Locale-dependent sort | pandas sorted values | Wrong reference level ("10" sorts before "2") | Compare level-mapping tables → *fixed* |
| Convergence (G3) | Fisher scoring, GCONV=1E-8, MAXITER=25 | IWLS, `epsilon=1e-8` on deviance, `maxit=25` | GLM IRLS `tol=1e-8`, `maxiter=100`; Logit Newton `maxiter=35` | β differ at 1e-7 to 1e-4 | Difference shrinks when both sides are tightened → *explained: convergence* |
| Separation (new G14) | Warns that estimates may not exist | "fitted probabilities numerically 0 or 1" | Perfect-separation warning | Huge β, unstable SEs | Parse logs; flag abs(β) > 10 → *model finding* |
| Weights (G8) | `WEIGHT` scales the likelihood; `FREQ` replicates rows | `weights=` (prior weights) | GLM `freq_weights` vs `var_weights`; Logit has none | β match but SE, N or df differ | Static scan for WEIGHT/FREQ; compare N, sum of weights and SE ratios → *explained/fixed* |
| Missing values (G4) | Rows with any missing model variable are dropped; in comparisons missing is lower than any number, so `if x < c` is true for missing x | `na.omit` | Array API `missing='none'` (no check); formula API drops rows | N differs; L0 mismatches on rows with missing values | Compare N used; locate mismatches → *fixed: missing semantics* |
| Binning and WoE (G6, G7) | Author's `<` vs `<=`; hard-coded WoE constants; sign convention; zero-cell smoothing | package-dependent | `pandas.cut(right=True)` | L0 mismatches exactly at cut points; WoE coefficients flip while intercept and PDs are unchanged | Mismatch locator; sign-pattern test → *fixed: edges / WoE convention* |
| Selection (G11) | `SELECTION=STEPWISE`, SLENTRY = SLSTAY = 0.05 | `step()` on AIC | none | Different variable sets | Compare final variable lists → *by design: final list frozen* |
| Rounding (G5, G12) | `ROUND` rounds halves away from zero (with fuzzing); `ROUNDE` rounds half to even | `round` half to even | `round` and `numpy.round` half to even | 1-point L3 differences at .5 ties | Tie classifier; implement SAS rounding as sign(x)·floor(abs(x) + 0.5) → *fixed: rounding* |
| Scaling (new G15) | Author-defined odds (good:bad), PDO, base points | — | — | score_py = a + b·score_sas with b ≠ 1 or a ≠ 0 | Linear fit of the two scores → *fixed: scaling* |
| Cut-off operator (G9) | Author's `>=` vs `>` | — | — | L4 mismatches only for scores exactly at the cut-off | Inspect mismatching rows → *fixed: operator* |
| Offset / prior correction (G10) | `OFFSET=`, or an oversampling adjustment in a DATA step | `offset=` | `offset=` | Intercept differs, slopes match | Static scan of the code; intercept-only diff → *fixed* |

**Diagnosis.** The order follows the skill's gotcha catalogue: row counts (G4) first, then signs (G1), coding conventions (G2, G6), rounding and edge cases (G5, G7, G9), and finally numerical issues (G3, G8, G10, G12). G13–G15 are proposed additions to the catalogue. A failure that matches no signature is "unexplained", which means FAIL and escalation to a human with the signature summary.

**Outputs.**
- `runs/<run_id>/parity.json`;
- report §5;
- MLflow metrics `parity.max_abs_beta_diff`, `parity.max_abs_pd_diff`, `parity.points_mismatch_rate`, `parity.decision_agreement`;
- pytest markers `parity_l0` to `parity_l4`.

Each parity note records its level, signature, classification (fixed, explained-benign or unexplained), evidence IDs and approver.

**Demo hook.** The legacy SAS omits `EVENT='1'` and includes one CLASS variable. The first Python attempt therefore trips the first two rows, and the classifier explains both.

## 7. Findings taxonomy and validation opinions

| Severity | Definition | Typical triggers | Action and deadline (*Assumption*) |
|---|---|---|---|
| Critical | Outputs unreliable, or use unsafe or unlawful | Unexplained L4 mismatch; SEX as input; confirmed leakage; wrong target | Stop or restrict use now; fix before approval; escalate (5.2, 5.3) |
| High | Could materially misstate outputs or decisions | Red discrimination, calibration or PSI; no out-of-time test on Tier 1; DIR < 0.80 without justification | Plan within 90 days; interim mitigant, PMA or restriction |
| Medium | Moderate weakness or evidence gap | Amber results on Tier 1; DRIFT items; undocumented codes; tier mismatch | Within 180 days |
| Low | Minor; good practice | Amber on Tier 2–3; wording gaps | By the next revalidation |
| Observation | For information only | — | None |

*(Drift severity and drift recommendations now come from code, D-042, D-057 and D-058: High for adjustments, overrides, cut-offs, the tier, a changed method and an instruction aimed at automated reviewers; Medium for variables, performance, limitations and use; Low otherwise.)*

Spec 00's `Finding.severity` enum is currently High/Medium/Low. This spec proposes adding Critical and Observation, because "Not fit for use" needs a blocking level that is distinct from High (§9).

**Opinion categories.** Deterministic code computes a floor from the findings the human validator has confirmed. The agent never proposes the opinion (spec 03 §5):
1. **Fit for use:** no Critical or High findings, and at most 3 Medium (J). *(The Medium count is superseded by contract C5, D-016: the floor uses Critical and High only, as `compute_opinion_floor` does; I-09.)*
2. **Fit for use with conditions:** at least 1 High, or more than 3 Medium, each with an owner, a due date and an interim mitigant.
3. **Fit for restricted use:** High findings that need 5.2 restrictions, such as excluding segments outside the operating boundaries or making a PMA mandatory.
4. **Not fit for use:** any open Critical finding.

The human validator writes the opinion at G4. It may be stricter than the floor freely. *(Superseded by C5, D-016: an opinion more lenient than the floor is refused in code, even with a second approver; I-09.)* Making it more lenient needs a written rationale and a second approver (the G5 Approver), and both are audited.

The existing specs name these categories differently. Spec 00 has three ("Fit with conditions"), and spec 03 has three ("fit with restrictions"). This spec keeps four, because SS1/23 5.2 restrictions are distinct from remediation conditions.

**Example finding.**

```yaml
id: F-M1-004
title: No out-of-time back-testing is possible
severity: High              # rule R-BT-02: missing backward-looking test on a Tier 1 model
ss123: ["3.3(b)(i)", "4.2(a)(v)", "2.3(c)(vi)"]
tests: [BT-02]
evidence: [E-0007-DATA-m1-profile, E-0007-MET-GINI-VAL]   # no date/vintage field; holdout result
description: >
  Development and holdout data come from one six-month window (Apr-Sep 2005)
  [E:DATA-m1-profile]. Holdout Gini is {{ev:M1.val.gini}} [E:MET-GINI-VAL], but
  performance across economic conditions cannot be tested.
impact: Discrimination and calibration may degrade; drift monitoring is the only early warning.
recommendation: Obtain two later performance windows and rerun DISC/CAL; meanwhile run STAB-01 and CAL-04 monthly.
restriction_5_2: none
owner: OWNER INPUT REQUIRED
due: sign-off + 90 days
raised_by: A4-validator 0.3.0 (rule R-BT-02)
confirmed_by: <named human validator>, gate G4
```

## 8. Monitoring and re-validation triggers (stretch)

The frequencies below are for Tier 1. Tier 2 and Tier 3 run at the section 2.2 frequencies. Drift for the demo is simulated by reweighting the holdout (for example, oversampling age < 30 and high utilisation) and is labelled synthetic.

| Trigger | Test | Frequency (Tier 1) | Amber action | Red action |
|---|---|---|---|---|
| Score drift | STAB-01 | Monthly | Investigate; 2 ambers in a row escalate | Revalidation ticket |
| Characteristic drift | STAB-02 on the top-5 IV characteristics | Monthly | Investigate | Targeted review |
| Discrimination | DISC-01/02 | Quarterly (needs outcomes) | Root-cause analysis (2.3(c)(vi)) | Revalidation |
| Calibration | CAL-04/05 | Quarterly | Recalibration review | Recalibrate or redevelop; consider a PMA (5.1) |
| Boundary breaches | SENS-03 | Monthly | Notify the owner | 5.3 exception |
| Fairness | FAIR-03/04 | Quarterly | Justification analysis | Conduct review and revalidation |
| Material change | Hash change in code, data or features | On event | — | Parity and development testing before release (3.3(c)) |
| PMA persistence | PMA active for more than 2 quarters | Quarterly | — | Revalidation (5.1(f)(iii), 5.1(g)) |
| Calendar | `next_validation_due` | Daily | Due within 60 days | Overdue: 5.3 exception |
| Factory LLM | Provider model version or prompt hash change | On event | — | Re-run the agent evaluation suite (SS-AI.3) |

## 9. Open questions and checks for critics

**Open questions for the coordinator.**
1. **Seeded defects in M1**, to be agreed with spec 02 and the add-legacy-model answer key.
   - I support spec 03's proposal: AGE as a real input (which triggers the para 20A OWNER INPUT) and SEX only in a planted-defect mutant. The demo opinion then lands on "with conditions", not "Not fit".
   - Seeded drift should include a target-horizon mismatch (doc "12-month PD" vs code "next month"), a cut-off drift (e.g., 540 vs 560) and one simple PMA overlay, so that Principle 5 is exercised rather than marked N/A.
2. **Production cut-off value**, needed for L4 and fairness. *Assumption:* decline the riskiest 20%, as in spec 03.
3. **Run B (refit) or Run A (frozen port)** as the production candidate.
4. **Conflicts to resolve:**
   - the Finding severity enum (add Critical and Observation; spec 00 §5);
   - opinion categories (4 here vs 3 in specs 00 and 03);
   - coverage labels (Evidenced/Partial/Gap/N/A/Out of scope vs the skill's "met/partly met/not met");
   - adding the DOC evidence type to spec 00;
   - the Monitor agent's tier (Tier 2 under this rule vs Tier 3 in spec 03).
5. **Is a second LLM family available** for the validator (P4, D-012)?

**What critics should check.**
- Clause references against the April 2026 PDF, especially:
  - 3.6 is "Supporting systems";
  - 4.4(c)(iv) "parallel outcomes analysis" means "whether new data should be included in model calibration", which differs from 3.3(c);
  - fn 23 defines "exceptions".
- No (J) threshold is presented anywhere as regulatory.
- Statistical caveats:
  - HL over-rejects at n = 30,000;
  - binomial and Jeffreys tests assume independent defaults, so they are too strict under default correlation;
  - German Credit (1,000 rows, 300 bads) gives wide CIs;
  - small groups such as MARRIAGE = 0.
- The label flip in FAIR-02 (Fairlearn treats `pos_label=1` as the favourable outcome).
- Whether the parity tolerances hold with real SAS exports.
- Whether the tier rule gives sensible tiers for all models and agents.
- That the coverage matrix does not show out-of-scope governance clauses as green.
- Length: about 7,300 words against a 2,000–3,000 target (about 3,200 prose, about 4,100 in tables). The tables in §1 and §5 could move to an appendix file if the blueprint needs a shorter spec.

**Sources not linked inline.**
- SAS: [MODEL statement defaults](https://support.sas.com/documentation/cdl/en/statug/68162/HTML/default/statug_logistic_syntax22.htm), [CLASS statement defaults](https://support.sas.com/documentation/cdl/en/statug/63033/HTML/default/statug_logistic_sect006.htm), [missing values](https://support.sas.com/documentation/cdl/en/statug/63962/HTML/default/statug_logistic_sect029.htm), [ROUNDE](https://support.sas.com/documentation/cdl/en/lefunctionsref/63354/HTML/default/n02h2rvq30k869n164ccmcwvhqyk.htm), [SAS blog on round-to-even](https://blogs.sas.com/content/iml/2019/11/11/round-to-even.html).
- R: [glm.control](https://stat.ethz.ch/R-manual/R-devel/library/stats/html/glm.control.html), [contrasts](https://stat.ethz.ch/R-manual/R-devel/library/stats/html/contrast.html), [Round](https://stat.ethz.ch/R-manual/R-devel/library/base/html/Round.html).
- statsmodels: [Logit.fit](https://www.statsmodels.org/stable/generated/statsmodels.discrete.discrete_model.Logit.fit.html), [GLM.fit](https://www.statsmodels.org/stable/generated/statsmodels.genmod.generalized_linear_model.GLM.fit.html).
- Fairlearn: [API reference](https://fairlearn.org/main/api_reference/index.html).
- Equality Act 2010: [s.13](https://www.legislation.gov.uk/ukpga/2010/15/section/13).
- Data: [UCI 350](https://archive.ics.uci.edu/dataset/350/default+of+credit+card+clients).
- Basel Committee: [WP14, validation of internal rating systems](https://www.bis.org/publ/bcbs_wp14.htm) (not re-fetched).
