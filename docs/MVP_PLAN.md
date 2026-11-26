# Proofline MVP plan (Sun 15 – Mon 16 Nov 2026)

**Deadline: Mon 16 Nov 2026, 23:59 Irish time.** Goal: a deployed MVP demo that shows the product in 3 minutes,
plus the submission pack (video, README). The 10-slide deck is built by the team, not in these sessions; S9 hands
them its inputs.

## How each session works
1. Read `docs/RULES.md`, this file, and the **Handoff log** at the bottom (newest first).
2. Do **one** task below. Stay inside its scope; anything else goes to `docs/ROADMAP.md`.
3. Done means: tests pass (`uv run pytest -q`), the web app builds (`cd web && npx tsc -b --noEmit && npm run build`),
   `docs/DECISIONS.md` and `docs/AI_USAGE.md` are updated where the rules ask, and the change is seen working
   (a screenshot for UI work, see *Tools*). **A task is not done until its feature is in the UI** as listed in
   *UI by task*; the API alone does not count.
4. **Before ending, append a Handoff entry** at the top of the log: what changed (files), how to see it, what is
   left or broken, and what the next task needs to know. Tick the task's box.
5. Do not commit or push unless a teammate asks (docs/RULES.md rule 8).

## Tools and environment
- Server: `MRF_MODEL_REPO=../proofline-demo-bank uv run mrf serve` (port 8000, serves `web/dist`; it does not
  reload, so restart after backend changes and rebuild the web app after frontend changes).
- Screenshots without a browser: `uv run --with playwright==1.52.0 python -I <script>` (Chromium 1169 is installed);
  the proof-view script from S0 is a template.
- A stray `VIRTUAL_ENV` warning from another project is harmless.
- LLM: replay needs no key. Recording needs `GEMINI_API_KEY` in `.env`. **Billing is on** (lead, 14 Nov), so the
  free tier's 20-calls-a-day limit (D-047) no longer applies and the pinned models are usable (D-027). Still
  batch re-recordings: every one changes the committed cache.
- Demo bank: `../proofline-demo-bank` (Git; M1–M3 with code, M4–M8 manifest only).

## Decisions taken (lead, 14 Nov)
- Separate workspace per visitor; a "demo user" with no login; the team's API key (billing on) with **3 live
  reviews per visitor** and a daily cap; replay otherwise.
- GitHub in the public demo goes to a **sandbox repo** with its own token, never the team's repo.
- Host: **Azure Container Apps** on Azure for Students credit, with Azure Files for workspaces.
- Must-do now includes the **R rebuild** and **performance monitoring**.
- Models written by others: sklearn's Poisson/Tweedie insurance examples (BSD-3) and the R `scorecard` demo (MIT),
  confirmed by the lead.

## Tasks
Order matters where noted. Cut from the bottom of the stretch list first.

### Must do
- [x] **S0 · Proof view and issue popup** (done 14 Nov, see the log).
- [x] **S1 · R rebuild of M2.** (done 14 Nov, see the log) `stages/redevelop.py:28` only accepts SAS and `parity/porter.py` only reads SAS.
  Add an R path for the base-R constructs M2 uses, with the legacy R code run by `Rscript` as the real baseline,
  feeding the same parity engine (L1–L4) and the same G3 approval. Add named detectors for R's silent defaults:
  `cut()` right-closed intervals, `glm` factor reference level (alphabetical), `quantile()` type 7, NA
  propagation. Plant one R trap in M2 the way SAS's event order is planted in M1, disclosed. Re-record M2's
  Redevelop answers once. Skill: `parity-check`.
- [x] **S2 · Parity: held-out split and edge-case tests** (done 15 Nov, see the log) (after S1). Re-run parity on a reshuffled split (seed 7)
  that the port never saw; run synthetic boundary cases (values on bin edges, unseen categories, missing values)
  through the legacy code and the port, per transformation. For SAS, run them through the R emulation (D-022).
  Both appear as parity evidence and in the report.
- [x] **S2b · Parity panel** (done 15 Nov, see the log) (after S2, so it shows everything at once). Today G3 shows parity as text lines.
  Build one panel, used at the G3 gate and in the Model page's Tests tab, from the run's `parity.json`, the
  detector matches and the approved fix. Same panel for SAS (M1) and R (M2). This is the tour's central moment.
- [x] **S3 · Performance monitoring.** (done 15 Nov, see the log) Score simulated monthly batches with the existing
  `metrics/stability.py`, `calibration.py` and `discrimination.py`; rate breaches with `rag.py`; a breach writes
  an audit event and opens a re-validation run; draw the trends on Monitoring; label the drift "simulated".
  New DECISIONS entry reversing D-014's cut. Ask the `mrm-validator` agent which SS1/23 items this lifts before
  claiming any.
- [x] **S4 · Models written by others.** (done 15 Nov, scorecard only; see the log) Add the picked models with the `add-legacy-model` skill: licence and
  attribution files, no planted defects and no answer key (say so: "code Proofline has never seen"). Record
  Discover, Document and Validate once and commit the cache. Show them on Models.
- [x] **S5 · Demo workspaces, locally.** (done 15 Nov, see the log) One workspace per visitor (cookie → its own runs, `team.db`, `factory.db`,
  `checkpoints.db`, `mlflow.db`), seeded from a clean template; "Start over"; the demo user; an LLM budget of 3
  live reviews per workspace and a daily cap across all; replay when over budget. Fix I-73 (wrap and scan
  reviewer comments before they reach a prompt) since strangers will type them.
