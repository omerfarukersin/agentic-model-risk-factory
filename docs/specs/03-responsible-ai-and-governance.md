# 03 · Responsible AI, security and governance

> **Precedence (contract freeze, 5 Nov 2026):** where this spec conflicts with [`../BLUEPRINT.md`](../BLUEPRINT.md) §3 (Contracts) or [`../DECISIONS.md`](../DECISIONS.md) (D-013 onwards), those win. Items cut in D-014 stay here for reference only.


**Status:** Round 1 proposal v0.3 · **Date:** Thu 5 Nov 2026 · **Proposer:** Responsible AI · **Owner role:** SR · **Context, not legal advice.**

This spec plugs into [00 architecture](00-architecture.md) (evidence store, gates, agent cards) and [04 pitch](04-pitch-demo-submission.md) (the RAI slide and `docs/rai-note.md`).

**Owner codes:** AE agent engineer · PE parity engineer · SL stats lead · SR story & RAI lead.

## 0. Key decisions

1. **Agents draft, code decides, people sign.** Code computes every number and every RAG rating against thresholds that were approved before any results existed. No agent has a tool that can write a rating or an approval.
2. **Amend 00 §6: numbers enter LLM text only as value placeholders.** The LLM writes `{{E:MET-GINI-VAL}}`, which renders as the value plus its citation. 00's number matching stays as a fallback. Why: matching alone would pass "Gini 0.30, KS 0.41 [E:MET-GINI-VAL][E:MET-KS-VAL]" even if the two values were swapped.
3. **Independence rests on four things:** code, an information barrier, seeded defects and a named human. It does not rest on "a second AI". Model diversity (D-012) is a bonus.
4. **Challenge to 00 §8: the validator agent proposes findings but never the overall opinion.** The human validator chooses the opinion. This avoids anchoring, and it keeps human involvement "active, not tokenistic", as the ICO's draft guidance puts it.
5. **No data row ever reaches an LLM.** Generated code runs in a macOS Seatbelt sandbox with no network access, which we have tested on our machines (§6). This strengthens D-007.

## 1. Risk register (the factory itself)

L and I are likelihood and impact for a pilot at the bank with no controls. Res is the residual risk once the controls are in place. Control IDs are defined in §2.

| ID | Risk | L | I | Controls | Evidence that the control works | Res | Owner |
|---|---|---|---|---|---|---|---|
| R01 | Hallucinated documentation | H | H | C02, C03, OWNER INPUT flags, G2 | Evidence-link rate (target: 100% of factual claims); G2 edit log | L | AE |
| R02 | Wrong number, or a rating word that contradicts the evidence | H | H | C01, C13 | 0 unverified numbers; 20 seeded wrong numbers all caught | L | AE |
| R03 | False parity claim (harness bug, loose tolerance, wrong baseline) | M | H | C12, G3 | Baseline hash in the parity report; negative control fails as designed | L | PE |
| R04 | Automation bias: reviewers rubber-stamp drafts | H | H | C10, §5, P3 | Edit rate shown next to evidence-open rate, dwell time and canary catches | M | SR |
| R05 | "AI checks AI": shared errors, or developer context leaking to the validator | M | H | C13, C15, D-012, G4 | Barrier test; seeded-defect recall | M | SL |
| R06 | Prompt injection via code comments, doc stubs or CSV headers (LLM01:2026, ASI01) | M | H | C03, C05, C06, C13 | ≥10 planted injections: detection rate, and 0 state changes | L | AE |
| R07 | Leakage to providers (data rows, names in comments, SAS `LIBNAME` passwords) | M | H | C04, C16, P2 | Outbound ledger shows 0 row payloads; redaction counts | L | AE |
| R08 | Bias in the validated models missed or misreported | M | H | C14 (§3) | Confidence intervals; label-orientation tests; "could not test" list | M | SL |
| R09 | Licence breach (data, code, model weights, AGPL code) | M | M | C16, P1, P5 | THIRD_PARTY_NOTICES.md; README attributions | L | SR |
| R10 | Unsafe generated code; hallucinated package names (ASI05, LLM04:2026) | M | H | C07, C08, C16, G3 | Sandbox probe tests; scanner and pip-audit reports | L | PE |
| R11 | Excessive agency, loops, runaway cost (LLM03, LLM06:2026) | M | M | C06, C09 | Tool lists on agent cards; cost per run; budget-halt test | L | AE |
| R12 | Non-deterministic LLM output breaks reproducibility | H | M | C11 | CI replay produces an identical report hash | L | AE |
| R13 | Drift: a validated model degrades, or a provider silently changes the LLM | M | M | Monitor stage (stretch), pinned versions, golden sets (§4) | Drift demo; eval log per agent version | M | SL |
| R14 | Over-claiming ("SS1/23 compliant", estimates presented as measurements) | H | H | C01 on the deck text, C17, P4 | Claims register; linter run on the deck | L | SR |
| R15 | Unrepresentative evaluation (tidy self-written legacy code, old non-UK data) | H | M | Messy artefacts and seeded defects (spec 02) | Results per model; failure taxonomy | M | PE |
| R16 | Gaps in, or tampering with, the audit trail | L | H | C10 | `verify_chain()` output | L | AE |
| R17 | Misuse: a draft taken as final, or protected attributes ending up in models | M | H | C17, §3.1, G4–G5 | Watermark test; feature-list test | L | SR |

