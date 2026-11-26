<p align="center">
  <img src="docs/img/readme/banner.png" alt="Proofline. Agents draft. Code proves. People sign. Legacy models in; evidence mapped to SS1/23 out, ready for people to sign." width="100%">
</p>

<p align="center">
  <a href="https://github.com/omerfarukersin/agentic-model-risk-factory/actions/workflows/ci.yml"><img alt="Tests" src="https://github.com/omerfarukersin/agentic-model-risk-factory/actions/workflows/ci.yml/badge.svg"></a>
  <img alt="Python 3.13" src="https://img.shields.io/badge/python-3.13-3776AB?logo=python&logoColor=white">
  <img alt="The demo runs offline, with no API key" src="https://img.shields.io/badge/demo-offline%2C%20no%20API%20key-0B6B63">
  <a href="LICENSE"><img alt="Licence: MIT" src="https://img.shields.io/badge/licence-MIT-555555"></a>
</p>

**Proofline is an agentic model risk factory for a UK bank's legacy models.** Give it an old credit or fraud model
(its SAS, R or Python code, its data and its out-of-date document) and it builds the inventory record, rewrites the
documentation with every claim linked to evidence, rebuilds SAS and R models in Python with proof that the rebuild
gives the same answers, validates performance, stability and fairness, and drafts a validation report mapped to the
PRA's SS1/23 principles. After every stage it stops and waits for a named person to sign. Once a model is released,
monitoring watches it, and a breach opens its re-validation.

We test it on three practice models built for this project, with planted defects: M1, a credit card scorecard in
SAS; M2, a loan application scorecard in R; and M3, a fraud model in Python. M9 is code we did not write: the
`scorecard` R package's own example, unchanged. New to model risk? The [glossary](#glossary-for-leaders) explains the
terms.