- [x] **S6 · Deploy to Azure** (after S5; done 15 Nov, see the log). Dockerfile (Python, R, built web app), Azure Container Apps with Azure
  Files, secrets (Gemini key, sandbox GitHub token), the sandbox repo, a teardown script. Check the code
  sandbox inside the container (D-044: no isolation on Linux). Smoke-test the public URL.
- [x] **S7 · The 3-minute tour.** (done 15 Nov, see the log) Make the path work end to end on the deployed app: Monitoring → start M1 → G1 →
  parity moment → findings with the proof view (also on the G4 form and the Document drift tab) → G4/G5 →
  report → remediation. Seed what the tour needs; fix what breaks.
- [x] **S8 · Business case, measured first.** (done 15 Nov, see the log; recall waits for a human scorer) It must stand without the crossover test; that test only upgrades
  one input if it happens. Each number carries a label: *measured*, *brief*, or *assumption*.
  1. **Benchmark runs (measured, no people):** with billing on, run every model with code (M1–M3 and S4's models)
     in live mode, at least twice each, scripted sign-offs. From `results/kpis.json`: machine time per stage, LLM
     cost per review (add the Gemini prices so `llm_cost` stops reporting calls without a price), retries.
  2. **Output quality (measured):** recall and precision against the answer keys (M1–M3), fact-check, parity
     levels, documentation completeness, SS1/23 items with evidence. A saving only counts with its quality.
  3. **Manual baseline (brief + assumption):** the brief's 8–12 weeks per validation, as elapsed time, and the
     notebook's validator-days by tier (50/25/10), split by task (spec 04 §2.3: gathering, re-testing and
     drafting are about 70%).
  4. **Share absorbed (derived, not assumed):** for each baseline task, what Proofline produced in the benchmark
     runs (inventory, document sections, tests, findings, report), replacing the flat 30/40/45% guess.
  5. **Human review left (assumption, replaced by the crossover test if run):** the items a reviewer checks at
     each gate (counted by code from the runs) times a stated minutes-per-item range.
  6. **Simulation:** Monte Carlo over every assumption's range, so the notebook reports the probability that
     Proofline breaks even and the net benefit's spread, instead of three hand-picked scenarios. The break-even
     rule stays the headline.
  7. **Elapsed time:** the brief's 8–12 weeks against measured machine hours plus the gate review scenario.
  The crossover test (two teammates, Mon 16 morning, both builders, disclosed: A does M1 by hand and M2 with
  Proofline, B the reverse; time and defects found against the answer keys) replaces input 5 when it happens.
  Monitoring's review-time chart must say its seeded history is illustrative (D-067), never a baseline.
- [x] **S9 · Submission pack, without the deck.** (done 15 Nov except the video, which the team records; see the log) The deck is built by the team outside these sessions. This task
  hands them the material: a `docs/pack/deck_inputs.md` with the final numbers (each with its source), current
  screenshots of the tour steps, and the architecture summary. Also: the video (≤ 3 min) re-cut on the tour,
  README and limitations refreshed, I-57 (a generated report in the repo). Skill: `submission-pack`. Start no
  later than Mon 16:00, earlier if the deck builders need the material sooner.

### UI by task
Rules: reuse the existing components and colours (violet agents draft, teal code proves, amber people sign;
red/orange severity); as little on-screen text as possible; every number shown carries its source on hover;
screenshot each changed screen before ending the session.

| Task | Where it shows | What the user sees |
|---|---|---|
| S1 R rebuild | Review → G3 gate; Model → Tests | M2 reaches G3 with its R port and the R detectors' diagnosis in the existing gate view; its parity tests appear in the Tests tab. The panel itself is S2b. |
| S2 Held-out and edge cases | The report; Model → Tests | The two new checks as parity tests in the Tests tab and in the report. Their panel rows are S2b. |
| S2b Parity panel | Review → G3 gate; Model → Tests | **A new panel**: L0–L4 as a row of pass/fail cells for the first port and the approved fix; rows for the held-out split and the edge cases (a small table: case, legacy, port, match); the detector's diagnosis (e.g. "`cut()` puts the boundary in the lower bin"); the fix as a diff; the G3 sign-off. Labelled "SAS → Python" or "R → Python". |
| S3 Performance monitoring | Monitoring; Model page; Reviews | Monitoring: a "Performance breach" signal tile and per-model trend charts (PSI, Gini, calibration by month) with threshold bands and a "Simulated" tag; a breach row in the action queue opens the re-validation. Model page: the model's trends. The re-validation review says what opened it ("PSI breach, Mar"). |
| S4 New models | Models; Model page | The models in the list with their language and source; the header names the origin and licence (e.g. "scikit-learn example · BSD-3", linked). No answer key, so no recall shown for them. |
| S5 Workspaces | App shell; Start review; Settings | First visit: a short welcome that creates the workspace and lands on Overview. Top bar: a "Demo" tag, the person picker (exists), **live reviews left: 3**. Start review: choose replay or live (live spends one). "Start over" in Settings, with a confirm. A refused or wrapped comment says so at the gate. |
| S6 Azure | — | Nothing new; the public URL. |
| S7 Tour | App shell; G4 form; Document drift tab | A "Tour" button opening a five-step guide (Monitoring → start M1 → parity → findings → sign and report → issue) that links to each step. The proof view on the G4 form and in the Document drift tab. |
| S8 Business case | **New "Impact" page** (nav) | Measured, brief and assumption numbers as labelled cards: machine time and cost per review, recall and quality, the brief's 8–12 weeks against Proofline's elapsed time; the simulation as a histogram of net benefit with the break-even line and its probability. Reads `results/business_case.json` and `kpis.json`. |
| S10 Review gaps | Review → G1 and G4 forms; Model page | G1 refuses the same person in both roles; G4 lets a finding's title and text be edited (shown as edited, and by whom); the inventory shows G1's edits. |
| S11 Drift by rule | Model → Document drift; Impact | A "Rule" or "Agent" tag on each drift item; recall split the same way on Impact. |
| S12 Deployment gate | Model → Versions; Monitoring | A `validated` badge on the version that carries it; a "Deploy check" per version: allowed or blocked, and why. |
| S13 Fix PRs | Model → Findings | "Draft fix" on a documentation finding: a popup with the proposed document change as a diff; "Open PR"; its status in the finding's tag. |