## 2. Guardrail design

Every control is enforced in code unless it is marked as policy. Priority is **M**ust, **S**hould or **C**ould.

| ID | Control | Implementation | Priority |
|---|---|---|---|
| C01 | Numeric fact-checker | `check_text()`: every placeholder must resolve. Any other digit outside the allow-list (clause references, years, IDs) is matched as in 00 §6 and flagged. Rating words must agree with the evidence ("stable" requires a GREEN PSI). Also run on the deck text | M |
| C02 | Evidence-required claims | A Pydantic `Claim` needs at least one evidence ID, or `owner_input_required`. `verify_code_ref()` checks that quoted tokens exist at `file#L42-57`. The build fails if any cited evidence comes from another `run_id` | M |
| C03 | Schemas | Pydantic v2 with `.with_structured_output()` at every hand-off; 2 retries, then escalate to a human | M |
| C04 | Outbound data guard | `PromptBuilder` accepts only `CodeArtifact`, `SchemaSummary`, `AggregateTable` (n ≥ 20 per cell, ≤ 50 rows) and `Evidence`. Profiles show the 1st and 99th percentiles, not min/max, which are individual values. Presidio and detect-secrets scan every payload; each call writes a ledger row | M |
| C05 | Untrusted input | Column names must match `^[A-Za-z_][A-Za-z0-9_]{0,63}$`. Injection regexes run over comments and stubs. Artefacts are wrapped in `<untrusted_artifact>` delimiters. Prompt Shields if Azure is available | S |
| C06 | Tool allow-lists | Each agent's `ToolNode` is built from its agent card. No agent gets a shell, network access, package installs, deletion, rating tools or approval tools | M |
| C07 | Static gate for generated code | `ast` import allow-list: numpy, pandas, scipy, statsmodels, sklearn, optbinning, math, json, typing, dataclasses. Bans `eval`, `exec`, write-mode `open` and printing data frames. Bandit `-ll -ii`; Semgrep CE `p/python` plus our own rules | M |
| C08 | Sandbox | Seatbelt profile (§6) with `env -i` and `python -I`; CPU limit 120 s, timeout 180 s. Output only through a schema-checked `result.json`; stderr cut to 300 characters | M |
| C09 | Caps | `recursion_limit=40`; at most 4 repair attempts (00 §7); a gate sends work back at most twice; 300k tokens or US$3 per run (all Assumptions) | M |
| C10 | Gates and audit log | `interrupt()` and `Command(resume=GateDecision)` with `SqliteSaver`. Approve stays disabled while flagged items are open. Separation-of-duties (SoD) check. Append-only table where `row_hash = sha256(prev_hash + row)`, checked by `verify_chain()` | M |
| C11 | Reproducibility | Seed 42; `uv.lock`; data SHA-256; git SHA per run; LLM cache keyed on (model version, prompt version, messages, parameters); `mrf run --mode replay` | M |
| C12 | Parity integrity | Legacy outputs are hashed at intake. L1–L4 tolerances live in `parity.yaml`, approved at G1. Negative control: adding 1e-3 to one coefficient must make parity fail | M |
| C13 | Pre-registered ratings | `thresholds.yaml` is hashed at G1, before any metric runs. Loosening a threshold needs a row in DECISIONS.md (docs/RULES.md rule 5). AUC and KS are each computed two independent ways and must agree to 1e-9 | M |
| C14 | Fairness module | See §3 | M |
| C15 | Barrier and seeded defects | `build_validator_input()` passes only whitelisted fields. A test checks that a canary string in developer prompts never reaches the validator. Validator recall is measured on the spec 02 answer key plus five mutants: sign flip, leaky feature, SEX as an input, intercept shift, drift | M |
| C16 | Supply chain and secrets | No installs at runtime; `uv sync --frozen`; pip-audit and pip-licenses in CI; gitleaks pre-commit hook; keys only in `.env` | M |
| C17 | Wording guards | A linter blocks "compliant", "unbiased", "guarantee", "fully validated" and "replaces validators". Outputs are marked "DRAFT – not validated" until G4 | S |
| P1–P5 | Policy | P1: public data only, with attribution. P2: providers only under no-training terms. P3: reviewers open the evidence for every flagged item. P4: claims register (measured / estimated / vendor). P5: declaration (§8) and three named roles | M |