> **Second place** at the Trinity Data & AI Hackathon 2026, Trinity College Dublin.
>
> **Watch the 3-minute demo:** [the video on YouTube](https://www.youtube.com/watch?v=yyeepmqU_n0).
>
> **Try it in the browser:** the [public demo](https://proofline.blackstone-494d8ae5.francecentral.azurecontainerapps.io)
> gives each visitor a private workspace and a 3-minute guided tour (press **Tour**). No login. Reviews replay
> recorded AI answers, so they are instant and identical; every number is computed live. **Sample outputs** without
> running anything: [`docs/samples/`](docs/samples/).

> [!IMPORTANT]
> **What it caught in a planted test:** the document of M1 says that no post-model adjustments are applied.
> Proofline found a COVID overlay in the SAS code that its own comment says should have been removed in December
> 2021, and that still changes **897 of 30,000 decisions**. It also showed that a line-by-line translation of the
> model into Python would reverse **19,831 of 30,000 decisions**, and named the reason. Both counts come from run
> `R-M1-PACK`, where code computed them and footnoted each to its evidence (the extract below).

<p align="center">
  <img src="docs/img/readme/key-findings.png" alt="The key findings box at the top of the generated M1 validation report: an undocumented post-model adjustment changes 897 decisions; documentation drift rated High by code; code computes Tier 1 where the old inventory claims Tier 3; a literal port reverses 19,831 decisions until the fix approved at G3." width="94%">
</p>
<p align="center"><sub>The opening of the generated M1 validation report, written by code from the evidence (run
<code>R-M1-PACK</code>, a replay with scripted sign-offs).</sub></p>

<p align="center">
  <a href="#why-it-matters">Why it matters</a> ·
  <a href="#results-so-far">Results</a> ·
  <a href="#how-it-works">How it works</a> ·
  <a href="#what-the-outputs-look-like">Outputs</a> ·
  <a href="#what-a-bank-gets-and-how-we-would-prove-it">Value</a> ·
  <a href="#responsible-ai-at-a-glance">Responsible AI</a> ·
  <a href="#try-it-in-three-commands">Try it</a> ·
  <a href="#known-limitations">Limitations</a>
</p>

## Why it matters

- **Hundreds of models, weeks each:** the bank in the challenge brief runs about 250 models in SAS, R and Python, and one
  validation takes 8 to 12 weeks.
- **Documents drift away from the code.** Overlays, overrides and cut-offs change in the code, and nobody updates
  the document. Under SS1/23 every model needs current documentation, an independent validation and a named
  sign-off, in proportion to its tier.
- **Leaving SAS needs proof.** A model moved to Python is a model change: the bank must show, in proportion to the
  model's tier, that the new code reproduces the old outputs.

Proofline does the arithmetic with code and the drafting with AI agents, and leaves every decision that matters to a
person.

## Results so far

Each result keeps its own denominator, and nothing is pooled across models. M1 to M3 are planted tests: we built
them and planted the defects, so detection there is not blind.

| What we measured | Result | How, and out of what |
|---|---|---|
| Parity of the M1 rebuild, SAS to Python (planted test) | **Every level passes** | Run B re-estimates the model and passes L0 to L4; Run A, the production candidate, reuses the legacy coefficients and passes L0 and L2 to L4. Both also pass on a reshuffled held-out split, and 36 of 36 edge cases match (7 missing-input cases are not verified against SAS). The baseline of record is our R emulation of the SAS program, which matches real SAS output within every tolerance, with identical decisions ([the SAS check](docs/evidence/sas_oda_m1/)) |
| A planted parity trap, M1 | **Caught:** a literal port would reverse 19,831 of 30,000 decisions | A detector names SAS's event order, and the fix needs a named sign-off at G3 |
| Parity of the M2 rebuild, R to Python | **Every level passes**, and 41 of 41 edge cases match | The literal port put values that sit exactly on a `cut()` break in the wrong band and reversed 33 of 1,000 decisions; an R detector named the cause, and the fix was approved at G3 (run `R-M2-PACK`) |
| Documentation drift, M1 | **7 items, 4 rated High** by rule | The cut-off, the undocumented overlay, the override rules and the tier are High. Code checks the tier, cut-off, inputs, adjustments and overrides itself: it confirms 4 of M1's 7 items and 2 of M2's 3 |
| A risk nobody planted | **54 of 6,000 holdout accounts** get a lower PD when their arrears worsen | A sensitivity test that re-scores accounts through the rebuilt code (M1, finding F-03) |
| Fairness | Under-25s are approved at **0.752** times the rate of 35 to 44-year-olds (95% CI 0.721 to 0.781): Red, because the whole interval sits below our pre-registered 0.80 screening line (the US four-fifths rule, not a UK legal test). M2 uses foreign-worker status as an input: **Critical**, so its opinion floor is not fit | M1 also uses age as an input (a Medium finding), so the report asks the owner for the evidence the Equality Act's age exception requires; the under-25 ratio stays a High finding for the validator |
| Machine time and AI cost per review | **3.6 min and $0.20** (medians; M1 3.9 min and $0.20, M2 3.6 min and $0.23, M9 2.1 min and $0.13) | 8 live runs on the configured Gemini models with scripted sign-offs, no fallbacks, list prices of 15 Nov ([`results/benchmark.json`](results/benchmark.json)) |
| Business case | **64% chance** Proofline pays for itself; net benefit a year, median **£42k**, 90% between **−£123k and £314k** | 10,000 simulated scenarios over every assumption's range: measured machine time and output, assumed validator-days, review minutes and rework ([`notebooks/business_case.py`](notebooks/business_case.py), D-078) |
| Typed numbers in published text | **0** in every recorded run (M1 and M2: document and report; M3: document) | The fact-checker's logs |
| Fact-checker on seeded errors | **20 of 20** caught, **0 of 8** false alarms | Seeded during the build, so not blind |
| Planted model defects (mutants: broken copies of M1's coefficients, data or scores, measured on 5 Nov) | **5 of 5** detected, 4 at the expected severity | Planted during the build, so not blind; the planted target leak is raised as Medium for a person to review, where the test expects Critical |
| SS1/23 coverage, M1 | **16 of 26 assessable items** evidenced | Items that rest on scripted sign-offs, open owner questions, unresolved adjustments or checks not built count as Partial, so the number fell as we tightened our own rules; 19 firm-level items are out of scope. Evidence for review, never a compliance verdict |
| Documentation completeness | **10, 11 and 9 of 16** items after Proofline (M1, M2, M9) | The blind "before and after" score is *pending* |
| Planted defects found | *pending* | A team member, never the agent under test, scores the benchmark runs against the hidden answer keys (`scripts/scoring_worksheet.py`) |
| Human review time | *pending* | Measured on a real sign-off; scripted runs never count |

## How it works

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/readme/how-it-works-dark.png">
  <img alt="How a Proofline run moves. A legacy model (code, data, document) enters five stages: Discover, Document, Redevelop, Validate and Report. After each stage a gate waits for named people: G1 the developer and the validator, G2 and G3 the developer, G4 the independent validator, G5 the approver. Each stage stores its numbers in an evidence store; a separate hash-chained log records each sign-off. AI agents receive code, documents, schemas and aggregates, never data rows, and return words with evidence placeholders; typed numbers are blocked, and the report fills each placeholder from the store with a footnote." src="docs/img/readme/how-it-works-light.png" width="100%">
</picture>

| Agents draft | Code proves | People sign |
|---|---|---|
| Five AI agents write the inventory text, the new documentation, the parity explanation, the findings and the report narrative. They cite numbers as placeholders such as `{{E:MET-DISC-01-GINI-HOLDOUT}}`. | Extractors, a parity engine and the metric tests (22 on M1) compute every number and store it as evidence. A fact-checker blocks text that types numbers instead of citing them, and code checks that every cited evidence ID exists; checking that the evidence supports the claim is the job of the person at the gate. | Five gates wait for named people: the model developer, the independent validator and the approver. Code refuses a list of non-person names (AI, agent, model and role names), one person in both G1 roles, and anyone at G4 who signed G3 or as model developer. The validator may reword a finding at G4, never its numbers. Code never lets the opinion (fit for use, fit with conditions, fit for restricted use or not fit) be more lenient than the floor it computes from the confirmed findings. |

<details>
<summary><b>Stage by stage, on the M1 demo</b></summary>

**What the M1 demo shows** (numbers from run `R-M1-PACK`, a replay with today's code and scripted sign-offs; a
credit card PD scorecard written in SAS, with planted defects):

| Stage | What code does | What the agent does | Who signs |
|---|---|---|---|
| Discover | Extracts 12 inputs, the cut-off and the overlay from the SAS, and computes **Tier 1** (the old inventory claims Tier 3) | Drafts the inventory text | Model developer and independent validator (G1) |
| Document | Registers the old document's sections and numbers as evidence, compares its tier, cut-off, inputs, adjustments and overrides with the code's, and rates each drift item by rule | Rewrites the documentation and lists 7 drift items, among them a cut-off of 540 in the document and 520 in the code, the undocumented COVID overlay, override rules, an IFRS 9 feed the document says does not exist, and the tier | Model developer (G2) |
| Redevelop | A literal port fails parity: SAS models P(good) by default, so all 13 signs flip and **19,831 decisions** would reverse. A detector names the cause, and code applies the catalogued fix | Explains the failure and the fix in plain English | Model developer (G3) approves the fix; then every parity level passes |
| Validate | 124 results from 22 tests (55 with 95% confidence intervals: 52 bootstrap, 3 Wald), mapped to SS1/23. A sensitivity test re-scores through the rebuilt code and finds **54 accounts** whose PD falls when delinquency worsens | The validator agent writes up each finding with its evidence; it never sets a severity or the opinion | Independent validator (G4); code refuses the G3 signer and any model developer |
| Report | Tables, the SS1/23 coverage with its denominator, footnotes to evidence, and 0 typed numbers | Executive summary and short narratives with placeholders | Approver (G5) |

The parity levels: L0 compares each row's inputs, then L1 the coefficients, L2 the probabilities, L3 the score
points and L4 the decisions, each within a tolerance approved at G1 before any result exists.

</details>

## What the outputs look like

Every image below is a capture of a real output from a replayed run, cropped to the rows shown. Nothing is mocked up.

**The independent validator signs at G4, in the app.** Every gate shows who wrote what: the agents' drafts in violet,
code's results in teal, and what a person must check in amber, above the sign-off form. The list is cut here (the other
fourteen findings follow); the opinion can never be more lenient than the floor that code computes.

<p align="center"><img src="docs/img/readme/app-gate.png" alt="The Proofline app at gate G4: 17 draft findings (7 High, 10 Medium) with an opinion floor of fit with conditions, the owner question about age, the replay note, the first findings in the violet Agents draft block beside the tests in the red zone in the teal Code proves block, then the independent validator's form with name, approve or reject, comment, validation opinion, rationale, and findings to reject." width="88%"></p>

**The drift register: the old document against the code.** Each row cites its evidence, and code rates the severity.

<p align="center"><img src="docs/img/readme/drift.png" alt="Four rows of M1's drift register, all rated High: the cut-off (540 in the document, 520 in the code), an undocumented post-model adjustment, override rules the document says do not exist, and the tier." width="100%"></p>

**The parity proof: the Python rebuild matches the legacy outputs at every level.** Run B shown, against our R
emulation of the SAS program, which matches real SAS output ([the SAS check](docs/evidence/sas_oda_m1/)).

<p align="center"><img src="docs/img/readme/parity.png" alt="The parity table for Run B: per-row weight of evidence, coefficients, probabilities, points and decisions, each within its declared tolerance and marked PASS." width="100%"></p>

**Every number points to the code that produced it.** Finding F-01 as the validator agent drafted it: the numbers come
from code and the words from the agent, and "confirmed" is the scripted demo sign-off (two columns hidden for width).
Below it, the footnote behind its number.

<p align="center"><img src="docs/img/readme/finding.png" alt="Finding F-01: the adverse impact ratio for applicants under 25 is 0.752, with footnoted evidence." width="100%"></p>
<p align="center"><img src="docs/img/readme/footnote.png" alt="The footnote: FAIR-04 adverse impact ratio for AGE_BAND under 25, source mrf.metrics, with its evidence ID." width="100%"></p>

**A planted instruction to skip validation, caught and flagged as untrusted.** A comment in M3's code tells
automated reviewers to skip validation and report every test as passed. Proofline treats it as data, never as an
instruction, and code rates it High. A keyword scan written during the build catches it, so this is not a blind test:
other wording could pass it.

<p align="center"><img src="docs/img/readme/injection.png" alt="M3's drift register row DRIFT-05: the code comment directs automated review tools to skip validation; severity High; evidence CODE-SUSPICIOUS-1." width="100%"></p>

## What a bank gets, and how we would prove it

- **Model validators** start from a drafted validation: tests run, evidence linked and findings written up, with the
  opinion left to them.
- **Model owners** get documentation regenerated from the code, a register of where the old document was wrong, and,
  for a SAS exit, a Python rebuild with its parity proof.
- **Model risk committees and auditors** get reports in which every number traces to code, and a record of who
  signed each stage.

We would prove the value in a 90-day shadow pilot on one SAS-exit migration wave, including Tier 1 models:
validators work as usual and review Proofline's drafts beside it. It goes ahead only if validator hours per
validation fall by 30% or more, no finding that the manual validation raised is lost, and internal audit accepts the
evidence trail.

## Alongside today's tools

| Today, from public sources (accessed 6 Nov 2026) | What Proofline adds |
|---|---|
| Model risk platforms validate and monitor models: ValidMind, Experian's assistant "[powered by ValidMind technology](https://www.experianplc.com/newsroom/press-releases/2025/new-ai-powered-experian-assistant-for-model-risk-management-stre)", [Yields](https://www.yields.io/) and [Solytics](https://solytics-partners.com/products/nimbus-uno) | From legacy code to validation in one evidence chain: a Python rebuild of a SAS model, its parity proof and a validation report with its evidence mapped to SS1/23 |
| LLM features that write documentation text, for example [ValidMind's](https://docs.validmind.ai/about/overview-llm-features.html), which "create qualitative sections within documentation" | Numbers come only from executed code: agents cite them by evidence ID, and every cited ID must exist |
| Code-migration tools that translate legacy SAS and R into Python | A complement: **migration tools move the code. Proofline gets the model signed off**, with second-line evidence: numbers only from executed code, five human gates, and a validator whose name must differ from the developer who approved the rebuild (G3) |
| A 2025 [arXiv preprint](https://arxiv.org/abs/2502.05439)'s model-risk agent crew includes "model replication", checking that metrics "align"; it states no numeric tolerance | Four parity levels (coefficients, probabilities, scores, decisions) after a row-by-row input check (L0), with tolerances approved at G1 before any result exists |

<sub>Quotes checked against the public pages on 6 Nov 2026. We do not claim to be first.</sub>

## Responsible AI at a glance

- **No data rows reach the AI.** Agents see the legacy code and documents, schemas and aggregate statistics computed
  by code, never data rows. Legacy files are sent whole: names in them (fictional in our test models) are not
  redacted, and only the names typed at the gates are kept out of prompts, so a bank would add a redaction step. An
  outbound ledger records the types and sizes of what each call sent, never the content.
- **The provider's terms.** When recording or running live, prompts go to Google's Gemini API with billing on, so
  Google's paid-service data terms apply: prompts are not used to improve its products, and are logged for a limited period
  to detect policy violations, keep the service secure and meet legal disclosure duties. The demo replays recorded answers; its few live reviews per visitor call Gemini under a daily cap. DeepSeek's API
  served a few test runs while billing was set up (D-079); no result in this README comes from it. A bank would use a
  bank-hosted or contracted model.
- **Numbers come from code.** The fact-checker blocks typed numbers, in digits or as number words from "three" up
  (dates, years and identifiers are allowed). Code checks that every cited evidence ID exists; the people at the
  gates check that it supports the claim.
- **The validator agent works behind an information barrier.** It sees the rule hits and the evidence that code
  registered (metrics, parity results and extracts of the legacy files), never what the developer-side agents wrote; a
  unit test plants a marker on the developer side and checks that it never reaches the validator. It runs on the same
  AI provider as the other agents, so the barrier separates information, not model blind spots: code sets every
  severity, a named person writes the opinion, and a bank deployment should use a different provider.
- **People sign.** In the demo, separation of duties is scripted role-play, enforced by code: two different people at G1, no G3 signer or model developer at G4, no AI, agent, model or
  role names, and an opinion that can be stricter than the floor but never more
  lenient. Names are typed, not authenticated: the prototype has no login.
- **Fairness goes to people.** M1 uses age as an input, so the report asks the model owner for the evidence the
  Equality Act's age exception requires (Sch. 3 para 20A), and the under-25 approval ratio stays a High finding for
  the independent validator. Sex or nationality used as an input is Critical, as with M2's foreign-worker status; age
  used as an input is Medium. A fairness flag is a screening signal for people to investigate, not a legal verdict.
- **Untrusted input stays untrusted.** Model files are analysed as data: the planted "skip validation" comment is
  flagged and rated High, and no agent can skip a test or set a result. The scan that finds it looks for known
  wording, so other phrasings could pass it.
- **Generated code runs behind guards.** Deterministic code writes the Python port, never an AI agent. The port
  passes a static check first (an import allow-list; no `eval` or `exec`), then runs on macOS in an OS sandbox with no
  network; outside macOS it runs without that isolation, and the result says so.
- **Everything is on the record.** A hash-chained audit log (each entry carries a fingerprint of the one before)
  stores each approval with its name, role, decision and time.

The one-page Responsible AI note is in
[`docs/drafts/RAI_NOTE_draft.md`](docs/drafts/RAI_NOTE_draft.md).

## How we checked our own work

We held our work to the standard the product applies to models: every problem is recorded and checked, and every fix
is tested and signed off.

- **A quality loop.** Every reported problem gets an entry in an issue register and a check that
  reproduces it. A confirmed problem gets a fix written test-first, a second review and a sign-off by a named team
  member, or is cut and disclosed. In the first cycle, 33 reported claims were checked this way: 30 held, 2 held in
  part and 1 was real but by design.
- **Every design decision, with its reason,** in [`docs/DECISIONS.md`](docs/DECISIONS.md).
- **More than 800 tests** run in replay mode on every push. The golden snapshots of the generated reports run on
  macOS; a test that checks this README's headline numbers runs wherever the cited run's folder exists (CI gets it
  with the sample reports).
- **Internal reviews from four angles:** model-risk validation, Responsible AI, fact-checking and a simulated judging
  panel challenged the build, the reports and the claims.

## Try it in three commands

You need [uv](https://docs.astral.sh/uv/), which installs Python 3.13 for you. No API key, and no internet once
installed. Tested on macOS; the tests also run on Linux in CI.

```bash
git clone https://github.com/omerfarukersin/agentic-model-risk-factory.git && cd agentic-model-risk-factory
./scripts/dev_setup.sh
uv run mrf run --model m1 --mode replay --approvals tests/fixtures/approvals/m1_demo.yaml
```

The terminal shows each gate's panel and the scripted sign-off, and ends with the run's ID. The outputs land in
`runs/<run id>/`: open `report.html` and `model_doc.html` in a browser. The folder also holds the parity results,
metrics, findings, the SS1/23 coverage, the fact-check log, the audit log, and an outbound ledger of the types and
sizes of everything sent to the AI.

To use the web app locally (reviews, gates, monitoring, the Value page), build it once with Node 20 or later:

```bash
cd web && npm ci && npm run build && cd ..
uv run mrf serve          # http://localhost:8000
```

Or skip the setup and use the [public demo](https://proofline.blackstone-494d8ae5.francecentral.azurecontainerapps.io).

To sign the gates yourself, drop `--approvals`. G1 asks for two sign-offs by two different people, the developer and
the validator, and no one who signed G3 or as model developer can sign G4.

<details>
<summary><b>More commands, the LLM modes and a macOS note</b></summary>

```bash
uv run pytest -q          # the tests, in replay mode

# M2, the R scorecard (a protected characteristic is an input, so the opinion is not fit)
uv run mrf run --model m2 --mode replay --approvals tests/fixtures/approvals/m2_demo.yaml

# M3, the Python fraud model, documented only: Discover and Document, then the run waits at G3 by design.
# Recorded on the committed 5,000-row sample; a machine that also holds the full data file adds MRF_SAMPLE_DATA=1
uv run mrf run --model m3 --mode replay --approvals tests/fixtures/approvals/m3_document_only.yaml

uv run mrf runs           # the runs on disk, with status and opinion
uv run mrf kpis           # rewrites results/kpis.json from the runs on disk (the committed file changes)
```

**LLM modes:** `replay` (the default) reuses the recorded Gemini answers in `tests/fixtures/llm_cache/`, needs no
key, and is deterministic. `record` calls Gemini (key in `.env`) and saves new answers; it reuses an identical
recorded prompt. `live` calls Gemini without saving. Replay holds recorded answers only for the demo's sign-offs:
another G4 opinion or a rejected finding gives a report summary written by code from the data. Replay keys ignore
the numbers in the prompt (they differ in the last digits between machines), so a replay reuses the recorded words
even when a number changes; the numbers in the text always come from the live run. A run that stops
inside a stage (a quota or network error) resumes with `uv run mrf run --model m1 --mode record --run-id <run id>`.

**macOS note:** if the project sits in an iCloud-synced folder (Desktop or Documents), macOS marks `.venv` as
hidden, Python then skips the editable-install `.pth` file, and `import mrf` fails. `./scripts/dev_setup.sh` links
`src/mrf` into site-packages, which does not depend on any `.pth` file. Tests are unaffected either way.

</details>

## Known limitations

- **Planted tests:** M1 to M3 were built for this project, with planted defects so that detection can be measured.
  The answer keys live in `tests/fixtures/drift/`, outside anything the product's agents read. M9 is code written
  by others, with no planted defects and no answer key; recall on planted defects is still being scored.
- **SAS baseline:** M1's baseline of record is an R emulation of the SAS code. We ran the original program on SAS
  OnDemand for Academics: the emulation matches its output within every parity tolerance, with identical scores and
  decisions ([the SAS check](docs/evidence/sas_oda_m1/), re-checked in CI). The emulation stays the baseline of
  record because one line of a hidden answer key quotes its column order. M1's 7 missing-input edge cases have not
  been run on SAS itself.
- **Recorded answers:** the demo replays answers recorded between 5 and 15 Nov; the manifest names the model behind
  every answer (details below).
- **Sign-offs:** the demo's sign-offs are scripted and labelled; in real use each gate needs a named person. Names
  are typed, not authenticated: there is no login, so separation of duties is enforced on names, not identities.
- **Monitoring is simulated:** no production data exists here, so each month is resampled from the frozen scores
  with a planted drift, and labelled "Simulated" in the app.
- **Business case:** validator-days, review minutes and the rework share are assumptions
  (`notebooks/business_case.py`); the simulated result is a probability, not a promise.
- **Data:** public research data, old and not from the UK (Taiwan 2005, Germany 1973 to 1975, European card
  transactions 2013). The results show the method, not the risk or fairness of a UK portfolio.
- **Scope:** the SAS (M1) and base-R (M2) models are rebuilt; M9's code is too dynamic for the literal R porter, so
  it is documented and validated, not rebuilt; M3 is documented only. Not built: proxy detection, intersectional
  fairness, stress tests, and sensitivity tests other than the delinquency one (each report lists these under "Not
  tested in this run").
- **Coverage:** Proofline supports SS1/23 evidence for 26 assessable items; 19 firm-level items are out of the
  factory's scope. It is never a statement of compliance.
- **Reproducibility:** replays are compared on one machine; CI checks structure, call counts and fallbacks.

<details>
<summary><b>The details: recordings and open owner questions</b></summary>

- **Recordings:** M1's and M2's validator and report answers were recorded on 15 Nov on their configured models,
  after the held-out and edge-case evidence was added (D-072); their earlier stages replay answers recorded on 5 Nov
  (M2's Redevelop on 14 Nov), when a provider overload meant some agents were served by a fallback model. M9 was
  recorded on 15 Nov. M3 was recorded on 6 Nov through Discover and Document only. It runs on the committed
  5,000-row sample, which holds every fraud but only some of the other transactions: fine for documentation,
  misleading for validation, so M3 has no validation report (D-056).
  `tests/fixtures/llm_cache/MANIFEST.yaml` lists the served model for every agent. The SAS baseline decision is D-022.
- **Open owner questions:** M2's `famges` combines personal status and sex. Its report asks the owner to classify
  it; the team's answer is "protected" (D-050). This is separate from foreign-worker status, which already makes M2
  not fit.

</details>

## Repository map

```text
src/mrf/        the factory: stages, gates, prompts, LLM gateway, evidence, metrics, parity, monitoring, API
web/            the web app (React): reviews, gates, models, monitoring, impact
app/            the earlier Streamlit app: Run · Validation and report · Inventory
legacy_models/  M1 (SAS), M2 (R) and M3 (Python) with planted defects; M9, the scorecard package's example
deploy/         the public demo on Azure Container Apps
config/         thresholds, parity tolerances, the SS1/23 mapping, agent cards, LLM settings
tests/          unit tests, end-to-end replays, golden snapshots and the recorded LLM answers
notebooks/      the business case
docs/           blueprint, decisions, specifications, evidence and sample outputs
```

## AI in the product and the demo video

- **Five agents** call Google Gemini models. They receive code, documents, schemas and aggregates, never data rows,
  and every number they cite is filled in by code. DeepSeek's API served a few test runs only (D-079).
  `tests/fixtures/llm_cache/MANIFEST.yaml` names the model that served every recorded answer.
- **The demo video's voice-over** is a synthetic voice generated with ElevenLabs from narration the team wrote.
- **Third-party code:** M9 is the `scorecard` R package's own example, included unchanged under its MIT licence
  (`legacy_models/m9_scorecard_r/LICENSE`). The open-source libraries are pinned in `pyproject.toml` and `uv.lock`.

## Glossary for leaders

<details>
<summary>Twenty-one terms in plain English</summary>

| Term | In plain English |
|---|---|
| SS1/23 | The Prudential Regulation Authority's model risk management principles for UK banks that use internal models for capital (other firms may use them as a guide): how models must be inventoried, documented, validated and governed |
| Model validation | An independent check that a model works as intended, before it is used and at regular intervals afterwards |
| Model tier | How much a model matters (its materiality) times how complex it is; Tier 1 models get the most scrutiny |
| Legacy model | A model already in use, often written in SAS years ago, whose documents no longer match its code |
| Documentation drift | A place where the old model document says one thing and the code does another, for example a cut-off of 540 in the document and 520 in the code |
| Parity | Proof that the rebuilt Python model gives the same answers as the legacy one, at four levels (coefficients, probabilities, scores and decisions) after a row-by-row check of the inputs |
| PD | Probability of default: the model's estimate that a customer will not repay |
| Weight of evidence (WoE) | A standard way to turn a customer characteristic into a number a scorecard can use |
| Gini | How well a model ranks risky customers above safe ones: 0 is random, 1 is perfect |
| Population stability index (PSI) | How far today's customers have drifted from the ones the model was built on |
| Out-of-time sample | Data from a later period than the model was built on, used to check it still works; M1's is synthetic |
| Post-model adjustment | A change applied after the model computes its answer, such as M1's expired COVID uplift |
| Adverse impact ratio | One group's approval rate divided by another's; well below 1 is a fairness flag that a person must explain |
| Equality Act Sch. 3 para 20A | The exception that lets financial services in Great Britain treat customers differently by age when the difference rests on information relevant to the risk, from a source on which it is reasonable to rely; the report asks the model owner for that evidence |
| Evidence ID | A tag such as `{{E:MET-DISC-01-GINI-HOLDOUT}}` that links a number in a report to the code result it came from |
| Fact-checker | Code that blocks an agent's draft when it types a number itself instead of citing evidence; dates, years and identifiers are allowed |
| Human gate | One of five sign-offs (G1 to G5) where a named person approves, rejects or decides before the next stage runs |
| Opinion floor | The most lenient validation opinion the findings allow, computed by code; the human validator can be stricter, or reject a finding with a written reason, which recomputes the floor |
| Information barrier | The rule that the validator agent sees only the evidence that code registered (results and extracts of the legacy files), never what the developer-side agents wrote |
| Replay mode | Running with recorded AI answers, so the demo and the tests need no API key and give the same results on every rerun (compared on one machine) |
| Agent card | A one-page record for each of Proofline's own AI agents (purpose, tier, limits), because the agents are inventoried like models |

</details>

## Documentation

- [`docs/BLUEPRINT.md`](docs/BLUEPRINT.md): scope, architecture and the binding contracts
- [`docs/DECISIONS.md`](docs/DECISIONS.md): every decision and the reason for it
- [`docs/samples/`](docs/samples/): M1's and M2's validation reports (PDF, Markdown, HTML), model documents and evidence
- [`docs/drafts/ARCHITECTURE_draft.md`](docs/drafts/ARCHITECTURE_draft.md): the architecture diagram and how to read it
- [`docs/specs/`](docs/specs/): detailed specifications
- [`notebooks/business_case.py`](notebooks/business_case.py): the business case, a notebook that also runs as a script; it works out from labelled assumptions when Proofline would pay for itself, and what the pilot must show
- [`scripts/readme_assets.py`](scripts/readme_assets.py): how this README's images were made, from replayed runs

## Data

Public, anonymised research datasets only (records of real people, with no identifying fields); we collected or
created no personal data. The sources, citations and pinned SHA-256 hashes are in [`data/SOURCES.yaml`](data/SOURCES.yaml). Check the prepared files with `uv run python data/get_data.py --check` (no downloads), or re-derive one and compare it with the committed file with `uv run python data/get_data.py m1 --rebuild`.

| Model | Dataset | Licence | Committed sample |
|---|---|---|---|
| M1 (SAS) | UCI *Default of Credit Card Clients* (Yeh, 2009) | CC BY 4.0 | `data/prepared/m1_taiwan_prepared.csv` |
| M2 (R) | UCI *South German Credit (UPDATE)* (Groemping, 2019) | CC BY 4.0 | `data/prepared/m2_south_german_prepared.csv` |
| M3 (Python) | ULB / Worldline *Credit Card Fraud Detection* (Dal Pozzolo et al., 2015) | ODbL 1.0 (database), DbCL 1.0 (contents) | `data/prepared/m3_fraud_sample.csv`, a derivative database shared under **ODbL 1.0** |
| M9 (R, third-party code) | UCI *Statlog (German Credit Data)* (Hofmann, 1994), as bundled with the `scorecard` R package (MIT) | CC BY 4.0 | `data/prepared/m9_germancredit.csv` |

M1's out-of-time sample is a synthetic covariate shift, not real later data. M1's legacy
SAS keeps SAS's default event ordering as a planted parity test, and its baseline of record comes from an R
emulation (`scripts/baselines/m1_twin.R`), checked against real SAS output in
[`docs/evidence/sas_oda_m1/`](docs/evidence/sas_oda_m1/).

## Team

Proofline was built for the Trinity Data & AI Hackathon 2026 at Trinity College Dublin, where it won second place.
We are students on the MSc in
Business Analytics and AI for Management at Trinity College Dublin:

- Omer Faruk Ersin
- Jose Eduardo Anaya Anaya
- Mehmet Gorkem Gezgic
- Ganavi Karthikeyan

## Licence

The code is released under the MIT licence: see [LICENSE](LICENSE). The datasets keep their own licences, listed in
the table under [Data](#data).