### Stretch (in order)
- [x] **S10 · Review gaps:** (done 15 Nov, see the log) I-104 (same name for both G1 roles), I-110 (G1 edits never reach `inventory.json`),
  G4 editing of finding text (D-045).
- [x] **S11 · Deterministic drift comparison:** (done 15 Nov, see the log) compare the extracted facts (cut-off, inputs, overlays, overrides,
  tier) in code; leave prose to the agent; report recall by "found by rule" and "found by agent".
- [ ] **S12 · Deployment gate:** the bank's deploy checks the `validated` alias in MLflow; show it in the tour.
- [ ] **S13 · Agent-drafted fix PRs** for documentation findings, approved by a person.
- ~~**S14 · Entra ID login**~~ dropped 15 Nov by the lead (the Trinity tenant's admin consent is unlikely in time); on the roadmap instead.

### Roadmap (not before Monday)
Hybrid porting (LLM only for constructs the porter rejects, frozen, labelled, same parity and G3); SS1/23 expected
evidence by tier and principle excerpts (check the Bank of England's reuse terms); model-risk checks on every PR;
"Ask the evidence"; "Verify audit trail"; PDF export; notifications.

## Suggested schedule
| When | Tasks |
|---|---|
| Sun 15 | S1, S2, S2b, S3, S4 |
| Mon 16 morning | S5, S6; the crossover test (two teammates) |
| Mon 16 afternoon | S7, S8; S9 from 16:00 |

## Handoff log (newest first)

### S14 · 16 Nov · The demo video
- **Made:** `docs/pack/demo_video.mp4` (1080p, 2:47; git-ignored, shared by link). Narration: `docs/pack/video_script.md`
  (final v5: plain words, what agents do, what code checks, what people decide, what the bank gains).
- **Voice-over:** `scripts/voiceover.py` generates one ElevenLabs clip per section (voice "Alice", speed 0.95) into
  `docs/pack/voiceover/clips/`; `--mix <music> --level 0.25` joins them over the music bed into
  `voiceover_final.mp3`. The music file is third-party and git-ignored: check its licence before uploading.
- **Picture:** `scripts/demo_video.py record` walks the public demo in a scripted browser (the problem slide
  `docs/pack/problem_slide.html`, Start pressed on the word "Proofline", tour steps 1 to 10), each section fitted to
  its clip with the stage waits cut out; `build` adds the end card and captions timed by forced alignment.
- **Checked:** still frames across every section; the lead watched and approved the cut.
- **Published:** https://www.youtube.com/watch?v=yyeepmqU_n0 (linked from the README); thumbnail
  `docs/pack/thumbnail.png`. The submission uses the public repository `anayaanj/proofline`.
- **Left:** a backup host for the video, and testing the link logged out on a laptop and a phone (spec 04 §5).

### S13 · 16 Nov · Start screen and the video cut
- **Changed:** the app opens on a navy Start screen; Start plays the Proofline animation (mark, wordmark, line,
  the three voices; about 3.6 s) and fades into the app (`Intro` in `web/src/demo.tsx`, `Shell` in
  `web/src/main.tsx`, `.intro` in `web/src/index.css`). It replaces the demo's welcome card: on a first visit Start
  also creates the workspace. Shown once per browser tab (`sessionStorage`), so a reload or the tour's "Start over"
  does not replay it; a new tab does.
- **Video:** `docs/pack/video_script.md` is v5: Start screen, the breach, the five gates (tour steps 1 to 10), and
  an end card that says "There's more: take the tour" with the URL. About 2:40. The app's tour is unchanged (19 steps).
- **Checked:** `npm run build`; the Start and animation frames in headless Chrome. Not clicked through in a browser.
- **Reviews:** the list no longer draws the five-dot line per review (the gate name stays). A review opens with a
  summary above G1: the reason (the monitoring breach with its metric, value and month, or "Started by a person"),
  the model owner and when it started; `GET /api/runs/{id}` now returns `trigger` as an
  object. The sidebar's "Demo · Live reviews left" chip is gone: the count is in New review's "Live (3 left)".
- **Who started it:** New review sends the current person; the API writes `trigger.json` (`kind: manual`, `by`) and
  a `review.started` audit event, and the summary shows "Started by <name>" (older reviews: "Started by a person").
  `mrf run --started-by <name>` does the same (`record_starter` in `src/mrf/graph/runner.py`), and
  `mrf workspace-template` passes the demo team's model owner, so the public demo's seeded reviews name a starter.
  With nobody chosen yet, the app starts as the first person on the team (Jose Anaya in the demo team).
- **About:** the sidebar's footer (model repo, AI answers) is replaced by an About link: `web/src/pages/About.tsx`
  has the project in one paragraph, the team, the two repositories, and the demo's disclosure (practice models,
  replayed AI answers).
- **End card:** `docs/pack/end_card.png` (1920×1080), rendered from `end_card.html` with headless Chrome.
- **Deployed** 16 Nov, 02:09 (revision `proofline--0000016`); the live bundle and the seeded reviews' starter were
  checked over HTTP, not clicked through.

### S12 · 16 Nov · Tests and findings in plain words
- **Changed:** each test now says what it checks and why (`TESTS` in `src/mrf/repo/validation_tests.py`), and each
  result carries a plain label ("Age band <25"), its sample, its pass line and a reading built by code from the
  metric's stored details ("51.4% approved, against 68.4% for 35-44"). One web component (`web/src/results.tsx`)
  shows this on the Model page's Tests tab, in a finding's proof (Findings tab, G4 "Proof") and replaces the value
  tiles; "Details" adds the 95% CI, why the rating, the evidence ID and the test ID. Findings get a display title
  (`explain`: the test's name, or "Document and code disagree: …" with the drift item's two sentences). The tour's
  first step names the scorecard instead of "M1".
- **Not changed:** `findings.json`, `metrics.json`, the report and the remediation issue keep the stored titles
  ("FAIR-04 · 4 results flagged"); a finding a validator edited at G4 keeps their title and text in the app.
- **Checked:** unit tests (`tests/repo/test_validation_tests.py`, `tests/repo/test_proof.py`); in a headless
  browser on M1: Tests → Sensitivity, Findings → Adverse impact (with Details), Protected inputs, a drift finding.
- **Left:** on the Findings tab an unedited finding's agent-written description is no longer shown (the table says
  the same with the numbers); it stays in the report and the G4 editor. Rule-based tests (SENS-02, FAIR-07) have no
  pass line; their rule is under Details. Not deployed; nothing is committed.
