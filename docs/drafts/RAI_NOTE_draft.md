> **DRAFT for the team (5 Nov; claims corrected 6 Nov; refreshed 15 Nov for S0–S11).** Before submission: work
> through the checks at the end, then delete this box (keep the sources line).

# Proofline · Responsible AI note

Proofline drafts SS1/23 documentation and validation reports, and rebuilds legacy SAS and R scorecards in Python with
proof of parity, then monitors them. It supports developers, validators and approvers, never replaces them, and makes no decisions
about individuals.

**Data.** Public data only: UCI *Default of Credit Card Clients* (Taiwan, 2005) and UCI *South German Credit*
(1973–75) and UCI *Statlog German Credit* (for M9), all CC BY 4.0, and a 5,000-row ULB / Worldline fraud sample
(ODbL 1.0). No personal data. Three "legacy" models and their planted defects were built for this project; M9 is
the `scorecard` R package's own example (MIT), unchanged. Downloads are hash-checked.

**Privacy.**
- Agents receive code, documents, schemas and statistics computed by code, never data rows: no prompt function
  accepts rows, and the metric code sets minimum group sizes (fairness: 100 accounts, 20 defaults). A ledger
  records each prompt's hash and size, never its text.
- Every prompt is scanned for secrets and for names typed at the gates, which are blocked; a rejection comment
  that names a signer is refused.
- Gemini API with billing on, so Google's paid-service data terms apply (prompts are not used to improve
  its products, and are logged for a limited period to detect policy violations, keep the service secure and meet
  legal disclosure duties). The public demo replays recorded
  answers; a few live reviews per visitor call Gemini under a daily cap. DeepSeek's API served a few test runs
  only (D-079). Production needs a bank-hosted or contracted model.
- M1's challenger model excludes sex and two proxy variables, marital status and education (a test enforces
  this); age stays, because M1 itself uses it (D-023).

**Bias.** Tested on all decided accounts, with bootstrap 95% confidence intervals and minimum group sizes:
- **M1.** Under-25s are approved at **0.752** times the rate of 35–44s (CI 0.721–0.781; holdout 0.760). The
  equal-opportunity gap across age bands is 0.161. Age is a direct input, so the report asks the owner for the
  Equality Act 2010 Sch. 3 para 20A evidence.
- **M2.** Foreign-worker status is an input. Code rates it **Critical**, so the opinion floor is *not fit*.

A flag is a screening signal; justifying a disparity is a human decision. The legal framing is context, not
advice.

**Limitations.**
- Old, non-UK data and tidy self-written models: this shows the method, not portfolio risk. The fraud data has no
  protected attributes. M1's baseline is an R emulation of the SAS code, which matches a real SAS run (SAS OnDemand
  for Academics, 7 Nov) within every parity tolerance (D-061).
- Not built: proxy detection (FAIR-06), intersectional fairness, extra sensitivity and stress tests (each report
  lists them as not tested).
- Monitoring months are simulated from the frozen scores, and labelled so.
- Prototype: no authentication, so separation of duties is enforced on typed names. Outside macOS the sandbox does
  not isolate network or files; in the public demo the container is the boundary (D-044).

**Safeguards.**
- **Numbers come from code.** Code fills evidence placeholders; typed numbers (digits, and number words from
  "three" up; dates, years and identifiers excepted) are blocked. **0** reached a report; **20/20** seeded wrong
  numbers were caught, with 0 of 8 false alarms (planted by the builder; a blind set is pending).
- **Five named human gates.** Code computes the opinion floor; the human validator writes the opinion and can reject
  findings, with a reason. Separation of duties is role-played and enforced by code: two people at G1, and no G3 signer or model developer
  at G4. The validator may reword a finding, never its numbers.
- **A barrier for the validator agent.** It sees only whitelisted evidence (a canary test checks for leaks) and
  runs on the same provider; production should use a different one.
- **Planted model mutants.** **5/5** detected, 4 at the expected severity (planted by the builder). Defect recall
  will be scored blind by a teammate.
- **Drift by rule.** Code checks the old document's tier, cut-off, inputs, adjustments and overrides itself, so
  those drift items do not depend on an agent noticing them.
- **Generated code.** It passes an import allow-list and runs in Seatbelt on macOS (no network, no writes outside
  its folder). LLM-written code never runs.
- **Prompt injection.** Legacy content is wrapped as untrusted data. The planted injection and two variants are
  flagged, not obeyed; instruction-like rejection comments are refused at the gate; and agents cannot set severities, the opinion floor or gate decisions.
- **Audit and replay.** A hash-chained audit log records every sign-off. Recorded runs replay offline without an
  API key; repeated replays on one Mac matched for both models (**2/2**), and CI replays M1 on Linux.
- **Our own agents** are inventoried and tiered as models, with agent cards. AI tools and libraries:
  `docs/AI_USAGE.md`.

*Sources: runs `R-M1-PACK` and `R-M2-PACK` (`docs/samples/`), `results/kpis.json`, `docs/DECISIONS.md`.*

---
**Checks before submission (team):**
1. ~~Confirm the Gemini free-tier data-use terms and state them, or move to a paid tier.~~ Stated above (checked
   on the live terms page, 6 Nov); the Fri 13 fact-check confirms the wording.
2. Run `fact-checker` on this note (legal framing, licences).
3. Replace "pending" with the blind recall result.
4. After the guard rails (I-53): if CI compares the replayed reports with golden copies, update the replay line.