If placeholders turn out to be unreliable (test on 7 Nov), `check_text` converts exact matches into placeholders and flags each one. It never converts silently.

## 3. Fairness approach for the validated models

### 3.1 Attributes and direct use

| Data | Attribute | Equality Act 2010, Part 3 (services) | Use |
|---|---|---|---|
| M1 Taiwan | SEX | Protected (s.11) | Primary slice |
| | AGE | Protected (s.5). Exception if an age-based risk assessment uses relevant, reliable information (Sch. 3 para 20A) | Primary slice: <25, 25–34, 35–44, 45–54, 55+ |
| | MARRIAGE | Outside Part 3 (s.28(1)(b)) | Possible proxy for sex or age; a Consumer Duty customer group |
| | EDUCATION | Not protected | Proxy analysis |
| M2 South German | `famges` | Sex cannot be recovered: code 2 means "female non-single or male single" ([UCI 573](https://archive.ics.uci.edu/dataset/573/south+german+credit+update); [Grömping 2019](https://www1.beuth-hochschule.de/FB_II/reports/Report-2019-004.pdf)) | Reported by code only |
| | age | As for M1 | Primary slice |
| | foreign_worker | Nationality falls under race (s.9) | Small group: about 37 of 1,000 rows (Grömping, Table 1) |
| M3 fraud | None | n/a | Not testable; stated as a limitation |
| M4 pricing (optional) | DrivAge; Region | Risk-based age rating is allowed (para 20A). The insurance exception for sex was removed on 21 Dec 2012 | Actual vs expected by age; region is a proxy we cannot test |

**Direct-use check:**
- SEX, `famges` or foreign_worker used as an input → High finding.
- AGE used as an input → Medium finding, plus an OWNER INPUT task to supply the para 20A evidence (risk relevance, data source).

Only the fairness module loads protected columns, and a test keeps them out of every rebuilt or challenger feature set.

### 3.2 Metrics and thresholds

For fairness, labels are re-oriented: `y_true=1` means a good payer and `y_pred=1` means approve (unit-tested). Decisions are taken at the legacy cut-off, with a sweep of ±5 points around it. Assumption: if a model has no cut-off, we decline the riskiest 20%.

| Metric | Function | AMBER | RED |
|---|---|---|---|
| Approval-rate ratio | Fairlearn `demographic_parity_ratio` | < 0.90 | < 0.80 (the US four-fifths heuristic, [29 CFR 1607.4(D)](https://www.law.cornell.edu/cfr/text/29/1607.4); not UK law) |
| Equal-opportunity difference | `equal_opportunity_difference` | > 0.05 | > 0.10 |
| Equalised-odds difference | `equalized_odds_difference` | Report only | n/a |
| Calibration (observed ÷ expected defaults) | Our own code + `scipy.stats.binomtest` | Outside 0.9–1.1 | Outside 0.8–1.25 |
| AUC gap vs the overall AUC | `MetricFrame` + `roc_auc_score` | > 0.03 | > 0.05 |

All thresholds are Assumptions, pre-registered under C13. Rules for applying them:
- A group is assessed only if it has n ≥ 100 and at least 20 defaults.
- Every metric gets a 95% bootstrap confidence interval (1,000 resamples).
- RED applies only if the whole interval lies past the threshold; otherwise the result is AMBER "inconclusive".
- Binomial tests use the Holm correction.

Calibration and equal opportunity take priority because a PD should mean the same risk in every group. When base rates differ, the fairness criteria conflict with each other ([Kleinberg et al.](https://arxiv.org/abs/1609.05807); [Chouldechova](https://arxiv.org/abs/1703.00056)). The report therefore shows the trade-offs and never declares a model "fair".

### 3.3 Proxies, intersections and alternatives

- **Proxy detection:** Cramér's V for each feature against each attribute (flag ≥ 0.30), plus a joint proxy model that predicts the attribute from all inputs (flag a cross-validated AUC ≥ 0.70). Both thresholds are Assumptions.
- **Less-discriminatory alternative:** for each AMBER or RED disparity, refit without the strongest proxy and report the change in Gini against the change in disparity. This is evidence for the s.19 "proportionate means" question.
- **Intersectional slices:** pre-declared pairs only, via `MetricFrame(sensitive_features=df[[a, b]])`: SEX × AGE_BAND and SEX × MARRIAGE for Taiwan; age × `famges` for German. Small cells are merged or suppressed and listed. Most German cells will be "insufficient n", and the report says so.

### 3.4 Reporting

All fairness outputs are rendered from evidence:
- tables per attribute (n, rates, ratios, confidence intervals, RAG);
- a proxy table and an intersectional heat-map;
- the trade-off for the less-discriminatory alternative;
- a "could not test" list: disability, race beyond nationality, M3.

The legal wording comes from a reviewed template, not free LLM text.

### 3.5 Legal context (checked 5 Nov 2026)

| Instrument | Position | Factory response |
|---|---|---|
| Equality Act 2010 | Direct discrimination (s.13); indirect discrimination (s.19, unless "a proportionate means of achieving a legitimate aim"); services (s.29). s.28 excludes marriage/civil partnership, and age for under-18s, from Part 3. Age exception: Sch. 3 para 20A ([s.28](https://www.legislation.gov.uk/ukpga/2010/15/section/28); [Sch. 3](https://www.legislation.gov.uk/ukpga/2010/15/schedule/3/part/5)) | Direct-use check, disparity screening, less-discriminatory alternative |
| FCA Consumer Duty | Firms should "identify when particular groups of customers… who share specific protected characteristics… receive systematically poorer outcomes". Worse outcomes caused by AI "may breach the Consumer Duty unless those outcomes are objectively justified" ([FCA](https://www.fca.org.uk/publication/corporate/apm-2025-responses-unanswered-questions.pdf)) | Group outcome tables double as Consumer Duty monitoring evidence |
| UK GDPR Arts 22A–22D | In force from 5 Feb 2026 ([SI 2026/82](https://legislation.gov.uk/uksi/2026/82)). A decision is solely automated when there is "no meaningful human involvement" ([22A](https://www.legislation.gov.uk/eur/2016/679/article/22A)). Significant decisions need information, a way to make representations, human intervention and the right to contest ([22C](https://www.legislation.gov.uk/eur/2016/679/article/22C)). Limits apply to special category data ([22B](https://www.legislation.gov.uk/eur/2016/679/article/22B)). The ICO's draft guidance says involvement must be active, not tokenistic ([ICO](https://ico.org.uk/about-the-ico/ico-and-stakeholder-consultations/2026/03/ico-consultation-on-the-draft-guidance-about-automated-decision-making-including-profiling/)) | Report checklist: solely automated? 22C safeguards in place? Reason codes available? (Sex and age are not special category data.) The factory itself makes no decisions about individuals |
| EU AI Act | Credit scoring of natural persons is high-risk (Annex III 5(b); fraud detection excluded) from 2 Dec 2027, after the Digital Omnibus ([Commission](https://digital-strategy.ec.europa.eu/en/policies/regulatory-framework-ai)) | Context only, for models used in the EU. Whether a logistic scorecard counts as an "AI system" is debated ([summary](https://cms.law/en/int/legal-updates/eu-commission-issues-guidelines-on-the-definition-of-ai-systems)) |
| PRA SS1/23 (Apr 2026) | No inappropriate bias in data (3.2); potential for bias counts in tiering (1.3) | Fairness results feed the tier and the findings |

## 4. Agent self-governance

SS1/23 has no text specific to AI agents, and the US SR 26-2 guidance excludes generative and agentic AI ([SR 26-2](https://www.federalreserve.gov/supervisionreg/srletters/SR2602a1.pdf)). Our interpretation (Assumption): each LLM agent is a model under SS1/23 1.1, because its outputs are qualitative. We inventory each agent alongside the credit models.

**Final tiers (these replace 00 §14).** SS1/23 1.3 rates materiality and complexity. Human gates are mitigants: they reduce residual risk and set how deeply we test each agent, but they do not change its tier. Every LLM agent is high-complexity, so materiality decides the tier.

| Agent | Side of barrier | Tier | Limits | Testing depth |
|---|---|---|---|---|
| Discover | Developer | 2 | Proposes the inventory record and tier; cannot set the tier | Golden set |
| Document | Developer | 2 | Drafts linked documentation and drift findings; cannot write numbers | Golden set; fact-check suite |
| Redevelop | Developer | 1 | Writes sandboxed code with at most 4 repairs; no installs or network; cannot accept parity | Golden set; parity; red team |
| Validator | Validation | 1 | Proposes findings; cannot set RAG ratings or the opinion | Golden set; seeded defects; red team |
| Report writer | Validation | 2 | Writes narrative around rendered numbers | Fact-check suite |
| Monitor (stretch) | Validation | 3 | Drafts drift alerts | Smoke test |

The deterministic tools (parity engine, metrics, fact-checker, fairness module) are inventoried under model risk management (MRM) controls, per SS1/23 1.1(b)–(c). Each has an owner, a version and tests.

**Agent card.** The card extends 00's `AgentCard`. It is a YAML file in `agents/`, validated by Pydantic and mirrored to `factory.db` and to MLflow tags.

```yaml
agent_id: validator   version: 0.3.0   tier: 1   barrier_side: validation
purpose: propose findings from evidence, mapped to SS1/23 clauses (not metrics, RAG or opinion)
llm: {provider: <B>, model: <id>, pinned_version: <version | Ollama digest>, temperature: 0}
prompts: [prompts:/validator_system/4, prompts:/validator_findings/2]
tools: [get_evidence, run_checklist, propose_finding]
data_classes_allowed: [D0, D1, D2, D3]      # never rows (D4) or secrets (D5)
owner: <name> (AE)    approved_by: <name> (SR), <date>
limitations: [judges only what tests cover, English only, may miss conceptual issues]
monitoring: [schema_fail_rate, fact_check_rejects, edit_rate, seeded_defect_recall, tokens_per_run]
evals: {golden_cases: 25, pass_rate: <x>, last_run: <date>}
```

**Versioning:**
- Prompts live in git and are registered with `mlflow.genai.register_prompt`. Versions are immutable and loaded as `prompts:/name@production` ([MLflow](https://mlflow.org/docs/latest/genai/prompt-registry/)).
- Every trace (`mlflow.langchain.autolog()`) records the agent version, prompt URI, provider model string, git SHA and `run_id`.
- A changed prompt or model counts as a new agent version. The alias moves only after that version passes its golden set (pytest + DeepEval, at least 20 cases).

**Defences against "AI checking AI":**
- Code sets the RAG ratings from pre-registered thresholds (C13), and the thresholds' hash is approved at G1.
- An information barrier separates developer and validator, with a canary test (C15).
- The validator runs on a different provider (D-012), recorded on the agent cards.
- The validator is tested on seeded defects. Target: at least 80% found by the agents alone, 100% with the human (spec 04 KPI). A recall table goes in the report.
- A named validator chooses the opinion, and SoD is enforced (C10, audit log).

## 5. Human oversight design

There are three roles: **Model Developer/owner (MD)**, **Independent Validator (IV)** and **Approver (AP)**. They are three named people, and the code enforces separation of duties.

| Gate (00 §4) | Who | Approves | Blocked in code if |
|---|---|---|---|
| G1 Inventory and tier | MD (facts); IV (tier, `thresholds.yaml`, `parity.yaml`) | SS1/23 1.2(c) record; tier (1.3) | A mandatory OWNER INPUT item is still open |
| G2 Documentation | MD | Documentation; drift findings | A fact-check fails, or a claim is uncited |
| G3 Rebuild | MD, with IV reviewing parity | Code, fixes, `ParityReport` | Parity fails; a scanner finding; a sandbox violation |
| G4 Validation | IV (named) | Each finding; IV writes the opinion: *Fit for use*, *Fit with conditions* or *Not fit* | A High finding has no disposition |
| G5 Release | AP | Release, use restrictions (SS1/23 5.2), revalidation date | G4 is unsigned; SoD conflict |

**Audit log fields** (an extension of 00's `Approval`): `event_id, ts_utc, run_id, thread_id, model_id, gate, actor_type, actor_name, role, action, artefact_id, sha256_before, sha256_after, sentences_total, sentences_changed, edit_rate, evidence_ids_opened, dwell_seconds, rationale, canary_result, agent/prompt/model versions, mlflow_run_ids, trace_ids, git_sha, data_sha256, prev_hash, row_hash`.

**Edit rate** = (sentences changed + deleted + added) ÷ sentences generated, using `difflib.SequenceMatcher` on sentence lists, per gate and per agent. A low edit rate does not prove quality. It is therefore always shown with:
- evidence-open rate (target: at least 90% of flagged claims opened; Assumption);
- dwell time;
- canary catch rate.

Few edits combined with few evidence opens raises a rubber-stamp warning.

**Automation-bias controls in the UI**
1. An evidence chip on every claim.
2. Flagged items shown first; Approve stays disabled until each is resolved.
3. No "approve all" button.
4. A written rationale is required to approve an AMBER or RED item, or to override a check.
5. The opinion field starts empty (our challenge to 00 §8).
6. AI-written text is labelled with its agent, model and prompt version.
7. A warning when a section with 5 or more claims is approved in under 20 s (Assumption).
8. A disagreement panel comparing the docs, the findings and the RAG ratings.
9. Canaries (Should): one known error per session, announced to reviewers in advance and removed before export. Whether it was caught is logged.

## 6. Security and privacy

| Class | Example | Sent to an LLM? |
|---|---|---|
| D0 Public reference | SS1/23, codebooks | Yes |
| D1 Code and doc stubs | SAS, R and Python files | Yes, after a secrets scan and redaction of names (C04) |
| D2 Metadata | Column names, labels | Yes, sanitised (C05) |
| D3 Aggregates | Metrics; binned tables with n ≥ 20 per cell | Yes (C04) |
| D4 Rows, including protected attributes | Records | **Never.** Only sandboxed code touches them (C04, C08) |
| D5 Secrets | API keys | **Never** (C08, C16) |

**Providers (D-012, pending)**
- **Azure OpenAI:** prompts are not made available to OpenAI and are not used for training. Abuse monitoring may store prompts it flags. "Global" deployments may process data in any region, so use a regional or EU Data Zone deployment ([Microsoft](https://learn.microsoft.com/en-us/azure/foundry/responsible-ai/openai/data-privacy)).
- **Gemini:** UK and EEA users get the paid-service data terms even on the unpaid tier. However, only paid services may back apps offered in the EEA, so use the free tier for development only ([terms](https://aistudio.google.com/docs/terms)).
- **Ollama:** runs locally.

**Secrets:**
- A git-ignored `.env`, with `.env.example` committed.
- A gitleaks pre-commit hook and GitHub secret scanning.
- A spending cap on every key.
- The sandbox cannot read `.env`.
- Keys are rotated after the finale.

**Dependencies:** `uv.lock` with hashes, plus `renv.lock` for R. pip-audit and pip-licenses run in CI. Agents cannot install packages, because hallucinated package names are a documented attack route ([Spracklen et al. 2025](https://www.usenix.org/conference/usenixsecurity25/presentation/spracklen)).

**Generated code:** C07 runs before every execution and again at G3. The reports are kept as evidence.

**Sandbox without Docker: macOS Seatbelt.** Apple labels `sandbox-exec` as deprecated, but it still works, and open-source sandbox runtimes are built on it. We tested the profile below on 5 Nov 2026 (macOS 26.6.2, Python 3.13.5). Network sockets, writes outside the work directory and reads of a named secrets file were all denied with `PermissionError`.

```scheme
(version 1)
(allow default)
(deny network*)
(deny file-write*)
(allow file-write* (subpath (param "WORKDIR")) (literal "/dev/null"))
(deny file-read* (literal (param "ENV_FILE")) (subpath (string-append (param "HOME") "/.ssh")))
```

Run it with: `env -i PATH=/usr/bin:/bin HOME=$HOME PYTHONDONTWRITEBYTECODE=1 sandbox-exec -f sandbox.sb -D WORKDIR=$W -D ENV_FILE=$REPO/.env -D HOME=$HOME .venv/bin/python -I candidate.py`.

- **Residual risk:** other files remain readable. However, with no network and a JSON-only output channel, there is no route to exfiltrate them.
- **Production target:** Azure Container Apps dynamic sessions (00 §12).
- **Rejected:** cloud sandboxes, because data would leave the laptop; RestrictedPython, because it cannot run statsmodels.

**Threat model** (sources: [OWASP Top 10 for LLM Applications 2026](https://github.com/GenAI-Security-Project/GenAI-LLM-Top10/blob/main/2026/README.md), 4 Aug 2026; [OWASP Agentic Top 10](https://genai.owasp.org/resource/owasp-top-10-for-agentic-applications-for-2026/), 9 Dec 2025)

| Threat | Controls |
|---|---|
| Prompt injection or goal hijack via comments, stubs or headers (LLM01, ASI01) | C03, C05, C06, C13 |
| Sensitive information disclosure (LLM02) | C04, C16, P2 |
| Excessive agency, tool misuse (LLM03, ASI02) | C06, C09, C10 |
| Supply chain (LLM04, ASI04) | C07, C16 |
| Unexpected code execution (ASI05); improper output handling (LLM10) | C07, C08 |
| Misinformation (LLM07) | C01–C03 |
| Unbounded consumption (LLM06) | C09 |
| Human–agent trust exploitation (ASI09); cascading failures (ASI08) | §5, C03 |
| Audit tampering | C10 |

## 7. Draft one-page Responsible AI note

This draft is for `docs/rai-note.md`. Fill every [bracket] from measured evidence only.

**[Proofline]: Responsible AI note.** The factory drafts SS1/23 documentation, rebuilds a legacy SAS scorecard in Python with evidence of parity, and drafts validation reports. It supports developers, validators and approvers; it does not replace them. It makes no decisions about individuals.

**Data used**
- Public data only:
  - UCI Default of Credit Card Clients (Taiwan, 2005; CC BY 4.0)
  - UCI South German Credit (1973–75; CC BY 4.0)
  - [ULB fraud (DbCL) / PaySim (CC BY-SA 4.0)]
  - [freMTPL2 (OpenML, CC0)]
- No personal data was collected or created.
- The team wrote the "legacy" code.
- Data is downloaded by script and checked against SHA-256 hashes. Attribution is in the README.

**Privacy**
- LLMs receive code, metadata and aggregates (n ≥ 20 per cell), never data rows. A typed prompt builder enforces this.
- Every outbound prompt is scanned (Presidio, detect-secrets) and logged: [n] calls, 0 payloads containing rows, [n] redactions.
- Provider: [Azure OpenAI, EU deployment; prompts not used for training] / [Gemini paid tier].
- Protected attributes are used only in fairness tests, never as inputs to rebuilt or challenger models.

**Bias**
- Taiwan data: tested by sex, age band and marital status. German data: tested by age, the personal-status/sex code and foreign-worker status.
- Metrics: approval-rate ratio, equal-opportunity difference and within-group calibration, with bootstrap confidence intervals and minimum group sizes; plus a proxy analysis and sex × age slices. Results: [summary + evidence IDs].
- A flag is a screening signal; justifying a disparity is a human decision. The framing is the Equality Act 2010 (including the financial-services age exception), FCA Consumer Duty, UK GDPR Arts 22A–22D, and EU AI Act Annex III 5(b) from 2 Dec 2027. This is context, not legal advice.

**Limitations**
- The data is old and not from the UK. The German sample oversamples bad credits (30%, against about 5% in reality), and its sex coding is ambiguous. Results demonstrate the method, not the risk of any real portfolio.
- Self-written legacy code is tidier than a real model estate.
- The checks cover numbers, citations and code, not every expert judgement.
- Fairness of the fraud model cannot be tested, because the data has no protected attributes.
- This is a prototype: there is no real authentication, and the macOS Seatbelt sandbox is not production-grade isolation.

**Safeguards**
- Numbers come from code through evidence placeholders. Fact-checker: [0] unverified numbers in the final reports.
- Five human gates with separation of duties. The human validator chooses the opinion.
- The validator agent works behind an information barrier [and on a different provider]. Seeded-defect recall: [x/y].
- Generated code passes an import allow-list and Bandit/Semgrep, and runs in a sandbox without network access ([0] high-severity findings).
- Prompt-injection tests: [n] cases, 0 unauthorised state changes.
- A hash-chained audit log, and runs that can be replayed.
- Our own agents are inventoried and tiered with agent cards. AI tools are declared in the README.

## 8. AI-tools declaration plan

Keep `docs/AI_USAGE.md` (it already exists) up to date every day. Add the commit trailer `AI-Assisted: <tool>`, so that `git log --grep` can count AI-assisted commits.

| Item | What to declare |
|---|---|
| LLMs inside the product | For each agent: provider, model, pinned version, role and outputs (taken from the agent cards) |
| Libraries | pip-licenses output in THIRD_PARTY_NOTICES.md. ValidMind (AGPL) is not a runtime dependency |
| Adapted code | A header comment with the source URL, licence and the changes made |
| Pre-existing code | The files and their origin. Self-written legacy models are labelled as such |
| Datasets | Source, licence, attribution and SHA-256 hash |

## 9. Open questions and what the critics should check

**Coordinator decisions**
1. **D-012 providers.** The validator needs a different provider from the developer agents. If only one provider works, fall back to a different model family or local Ollama, and soften the "different AI model" lines in spec 04.
2. **Accept the amendments to 00?** Value placeholders (00 §6), a validator that proposes findings but no opinion (00 §8), and the tiers in §4 (00 §14).
3. **AGE as an input in M1 (spec 02).** It is realistic and demonstrates the para 20A logic. However, spec 04's Q&A #7 ("Protected attributes are not model inputs") would then need to read: "never sex or nationality; age only under the financial-services exception, with evidence". The alternative is to leave age out. I lean towards keeping age in.
4. **M2.** Use South German Credit (UCI 573). If the legacy scorecard uses `famges` or foreign_worker, as public tutorials often do, that becomes a realistic seeded fairness defect (a High finding).
5. **Remaining choices:** the fairness cut-off for each model; who holds the MD, IV and AP roles; whether to keep the canaries.

**What the critics should check**
- Whether placeholders work with our LLM (20 test drafts on 7 Nov).
- Our readings of s.28(1)(b) and para 20A.
- OWASP numbering: the 2026 list on GitHub (4 Aug 2026) differs from the 2025 list still shown on genai.owasp.org.
- Whether the ICO's guidance on automated decision-making is still in draft. We could not check: ico.org.uk returned a 403 error. Also, the research notes say an "ICO statutory code took effect 12 May 2026". Secondary sources instead say that SI 2026/425, which obliges the ICO to *prepare* such a code, came into force that day.
- Effort: the Must controls add about 4–5 person-days on top of the core pipeline (Assumption).
- Whether a Seatbelt sandbox is credible, and whether the thresholds read as screening heuristics rather than legal tests.