- **Tour:** each gate's form starts with what that signer would write (`SAYS` in `web/src/tour.tsx`, the texts of
  `tests/fixtures/approvals/m1_demo.yaml`), and G4 with the opinion and rationale; the visitor can change them and
  still presses Approve. Only while the tour runs.
  Each step now says what Proofline does at that point and why it can be trusted, and five steps after the issue
  show the rest: how the tests work, why to trust Proofline, version history, Value, assignment rules, context for
  the agents, and sources (18 steps).
- **Version history:** `scripts/demo_mlflow.py` also seeds M1 and M2 (older builds, then the build from the current
  commit, in use), and `mrf workspace-template` now runs `mlflow-sync`, so the replayed reviews are recorded on those
  versions. M1's current build is validated; M2's is in use with a "not fit" review, flagged as such.
- **Portfolio (D-082):** the five fictional models and the MLflow-only entry are off every page
  (`../proofline-demo-bank/models/m4_demo` to `m8_demo` deleted in the working tree, not committed). Their ten
  seeded reviews stay as history: `scripts/demo_portfolio.py` now seeds only those; they feed the Value page and are
  hidden from Reviews and the registry. The public demo still shows the models until `mrf workspace-template` and a
  redeploy.

### S9 · 15 Nov · Submission pack (without the deck and the video)
- **Changed:** `docs/samples/` (new, I-57): replays `R-M1-PACK` and `R-M2-PACK` with the scripted demo sign-offs;
  reports as PDF (Chromium print of `report.html`), Markdown and HTML, model documents, and the evidence files the
  README checks read. README: the public demo and samples up front, results (R rebuild, drift by rule, benchmark,
  business case), the gates as they now work, the web app in "Try it", limitations, repo map, M9's data; it now
  cites `R-M1-PACK` (`scripts/readme_assets.py` too). `docs/drafts/ARCHITECTURE_draft.md` and
  `docs/drafts/RAI_NOTE_draft.md` refreshed for S0–S11. `docs/pack/deck_inputs.md` (new): the deck doc's numbers,
  changes, resources and wording in the repo.
- **Also fixed today (lead's run-through):** I-111 Start over on Azure Files, I-112 the monitoring breach after a
  released re-validation. Both deployed.
- **Left:** the video (team); recall scoring (a teammate: `scripts/scoring_worksheet.py 3`, then `mrf kpis` and
  the notebook, then update the README row and `deck_inputs.md`); the README's images still come from an earlier
  replay (same numbers; regenerate with `scripts/readme_assets.py` if the layout matters); the RAI note's checks
  2–4 and the pre-submission reviews in the `submission-pack` skill; a designed one-page architecture image (an automatic Mermaid render was tried and was too tangled to use; the
  README's how-it-works image is a cleaner starting point).

### S11 · 15 Nov · Drift found by rule
- **Changed:** `src/mrf/stages/drift_rules.py` (new): code compares the old document's facts with the code's, from
  evidence only: the stated tier against the computed one, a stated cut-off in the decision section against the
  code's cut-off constant, the stated number of inputs and any input the document never names (only when it names
  most of them as the code does), and an adjustment or override the code applies that the document never mentions
  or says there is none of. Items use evidence placeholders, so they pass the same checks as the agent's. The
  Document stage keeps the agent's items in order, marks one `both` when a rule item in the same category cites any
  of the same evidence, and appends rule-only items (`found_by` on each drift item). Model → Document drift shows
  "Rule" (teal) and "Agent" (violet) tags; the worksheet shows who found each item; recall's details split
  `found_by_rule` and `found_by_agent_draft` from the scored runs (Impact card: "rule n · agent m"). D-081.
- **Measured on the recordings:** M1, the rules confirm 4 of the agent's 7 items (inputs, cut-off, adjustment,
  override); M2, 2 of 3 (tier, cut-off); M9, none (its document is the vignette itself). Rules found nothing the
  agent missed, so drift IDs and every prompt downstream are unchanged: all replays still come fully from the
  committed cache, the golden snapshots are unchanged, no re-record.
- **Calibration:** on the runs' evidence, never on the answer keys (docs/RULES.md rule 9).
- **Also fixed (found in the deck screenshots):** the tour panel let the main column paint through it (the sticky
  sidebar is a stacking context; `.rail` now has `z-index: 40`), and a hovered Tour button lost its colour.
- **Left:** the tier rule reads only tiers stated outside the skipped header sections (M1 states its tier in prose
  the extractor skips; the agent finds it). A rule-only item in a future run changes the validator's prompt, so a
  new legacy model may need a recording.

### S8 · 15 Nov · Business case, measured first
- **Benchmark:** 8 live runs on the configured Gemini models with billing on (`R-BENCH-<model>-3/4`; M1, M2, M3,
  M9 twice each; scripted sign-offs; no fallback calls, all completed; M3 stops at G3 by design). The free-tier runs
  (-1/-2) stay on disk and are listed as runs with fallback. Medians: 3.6 min of machine time and $0.20 of LLM
  cost per review (`results/benchmark.json`). A test-only DeepSeek benchmark (`R-DSBENCH-*`, D-079) is aggregated
  apart in `results/benchmark_deepseek.json` and excluded from every KPI.
- **Business case (`results/business_case.json`, Impact page):** 64% chance Proofline pays for itself over 10,000
  draws; median net £42k a year (90% between −£123k and £314k); about 6 working days per validation (range 3–17)
  against the brief's 8–12 weeks; share of effort absorbed 34% / 32% / 27% by tier; 63 items for a reviewer.
- **KPIs:** cost shown per model ($0.18 M1, $0.21 M2, $0.02 M3, $0.09 M9) instead of "price not verified"; runs on
  the test provider never enter a KPI. Parity Pass, 20/20 wrong numbers caught, documentation 10/11/9 of 16.
- **Live demo:** with billing on, the deployed app's cap is 10 live reviews a day (`deploy/azure.sh`, applied to
  the running app on 15 Nov).
- **Left:** recall needs a human scorer: `uv run python scripts/scoring_worksheet.py 3` (the Gemini runs), fill in
  `results/scoring/defects_self.TEMPLATE.yaml`, save it as `defects_self.yaml`, then `uv run mrf kpis` and the
  notebook. The crossover test is optional. Redeploy with S11.
- **Next task needs to know:** D-078 is the business case; re-run the notebook after `mrf kpis`, or
  `test_the_published_json_matches_the_code` fails.

### S10 · 15 Nov · Review gaps
- **Changed:** G1 refuses the same person in both roles; G4 refuses anyone who signed G3 or as model developer at
  any gate, in the gate and in the audit log (I-104). G1's edits are written to `inventory.json` (I-110). At G4 the
  independent validator can edit a finding's title, description and recommendation ("Edit" next to "Proof"); the
  finding becomes `edited` with `edited_by`, the Model page tags it "Edited by …", the report's status column says
  edited. Severity is not editable (the rules set it; rejecting stays the way to drop one). The gate refuses an edit
  whose description fails the evidence check (a typed number), that reads as an instruction to the agents, that
  names a signer, or that touches a rejected finding (`validate.check_edits`, a new optional `StageSpec.check_edits`
  run inside the gate's ask-again loop). D-080.
- **Checked:** unit tests for both separation rules and the edit refusal; M2 replays: an edit is published in
  `findings.json` and `report.md`, a typed number is refused at G4; in the browser, M1 at G4 (screenshot of the
  editor) and the Model page's tag.
- **Left:** an edited title changes the report writer's prompt (it lists titles and statuses), so in replay mode
  an edit at G4 has no recorded narrative and the report falls back to the data summary; live mode is unaffected.
- **Next task needs to know:** D-080 is the latest decision. The DeepSeek benchmark (D-079) was running during this
  session, so its stage times may be slightly inflated by these tests.

### S7 · 15 Nov · The 3-minute tour
- **Changed:** `web/src/tour.tsx` (new): a "Tour" button in the sidebar opens six steps (Monitoring → start M1 →
  parity → findings → sign and report → issue), each linked; steps tick off from M1's re-validation (the review
  monitoring opened), refreshed while the panel is open. Proof view on the G4 form ("Proof" per finding) and in the
  Model page's Document drift tab (`/api/runs/{id}/findings/{fid}/proof` also serves drift items; the model API
  returns `drift_run`). The issue popup opens from `#issue` on any navigation. The demo team is the four of us
  (`scripts/demo_team.py`, `scripts/demo_portfolio.py`). Compute cache (D-077): port runs, the legacy rerun, both S2
  checks and Validate's metrics memoised on their inputs, persisted in the image (`MRF_COMPUTE_CACHE`) and warmed at
  start-up; golden snapshots unchanged with it off, cold and warm.
- **Checked on the public URL:** the whole path signed in a browser (Jose, Omer, Ganavi): G1 → G5 in about 35 s,
  G3 16 s (was 69 s), the drift proof, the issue popup; no page errors. Sign-off names, comments and the G4
  rationale reach no prompt, so any signer replays the recordings.
- **Left:** a visitor must choose who they are before signing (the tour says who signs each gate); M1, M2 and M9's
  pre-completed reviews are still signed by the scripted "Demo …" names.
- **Next task needs to know (S8):** prices are in `config/prices.yaml` (15 Nov) and calls are priced by the served
  model; benchmark runs must not overlap other heavy work, or their stage times are inflated. D-077 is the latest
  decision.

### S6 · 15 Nov · Deployed to Azure
- **URL:** https://proofline.blackstone-494d8ae5.francecentral.azurecontainerapps.io (one replica, France Central,
  resource group `proofline-demo` on the lead's Azure for Students subscription).
- **Changed:** `Dockerfile` and `.dockerignore` (R 4.6.1 + `scorecard`, Python via uv, the built web app, the demo
  bank as a second build context, the workspace template built in the image, `gh`, a non-root user);
  `deploy/azure.sh` (registry, storage with an Azure Files share for workspaces, a standard Container Apps
  environment, the app through the stable API) and `deploy/teardown.sh`; `mrf serve --host`;
  `MRF_WORKSPACE_TEMPLATE`; "Open issue" refused in the demo without a sandbox repo. D-076.
- **Checked on the public URL:** welcome → workspace on Azure Files, 10 models, M2's G3 parity panel, a new M1
  review reaching G1 in 3 s; one test issue opened in `anayaanj/proofline-sandbox` through the app, then closed.
  Generated code runs in the labelled fallback (no OS sandbox on Linux; D-076 says why that is acceptable here).
- **Redeploy after a change:** `GEMINI_API_KEY=… MRF_GITHUB_REPO=anayaanj/proofline-sandbox MRF_GITHUB_TOKEN=…
  deploy/azure.sh` (the sandbox token is `SBX_GITHUB_TOKEN` in the lead's `.env`); about 1 minute when only code
  changed, longer when dependencies change (the image is built for amd64 under emulation).
- **Left:** costs run on the student credit until `deploy/teardown.sh`; the sandbox token expires in 30 days;
  workspaces are never cleaned up automatically.
- **Next task needs to know (S7):** the tour must work on the deployed app; redeploy after S7's changes. D-076 is the
  latest decision.

### S5 · 15 Nov · Demo workspaces, locally
- **Changed:** `config.py`: a request-scoped workspace (`workspace()`, `runs_dir()`, `db_path()`,
  `checkpoints_path()`, `team_db()`, `mlflow_db()`); every former use of `RUNS_DIR`, `DB_PATH`, `checkpoints.db`,
  `team.db` and `mlflow.db` now goes through them (unchanged when workspaces are off). `src/mrf/workspaces.py` (new):
  create, start over, the live-review budget (3 per workspace, `MRF_DAILY_LIVE_CAP` a day). `api/app.py`: an ASGI
  middleware sets the workspace from the `mrf_ws` cookie (401 without one), `GET/POST /api/workspace`,
  `POST /api/workspace/reset`, the graph cache keyed per workspace, live runs spending the budget (replay beyond it),
  403 on shared settings, sources and agent context. `mrf workspace-template` builds `workspaces/_template` (git-
  ignored). UI: `web/src/demo.tsx` (welcome, demo chip with live reviews left), the live option on New review,
  "Start over" in Settings. I-73 fixed in `mrf.llm.builder` and the five stages; the API refuses an instruction-like
  rejection comment. D-075; `.env.example` documents the new variables. Tests: `tests/api/test_workspaces.py`,
  `tests/llm/test_prompt_builder.py`; full suite 811 passed in 2 min 41 s.
- **See it:** `MRF_MODEL_REPO=../proofline-demo-bank uv run mrf workspace-template`, then
  `MRF_WORKSPACES=1 MRF_MODEL_REPO=../proofline-demo-bank uv run mrf serve` and open it in a private window.
- **Left:** no automatic clean-up of old workspaces (about 7 MB each); the person picker starts empty (a visitor
  chooses who they are); MLflow artifacts (if any) still go to the shared `mlruns/`.
- **Next task needs to know (S6):** the image needs R with the `scorecard` package, the built web app, the demo bank
  and `workspaces/_template` built at start-up or in the image; mount Azure Files at `MRF_WORKSPACES_DIR`; set
  `MRF_WORKSPACES=1`, `MRF_SECURE_COOKIE=1`, `GEMINI_API_KEY` and the sandbox GitHub token as secrets. D-075 is the
  latest decision.

### S4 · 15 Nov · A model written by others (scorecard only)
- **Changed:** `legacy_models/m9_scorecard_r/` (also copied to the demo bank, with `data/prepared/m9_germancredit.csv`
  and `data/SOURCES.yaml`): the `scorecard` package vignette's R code unchanged, the vignette as its document, the MIT
  licence, a README with attribution; baseline exported by `scripts/baselines/m9_export.R`. `schemas.py`:
  `provenance.origin: third_party`, `source`, `url`. `stages/validate.py`: decisions optional (FAIR-02/03/04 listed
  as not run without a cut-off). `stages/redevelop.py`: code the porter cannot translate gives "no rebuild" and the
  review continues. API and UI: provenance on Models ("Third party") and the Model page header (linked source,
  licence, "code Proofline has never seen"). Fixture `tests/fixtures/approvals/m9_demo.yaml`; test
  `tests/test_e2e_m9.py` (marked e2e) and golden snapshots. D-074. R's `scorecard` package installed from CRAN
  (needed in the S6 Docker image).
- **Recording:** `R-M9-DEMO2` (6 calls), added to `MANIFEST.yaml`; a demo-bank replay `R1115030631-m9` makes it
  show as reviewed in the app (runs count only for the repo they ran against).
- **Known issue:** Discover drafted M9's intended use from the bank context ("Used in UK retail banking…"); on the
  roadmap with a fix (an owner question instead).
- **Next task needs to know:** `mrf monitor` now also measures M9 (R with a frozen baseline). S5 creates
  per-visitor workspaces: runs, `team.db`, `factory.db`, `checkpoints.db`, `mlflow.db` and `runs/monitoring.json`.
  D-074 is the latest decision.

### S3 · 15 Nov · Performance monitoring
- **Changed:** `src/mrf/monitoring.py` (new): six simulated months per rebuilt model (M1, M2), resampled from the
  frozen production scores (seed 42; month 1 is a no-drift control), PSI against development, Gini rated as its drop
  from development (BT-02), A/E; the first Red month is a breach: audit event `monitoring.breach`, a re-validation
  review with `trigger.json` (breach, thresholds hash, seed, drift), never a duplicate while open; the result is saved
  as `runs/monitoring.json`. `mrf monitor` (CLI), `GET /api/monitoring`, `trigger` in `/api/runs/{id}`. UI:
  `web/src/trends.tsx` (charts with threshold bands, "Simulated"), Monitoring (a "Performance breach" tile, the breach
  first in the action queue opening its review, a Performance section), the Model page's Performance tab, the trigger
  on the review header. D-073 (reverses D-014's cut). Tests: `tests/test_monitoring.py`. No prompt changed: nothing
  recorded.
- **Result:** M1 "PSI breach, Aug" and M2 "PSI breach, Sep"; their re-validation reviews `R1115023157-m1` and
  `R1115023158-m2` wait at G1.
- **SS1/23:** the mrm-validator review supports SS-4.4 and SS-5.3 as Partial at most; nothing is claimed in the
  coverage matrix (D-073 has the accepted wording for the deck). Its other points are applied or on the roadmap.
- **See it:** Monitoring; Models → M1 → Performance; Reviews → `R1115023157-m1`.
- **Next task needs to know:** S4 adds models; `monitored_models()` takes any model with code and a frozen baseline
  in SAS or R, so a new one is monitored once it has a baseline. D-073 is the latest decision; new entries start at
  D-074.

### S2b · 15 Nov · Parity panel (and faster tests)
- **Changed:** `src/mrf/repo/parity_view.py` (new) and `GET /api/runs/{id}/parity`: the panel's content read from
  `parity_first_pass.json`, `parity_state.json` and, after G3, `parity.json`; the fix diff keeps only the hunks that
  change code. `web/src/parity.tsx` (new): label (SAS → Python, R → Python), legacy-rerun tag, L0–L4 cells per row
  (first port, approved fix, frozen coefficients, held-out; mismatch count on failures, values and evidence ID on
  hover), detector (teal) and agent (violet) diagnosis with the decisions reversed, the fix, edge cases (collapsed;
  legacy side on hover), the G3 sign-off (amber; hidden on the gate, where the timeline shows it). Used by
  `pages/Review.tsx` (G3 replaces its text lines) and `pages/Tests.tsx` (Rebuild parity detail). `Diff` moved to
  `ui.tsx`. Test: `tests/repo/test_parity_view.py`. No prompt changed, so nothing was recorded.
- **Faster loop:** deterministic parity runs are cached in-process (`memoised` in `parity/runs.py`); the replay files
  are marked `e2e` (`tests/conftest.py`). `uv run pytest -m "not e2e"` about 5 min; the full suite 14 min (781 passed).
- **See it:** Reviews → `R-M2-AT-G3` (M2 waiting at G3) or `R-M2-DEMO5` → G3; Models → M1 → Tests → Rebuild parity.
- **Left:** `/api/models/{key}` takes about 6 s for M1 (not from this task); `R-M2-AT-G3` is a demo run left at G3.
- **Next task needs to know:** S3 adds monitoring evidence; if it reaches the validator or report prompts, record M1
  and M2 once at the end of S3. D-072 is still the latest decision.

### S2 · 15 Nov · Held-out split and edge cases
- **Changed:** `src/mrf/parity/robustness.py` (new): after G3, with the approved port, (1) the split reshuffled with
  seed 7 and L0–L4 compared after both sides re-estimate; (2) edge cases, rows labelled `EDGE` (never fitted): a
  value on every break, a missing input, and for R factors each listed and an unseen code, compared per
  transformation (its WoE) and at the end (P, score, decision). Legacy side: M2's R code; for M1, real SAS output
  if committed for exactly that input (`docs/evidence/sas_oda_m1_edge/`), else the R emulation. Wired into
  `stages/redevelop.py` (`checks` in `parity.json`; Redevelop now passes the model folder, which the lineage of
  derived inputs needs), evidence `PAR-HELDOUT-*` and `PAR-EDGE-*` (`parity/runs.py`), report section 5
  (`report/render.py`, the template), the Tests tab (`repo/validation_tests.py`). `scripts/edge_cases.py` (write
  the SAS input; freeze SAS's output) and `--data`/`--out` on `scripts/sas_oda_run.py`. D-072. Tests:
  `tests/parity/test_parity_robustness.py` (8), one each in `tests/test_e2e_m1.py` and `tests/test_e2e_m2.py`.
- **Results:** held-out passes every level for M1 and M2. Edge cases: M2 41/41 against the legacy R; M1 36/36
  against the R emulation, **7 missing-input cases "not verified against SAS"** (the lead's wording): the port
  follows SAS's documented missing-value rule and the emulation does not; M1's data has no missing values and every
  reviewed row matched real SAS (D-061). 8 M1 cases skipped (array-built counts with no traced raw input; breaks no
  row reaches). Also found: M2 scores a missing loan purpose as "other" (its rule uses only `%in%`); the port
  reproduces it.
- **Recording:** M1 `R-M1-DEMO3` (validator and report recorded; `R-M1-DEMO4` is a later all-cache-hit run with the
  lineage fix) and M2 `R-M2-DEMO5` (validator and report). `MANIFEST.yaml` entries for M1 and M2 updated by hand
  from `_describe` (M3's run folder is not here). Golden snapshots refreshed for M1 and M2; M1's old 1e-14 noise
  failure is gone with the refresh.
- **See it:** Models → M1 or M2 → Tests → Rebuild parity; Reviews → `R-M1-DEMO4` → report, section 5.
- **Left:** (1) To verify the 7 cases on real SAS: `scripts/edge_cases.py write m1`, `sas_oda_run.py --data … --out
  …` in your own terminal, `edge_cases.py freeze m1 …` (ROADMAP §3); nothing else needs changing. (2) Superseded
  answers remain in the cache; stale local runs `R-M2-DEMO2`, `R-M2-DEMO3`, `R-M1-DEMO3`, `R-M2-DEMO4` can be
  deleted. (3) The new validator wording for M1 comes from `gemini-3.8-flash` (it was the fallback model before).
- **Next task needs to know:** S2b builds the parity panel from `parity.json`: `runs`, `checks.held_out.levels`,
  `checks.edge_cases.cases` (each with `transformation`, `case`, `input`, `legacy`, `port`, `match`, `verified`,
  `cause`), `legacy_rerun`, and the first iteration's `diagnosis`. D-072 is the latest decision; new entries start
  at D-073.

### S1 · 14 Nov, night · R rebuild of M2
- **Changed:** `src/mrf/parity/r_porter.py` (new): a statement-level literal port of M2's base-R idioms; anything
  else raises `PortError`. `src/mrf/parity/runs.py`: SAS/R dispatch (`port_program`), `inputs_from_r`, and
  `rerun_legacy` (the legacy R rerun by `Rscript --vanilla` under Seatbelt, via `run_rscript` in
  `src/mrf/tools/sandbox.py`, checked against the frozen baseline, evidence `PAR-LEGACY-RERUN`); `run_a` now needs a
  G3 approval for a non-literal variant. `src/mrf/parity/detectors.py`: R1–R4, run on R programs only (M1
  unchanged); catalogue in `docs/parity_gotchas.md`; `config/parity.yaml` lists them.
  `src/mrf/parity/baseline.py` reads R's `bins.csv`. `src/mrf/stages/redevelop.py`: runs for SAS and R; for R, Run A
  scores with the approved port and its evidence is registered only after G3; Run A's results in the state are
  refreshed after G3 (the report showed the pre-G3 Run A before). `src/mrf/repo/validation_tests.py`: the rerun row
  on the Tests tab. D-071. Tests: `tests/parity/test_parity_r.py` (17), `tests/test_e2e_m2.py` (rebuild and header).
- **Trap (D-071):** M2's code relies on `cut()`'s unstated `right = TRUE`; the literal port uses `np.digitize`'s
  `right=False`. First pass fails L0–L4 and would reverse 33 decisions; R1 matches at 0.95; the fix flips that
  argument on three lines and passes every level (WoE bit-identical). M2's code and baseline are unchanged.
- **Recording:** M2 re-recorded as `R-M2-DEMO3` (8 calls: Discover and Document replayed; Redevelop, validator and
  report recorded). `MANIFEST.yaml`'s M2 entry was updated by hand from `write_cache_manifest._describe`, because
  the M1 and M3 run folders are not on this machine. M2 golden `report.md` refreshed (`model_doc.md` unchanged).
- **See it:** Reviews → `R-M2-DEMO4` (a clean replay) → G3; Models → M2 → Tests → Rebuild parity.
- **Left:** (1) `tests/test_e2e_m1.py` golden `report.md` was already failing before S1: float noise around 1e-14 in
  two parity values and one FAIR-LDA value; decide whether to refresh it. (2) Stale local runs from this session:
  `R-M2-DEMO2` (stopped at G3 by the evidence bug since fixed) and `R-M2-DEMO3` (its `report.md` shows the
  pre-fix Run A table); both can be deleted. (3) The cache still holds superseded M2 answers (old validator and
  report, one orphan redevelop); `scripts/prune_cache.py` needs replays of all three models to prune. (4) The
  validator's new wording calls a high information value an "instability or overfitting risk"; the rule (leakage
  check) is unchanged. (5) A server from an earlier session was on port 8000; screenshots used `--port 8010`.
- **Next task needs to know:** S2 adds held-out and edge-case checks to the same `parity.json`; for M2 the edge
  cases should include the `cut()` breaks (9, 15, 24, 36 months; 25, 30, 40, 50 years), run through the legacy R
  with `run_rscript`. D-071 is the latest decision; new entries start at D-072.

### S0 · 14 Nov, night · Proof view and issue popup
- **Changed:** `src/mrf/repo/proof.py` (new) and `GET /api/runs/{id}/findings/{fid}/proof` in `src/mrf/api/app.py`:
  a finding's values, and its document and code passages read from the model folder at `run.json`'s
  `model_commit` (the working tree when absent; older runs have none). A metric about one input finds that input
  in the code as a whole word. Nearby hits merge into one passage per file. `web/src/proof.tsx` renders it on the
  Model page's Findings tab (CSS class `srcview`; `.src` is taken by the gate-line dots). Test:
  `tests/repo/test_proof.py`.
- **Remediation (D-070):** "Open issue" on the Model page whenever there is a validated review without an issue;
  a popup edits Proofline's draft; the findings tracked are the IDs left in the checklist.
  `remediation.json` is written before the second GitHub call.
- **See it:** Models → M2 → Findings → expand F-01 or "Documentation drift: decision cutoff".
- **Left:** the proof view is not yet on the G4 sign-off form or the Document drift tab (S7). Metric findings
  about groups (e.g. age bands) show values only. Nothing is committed.
- **Next task needs to know:** D-070 is the latest decision number; new entries start at D-071.
