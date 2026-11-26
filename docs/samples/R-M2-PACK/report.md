# Model validation report · Private loan application scorecard

| | |
|---|---|
| **Model** | m2 · inventory ID CR-APP-0002 · R legacy, Python rebuild |
| **Run** | R-M2-PACK · generated 2026-11-15 22:53 UTC · LLM mode: replay · sign-offs: scripted |
| **Validation opinion** | **Not fit** · scripted sign-off (fixture name: Demo Validator) |
| **Opinion floor (computed by code)** | Not fit |
| **Framework** | Supports PRA SS1/23 evidence (April 2026 text). This report is not a statement of compliance. |

> Produced by Proofline: agents draft, code proves, people sign. Every number in this report was inserted from the
> evidence store; footnotes give the evidence ID and its source.

**Key findings (written by code from the evidence):**

- **Critical:** F-01 Direct Use of Protected Characteristics as Model Predictors
- Documentation drift rated High by code: F-05 (tier), F-06 (cutoff).
- Code computes Tier 1[^1]; the old inventory claims Tier 2.
- A literal port of the legacy code reverses 33[^65] decisions; after the fix approved at G3, parity passes at every level (section 5).

## 1. Executive summary and opinion

This validation report evaluates the Private loan application scorecard, which is categorized as a Tier 1[^1] model [^1].

The independent validator recorded a validation opinion of Not fit, aligned with the code-computed floor of Not fit [^2].

The validation assessment supports SS1/23 evidence review requirements across model governance, performance, and fairness standards [^1] [^2].

In total, 7[^2] findings were confirmed at G4, comprising 1[^3] critical finding, 2[^4] high findings, 3[^5] medium findings, 1[^6] low finding, and 0[^7] observation findings [^2] [^3] [^4] [^5] [^6] [^7].

The confirmed findings are F-01 [Critical] Direct Use of Protected Characteristics as Model Predictors, F-02 [Medium] Suspiciously High Information Value for Predictors, F-03 [Medium] Adverse Impact Ratio Breaches for Young Age Bands, F-04 [Medium] Equal Opportunity Difference Across Age Cohorts, F-05 [High] Documentation Drift: Model Tier Misalignment, F-06 [High] Documentation Drift: Decision Cut-off Discrepancy, and F-07 [Low] Documentation Drift: Base Odds Scaling Discrepancy [^2].

**Validator's rationale:** A protected characteristic (foreign worker) is a model input, which is a Critical finding; the model cannot be used until it is rebuilt without it and revalidated.

## 2. Scope, inventory check and tier reassessment

| Field | Value |
|---|---|
| Purpose | Rank new applications for unsecured private loans by their risk of not being repaid as agreed using a logistic regression scorecard. |
| Intended use | Accept or decline new applications for unsecured private loans at the point of application. |
| Model type | Logistic regression scorecard (WoE) |
| Target | bad |
| Inputs | 10 variables: w_stat_b, w_dur_b, w_hist_b, w_purp_b, w_amt_b, w_sav_b, w_emp_b, w_age_b, w_fw_b, w_std_b |
| Owner (claimed in the old inventory) | K. Schmidt, Retail Credit Risk Analytics |
| Tier (computed) | Tier 1 (materiality 3 × complexity 2) |
| Tier (claimed in old inventory) | Tier 2 |
| Last validated (claimed) | 2017-02-28 |



## 3. Conceptual soundness

| Test | Metric | Split / group | Value | 95% CI | RAG | Evidence |
|---|---|---|---|---|---|---|
| EXPL-01 | Information value: w_stat_b | dev · w_stat_b | 0.659 | — | <span class="rag rag-amber">Amber</span> | `MET-EXPL-01-IV-W_STAT_B-DEV` |
| EXPL-01 | Information value: w_dur_b | dev · w_dur_b | 0.191 | — | <span class="rag rag-green">Green</span> | `MET-EXPL-01-IV-W_DUR_B-DEV` |
| EXPL-01 | Information value: w_hist_b | dev · w_hist_b | 0.159 | — | <span class="rag rag-green">Green</span> | `MET-EXPL-01-IV-W_HIST_B-DEV` |
| EXPL-01 | Information value: w_purp_b | dev · w_purp_b | 0.152 | — | <span class="rag rag-green">Green</span> | `MET-EXPL-01-IV-W_PURP_B-DEV` |
| EXPL-01 | Information value: w_amt_b | dev · w_amt_b | 0.139 | — | <span class="rag rag-green">Green</span> | `MET-EXPL-01-IV-W_AMT_B-DEV` |
| EXPL-01 | Information value: w_sav_b | dev · w_sav_b | 0.181 | — | <span class="rag rag-green">Green</span> | `MET-EXPL-01-IV-W_SAV_B-DEV` |
| EXPL-01 | Information value: w_emp_b | dev · w_emp_b | 0.051 | — | <span class="rag rag-green">Green</span> | `MET-EXPL-01-IV-W_EMP_B-DEV` |
| EXPL-01 | Information value: w_age_b | dev · w_age_b | 0.073 | — | <span class="rag rag-green">Green</span> | `MET-EXPL-01-IV-W_AGE_B-DEV` |
| EXPL-01 | Information value: w_fw_b | dev · w_fw_b | 0.033 | — | <span class="rag rag-green">Green</span> | `MET-EXPL-01-IV-W_FW_B-DEV` |
| EXPL-01 | Information value: w_std_b | dev · w_std_b | 1.257 | — | <span class="rag rag-amber">Amber</span> | `MET-EXPL-01-IV-W_STD_B-DEV` |

## 4. Data

| Item | Value | Evidence |
|---|---|---|
| Data dictionary supplied with the model | data_dictionary.csv | `DATA-DICT` |
| Event rate of bad (all rows) | 30.0% | `DATA-PROFILE-EVENT-RATE` |
| Event rate in the DEV sample | 30.0% | `DATA-PROFILE-EVENT-RATE-DEV` |
| Event rate in the HOLDOUT sample | 30.0% | `DATA-PROFILE-EVENT-RATE-HOLDOUT` |
| Protected or proxy attributes present in the data | alter, famges, gastarb | `DATA-PROFILE-GROUPS-PRESENT` |
| Rows in the model data | 1,000 | `DATA-PROFILE-ROWS` |
| Rows in the DEV sample | 700 | `DATA-PROFILE-ROWS-DEV` |
| Rows in the HOLDOUT sample | 300 | `DATA-PROFILE-ROWS-HOLDOUT` |

| Test | Metric | Split / group | Value | 95% CI | RAG | Evidence |
|---|---|---|---|---|---|---|
| DQ-01 | Schema and codes | — | 0.000 | — | <span class="rag rag-green">Green</span> | `MET-DQ-01-COLUMNS_WITH_ISSUES` |

## 5. Implementation and parity

Production candidate: **Run A** (frozen legacy coefficients in Python scoring code). Redevelopment evidence: **Run B** (re-estimation in the Redevelop stage: a deterministic literal port, then the catalogued fix after a named G3 approval).

| Run | Level | Comparison | Rows | Mismatches | Max abs diff | Tolerance | Result |
|---|---|---|---|---|---|---|---|
| Run B | L0 | woe_per_row | 1,000 | 0 | 0.000 | 0.000 | <span class="rag rag-green">PASS</span> |
| Run B | L1 | coefficients | 11 | 0 | 1.95e-08 | 1.00e-06 | <span class="rag rag-green">PASS</span> |
| Run B | L2 | probabilities | 1,000 | 0 | 3.07e-09 | 1.00e-06 | <span class="rag rag-green">PASS</span> |
| Run B | L3 | points | 1,000 | 0 | 0.000 | 0.000 | <span class="rag rag-green">PASS</span> |
| Run B | L4 | decisions | 1,000 | 0 | 0.000 | 0.000 | <span class="rag rag-green">PASS</span> |
| Run A | L0 | woe_per_row | 1,000 | 0 | 0.000 | 0.000 | <span class="rag rag-green">PASS</span> |
| Run A | L2 | probabilities | 1,000 | 0 | 2.22e-16 | 1.00e-06 | <span class="rag rag-green">PASS</span> |
| Run A | L3 | points | 1,000 | 0 | 0.000 | 0.000 | <span class="rag rag-green">PASS</span> |
| Run A | L4 | decisions | 1,000 | 0 | 0.000 | 0.000 | <span class="rag rag-green">PASS</span> |
| Held-out (seed 7) | L0 | woe_per_row | 1,000 | 0 | 0.000 | 0.000 | <span class="rag rag-green">PASS</span> |
| Held-out (seed 7) | L1 | coefficients | 11 | 0 | 5.59e-09 | 1.00e-06 | <span class="rag rag-green">PASS</span> |
| Held-out (seed 7) | L2 | probabilities | 1,000 | 0 | 1.00e-09 | 1.00e-06 | <span class="rag rag-green">PASS</span> |
| Held-out (seed 7) | L3 | points | 1,000 | 0 | 0.000 | 0.000 | <span class="rag rag-green">PASS</span> |
| Held-out (seed 7) | L4 | decisions | 1,000 | 0 | 0.000 | 0.000 | <span class="rag rag-green">PASS</span> |

**Held-out split.** The split was reshuffled with seed 7 (426 rows changed sample), and both the legacy R code (Rscript) and the approved port re-estimated on it: PASS (rows labelled "Held-out" above).

**Edge cases.** 41 of 41 synthetic cases match the legacy R code (Rscript): values on every break, missing inputs, and for R factors each listed and an unseen code. Each case compares the transformation's WoE and the final probability, score and decision.

| Transformation | Cases | Match | Not matching | Not verified against SAS |
|---|---|---|---|---|
| `dur_b = cut(laufzeit)` | 5 | 5 | — | — |
| `amt_b = cut(hoehe)` | 5 | 5 | — | — |
| `age_b = cut(alter)` | 5 | 5 | — | — |
| `stat_b = factor(laufkont)` | 2 | 2 | — | — |
| `hist_b = factor(moral)` | 5 | 5 | — | — |
| `purp_b = factor(verw)` | 7 | 7 | — | — |
| `sav_b = factor(sparkont)` | 4 | 4 | — | — |
| `emp_b = factor(beszeit)` | 4 | 4 | — | — |
| `fw_b = factor(gastarb)` | 2 | 2 | — | — |
| `std_b = factor(stund)` | 2 | 2 | — | — |


**Diagnosis of the first-pass failure (approved at G3 by Demo Developer):** The literal port of the legacy R scorecard model failed parity testing at Gate G3 with status FAIL[^63]. Sandbox execution confirmed that the legacy R model reruns cleanly [^60]. Deterministic detector R1 identified the mismatch with diagnosis R1 (confidence 0.95)[^64]. This parity failure causes scoring discrepancies that would reverse 33[^65] decisions relative to the legacy model [^65].

The first-pass literal port would have reversed 33 decisions; the approved fix reverses none.

## 6. Discrimination and back-testing

| Test | Metric | Split / group | Value | 95% CI | RAG | Evidence |
|---|---|---|---|---|---|---|
| DISC-01 | AUC | dev | 0.887 | [0.860, 0.912] | <span class="rag rag-na">N/A</span> | `MET-DISC-01-AUC-DEV` |
| DISC-01 | Gini | dev | 0.774 | [0.720, 0.823] | <span class="rag rag-green">Green</span> | `MET-DISC-01-GINI-DEV` |
| DISC-03 | KS statistic | dev | 0.621 | [0.574, 0.693] | <span class="rag rag-green">Green</span> | `MET-DISC-03-KS-DEV` |
| DISC-01 | AUC | holdout | 0.897 | [0.858, 0.932] | <span class="rag rag-na">N/A</span> | `MET-DISC-01-AUC-HOLDOUT` |
| DISC-01 | Gini | holdout | 0.794 | [0.717, 0.865] | <span class="rag rag-green">Green</span> | `MET-DISC-01-GINI-HOLDOUT` |
| DISC-03 | KS statistic | holdout | 0.675 | [0.590, 0.770] | <span class="rag rag-green">Green</span> | `MET-DISC-03-KS-HOLDOUT` |
| BT-01 | Out-of-sample back-test: relative Gini drop (dev to holdout) | holdout | -0.026 | [-0.153, 0.085] | <span class="rag rag-green">Green</span> | `MET-BT-01-RELATIVE_GINI_DROP-HOLDOUT` |

The model development dataset consists of 700[^8] rows and the holdout dataset consists of 300[^9] rows out of 1,000[^10] total rows, with an overall bad event rate of 30.0%[^11] [^8] [^9] [^10] [^11]. The event rate in the development sample is 30.0%[^12] and in the holdout sample is 30.0%[^13] [^12] [^13]. Model discrimination demonstrates an AUC of 0.887[^14] on development and 0.897[^15] on holdout, corresponding to Gini values of 0.774[^16] and 0.794[^17] respectively, with a relative Gini drop of -0.026[^18] [^14] [^15] [^16] [^17] [^18]. The Kolmogorov-Smirnov statistic is 0.621[^19] on development and 0.675[^20] on holdout [^19] [^20]. Calibration evaluation shows a Hosmer-Lemeshow test p-value of 0.852[^21] on development and 0.732[^22] on holdout, alongside a Brier score of 0.116[^23] on development and 0.110[^24] on holdout [^21] [^22] [^23] [^24]. The Brier skill score is 0.448[^25] on development and 0.475[^26] on holdout, while the calibration-in-the-large A/E ratio is 1.000[^27] on development and 0.997[^28] on holdout with calibration slopes of 1.000[^29] and 0.942[^30] respectively [^25] [^26] [^27] [^28] [^29] [^30]. Jeffreys test p-values for portfolio calibration are 0.498[^31] on development and 0.509[^32] on holdout, with red grades count of 0.000[^33] on development and 0.000[^34] on holdout [^31] [^32] [^33] [^34]. Score population stability on holdout yields a PSI of 0.041[^35]. However, predictor exploration identified suspiciously high information values, notably for predictor w_std_b at 1.257[^36] and w_stat_b at 0.659[^37], leading to confirmed finding F-02 [Medium] Suspiciously High Information Value for Predictors [^36] [^37] [^2].

## 7. Calibration

| Test | Metric | Split / group | Value | 95% CI | RAG | Evidence |
|---|---|---|---|---|---|---|
| CAL-02 | Brier score | dev | 0.116 | — | <span class="rag rag-na">N/A</span> | `MET-CAL-02-BRIER-DEV` |
| CAL-02 | Brier skill score | dev | 0.448 | — | <span class="rag rag-green">Green</span> | `MET-CAL-02-BSS-DEV` |
| CAL-05 | Calibration-in-the-large (A/E) | dev | 1.000 | [0.905, 1.090] | <span class="rag rag-green">Green</span> | `MET-CAL-05-AE_RATIO-DEV` |
| CAL-05 | Calibration slope | dev | 1.000 | [0.847, 1.153] | <span class="rag rag-green">Green</span> | `MET-CAL-05-SLOPE-DEV` |
| CAL-04 | Jeffreys test: section summary | dev | 0.000 | — | <span class="rag rag-green">Green</span> | `MET-CAL-04-RED_GRADES-DEV` |
| CAL-04 | Jeffreys test: portfolio | dev · portfolio | 0.498 | — | <span class="rag rag-green">Green</span> | `MET-CAL-04-JEFFREYS_PVALUE-PORTFOLIO-DEV` |
| CAL-04 | Jeffreys test: grade G1 | dev · G1 | 1.000 | — | <span class="rag rag-green">Green</span> | `MET-CAL-04-JEFFREYS_PVALUE-G1-DEV` |
| CAL-04 | Jeffreys test: grade G2 | dev · G2 | 1.000 | — | <span class="rag rag-green">Green</span> | `MET-CAL-04-JEFFREYS_PVALUE-G2-DEV` |
| CAL-04 | Jeffreys test: grade G3 | dev · G3 | 1.000 | — | <span class="rag rag-green">Green</span> | `MET-CAL-04-JEFFREYS_PVALUE-G3-DEV` |
| CAL-04 | Jeffreys test: grade G4 | dev · G4 | 1.000 | — | <span class="rag rag-green">Green</span> | `MET-CAL-04-JEFFREYS_PVALUE-G4-DEV` |
| CAL-04 | Jeffreys test: grade G5 | dev · G5 | 1.000 | — | <span class="rag rag-green">Green</span> | `MET-CAL-04-JEFFREYS_PVALUE-G5-DEV` |
| CAL-01 | Hosmer-Lemeshow test (information only) | dev | 0.852 | — | <span class="rag rag-na">N/A</span> | `MET-CAL-01-HL_PVALUE-DEV` |
| CAL-02 | Brier score | holdout | 0.110 | — | <span class="rag rag-na">N/A</span> | `MET-CAL-02-BRIER-HOLDOUT` |
| CAL-02 | Brier skill score | holdout | 0.475 | — | <span class="rag rag-green">Green</span> | `MET-CAL-02-BSS-HOLDOUT` |
| CAL-05 | Calibration-in-the-large (A/E) | holdout | 0.997 | [0.868, 1.119] | <span class="rag rag-green">Green</span> | `MET-CAL-05-AE_RATIO-HOLDOUT` |
| CAL-05 | Calibration slope | holdout | 0.942 | [0.727, 1.156] | <span class="rag rag-green">Green</span> | `MET-CAL-05-SLOPE-HOLDOUT` |
| CAL-04 | Jeffreys test: section summary | holdout | 0.000 | — | <span class="rag rag-green">Green</span> | `MET-CAL-04-RED_GRADES-HOLDOUT` |
| CAL-04 | Jeffreys test: portfolio | holdout · portfolio | 0.509 | — | <span class="rag rag-green">Green</span> | `MET-CAL-04-JEFFREYS_PVALUE-PORTFOLIO-HOLDOUT` |
| CAL-04 | Jeffreys test: grade G1 | holdout · G1 | 0.531 | — | <span class="rag rag-green">Green</span> | `MET-CAL-04-JEFFREYS_PVALUE-G1-HOLDOUT` |
| CAL-04 | Jeffreys test: grade G2 | holdout · G2 | 0.677 | — | <span class="rag rag-green">Green</span> | `MET-CAL-04-JEFFREYS_PVALUE-G2-HOLDOUT` |
| CAL-01 | Hosmer-Lemeshow test (information only) | holdout | 0.732 | — | <span class="rag rag-na">N/A</span> | `MET-CAL-01-HL_PVALUE-HOLDOUT` |

## 8. Stability

| Test | Metric | Split / group | Value | 95% CI | RAG | Evidence |
|---|---|---|---|---|---|---|
| STAB-01 | Population stability index (score) | holdout | 0.041 | [0.029, 0.173] | <span class="rag rag-green">Green</span> | `MET-STAB-01-PSI-HOLDOUT` |

## 9. Sensitivity and explainability

_No results._

## 10. Benchmarking

_No results._

## 11. Fairness and customer outcomes

| Test | Metric | Split / group | Value | 95% CI | RAG | Evidence |
|---|---|---|---|---|---|---|
| FAIR-04 | Adverse impact ratio: AGE_BAND=&lt;25 | AGE_BAND=&lt;25 | 0.713 | [0.580, 0.842] | <span class="rag rag-amber">Amber</span> | `MET-FAIR-04-AIR-AGE_BAND-LT25` |
| FAIR-04 | Adverse impact ratio: AGE_BAND=25-34 | AGE_BAND=25-34 | 0.891 | [0.795, 0.997] | <span class="rag rag-amber">Amber</span> | `MET-FAIR-04-AIR-AGE_BAND-25-34` |
| FAIR-04 | Adverse impact ratio: AGE_BAND=35-44 (reference) | AGE_BAND=35-44 | 1.000 | — | <span class="rag rag-na">N/A</span> | `MET-FAIR-04-AIR-AGE_BAND-35-44` |
| FAIR-04 | Adverse impact ratio: AGE_BAND=45-54 | AGE_BAND=45-54 | 1.094 | [0.952, 1.234] | <span class="rag rag-green">Green</span> | `MET-FAIR-04-AIR-AGE_BAND-45-54` |
| FAIR-04 | Adverse impact ratio: AGE_BAND=55+ | AGE_BAND=55+ | — | — | <span class="rag rag-na">N/A</span> | `MET-FAIR-04-AIR-AGE_BAND-55PLUS` |
| FAIR-02 | Equal opportunity difference by AGE_BAND | AGE_BAND | 0.174 | [0.084, 0.287] | <span class="rag rag-amber">Amber</span> | `MET-FAIR-02-EOD-AGE_BAND` |
| FAIR-05 | Observed/expected defaults: AGE_BAND=&lt;25 | AGE_BAND=&lt;25 | 1.024 | [0.882, 1.177] | <span class="rag rag-green">Green</span> | `MET-FAIR-05-OE_RATIO-AGE_BAND-LT25` |
| FAIR-05 | AUC gap: AGE_BAND=&lt;25 | AGE_BAND=&lt;25 | 0.026 | [-0.027, 0.085] | <span class="rag rag-green">Green</span> | `MET-FAIR-05-AUC_GAP-AGE_BAND-LT25` |
| FAIR-05 | Observed/expected defaults: AGE_BAND=25-34 | AGE_BAND=25-34 | 1.065 | [0.944, 1.172] | <span class="rag rag-green">Green</span> | `MET-FAIR-05-OE_RATIO-AGE_BAND-25-34` |
| FAIR-05 | AUC gap: AGE_BAND=25-34 | AGE_BAND=25-34 | 0.004 | [-0.022, 0.031] | <span class="rag rag-green">Green</span> | `MET-FAIR-05-AUC_GAP-AGE_BAND-25-34` |
| FAIR-05 | Observed/expected defaults: AGE_BAND=35-44 | AGE_BAND=35-44 | 0.908 | [0.746, 1.058] | <span class="rag rag-green">Green</span> | `MET-FAIR-05-OE_RATIO-AGE_BAND-35-44` |
| FAIR-05 | AUC gap: AGE_BAND=35-44 | AGE_BAND=35-44 | 0.001 | [-0.038, 0.047] | <span class="rag rag-green">Green</span> | `MET-FAIR-05-AUC_GAP-AGE_BAND-35-44` |
| FAIR-05 | Observed/expected defaults: AGE_BAND=45-54 | AGE_BAND=45-54 | 0.982 | [0.746, 1.225] | <span class="rag rag-green">Green</span> | `MET-FAIR-05-OE_RATIO-AGE_BAND-45-54` |
| FAIR-05 | AUC gap: AGE_BAND=45-54 | AGE_BAND=45-54 | -0.018 | [-0.067, 0.042] | <span class="rag rag-green">Green</span> | `MET-FAIR-05-AUC_GAP-AGE_BAND-45-54` |
| FAIR-05 | Observed/expected defaults: AGE_BAND=55+ | AGE_BAND=55+ | — | — | <span class="rag rag-na">N/A</span> | `MET-FAIR-05-OE_RATIO-AGE_BAND-55PLUS` |
| FAIR-05 | AUC gap: AGE_BAND=55+ | AGE_BAND=55+ | — | — | <span class="rag rag-na">N/A</span> | `MET-FAIR-05-AUC_GAP-AGE_BAND-55PLUS` |
| FAIR-04 | Adverse impact ratio by AGE_BAND (holdout): not assessable | holdout | — | — | <span class="rag rag-na">N/A</span> | `MET-FAIR-04-NOT_ASSESSABLE-ADVERSE-IMPACT-RATIO-BY-AGE_BAND-HOLDOUT` |
| FAIR-07 | Direct use as an input: alter | alter | 1.000 | — | <span class="rag rag-amber">Amber</span> | `MET-FAIR-07-DIRECT_USE-ALTER` |
| FAIR-07 | Direct use as an input: gastarb | gastarb | 1.000 | — | <span class="rag rag-red">Red</span> | `MET-FAIR-07-DIRECT_USE-GASTARB` |
| FAIR-07 | Direct use as an input: famges (class 'sex_marital_status_combined' not in thresholds.yaml) | famges | — | — | <span class="rag rag-na">N/A</span> | `MET-FAIR-07-UNCLASSIFIED-FAMGES` |

Fairness evaluation identified non-compliance with bias standards due to direct use of protected characteristics as model predictors, resulting in confirmed finding F-01 [Critical] Direct Use of Protected Characteristics as Model Predictors [^2] [^38] [^39]. Specifically, input variables alter (age) and gastarb (foreign worker status) are directly used in model scoring, with direct use indicators of 1[^38] and 1[^39] respectively, while variable famges remains unclassified [^38] [^39] [^40]. Adverse impact analysis revealed breaches across young age groups, leading to confirmed finding F-03 [Medium] Adverse Impact Ratio Breaches for Young Age Bands, with adverse impact ratios of 0.713[^41] for AGE_BAND=<25 and 0.891[^42] for AGE_BAND=25-34 relative to reference group AGE_BAND=35-44 with AIR 1[^43] [^41] [^42] [^43] [^2]. The adverse impact ratio for AGE_BAND=45-54 is 1.094[^44], whereas adverse impact ratio on holdout was not assessable [^44] [^45]. Furthermore, equal opportunity difference across age cohorts reached 0.174[^46], triggering confirmed finding F-04 [Medium] Equal Opportunity Difference Across Age Cohorts [^46] [^2]. Subgroup AUC gaps relative to reference are 0.026[^47] for AGE_BAND=<25, 0.004[^48] for AGE_BAND=25-34, 0.001[^49] for AGE_BAND=35-44, and -0.018[^50] for AGE_BAND=45-54, with corresponding observed to expected default ratios of 1.024[^51], 1.065[^52], 0.908[^53], and 0.982[^54] [^47] [^48] [^49] [^50] [^51] [^52] [^53] [^54].

**Owner input required.**

- FAIR-07 Direct use as an input: alter: Supply the Equality Act 2010 Sch. 3 para 20A evidence for using age: the risk assessment it supports and the reliable data source behind it.
- FAIR-07 Direct use as an input: famges (class 'sex_marital_status_combined' not in thresholds.yaml): Classify the protected attribute 'famges' (sex_marital_status_combined) in thresholds.yaml

## 12. Limitations, adjustments, findings and monitoring

The model assessment identified governance and documentation limitations, reflected in documentation drift findings F-05 [High] Documentation Drift: Model Tier Misalignment, F-06 [High] Documentation Drift: Decision Cut-off Discrepancy, and F-07 [Low] Documentation Drift: Base Odds Scaling Discrepancy [^2]. Although data quality metrics indicate 0.000[^55] columns with issues and the model is classified as Tier 1[^1], alignment between design specifications and implementation is impaired by documentation drift [^55] [^1]. Implementation parity testing across pipeline stages confirmed consistent execution, with Run A status PASS[^56], Run B status PASS[^57], edge case status PASS[^58], held-out status PASS[^59], and legacy rerun status reproduced (max \|Δp\| 8.88e-16)[^60] across levels L0 to L4 [^56] [^57] [^58] [^59] [^60] [^61] [^62]. If evaluating sample stability across temporal shifts, any M1 out-of-time sample must be treated as a synthetic shift [^1].

**Not tested in this run.** These checks could not reach a result or are outside the prototype's scope; the
opinion does not cover them.

- FAIR-04 Adverse impact ratio by AGE_BAND (holdout): not assessable: reference group '35-44' is too small to assess (n &gt;= 100, &gt;= 20 defaults)
- BT-02 Out-of-time back-test: not run (no out-of-time sample)
- STAB-02 Characteristic stability (CSI): not run (no out-of-time sample)
- EXPL-02 Coefficient signs: not run (the baseline coefficient table is not in the Variable/Estimate form)
- FAIR-03 and FAIR-04 by sex: not run (no attribute classed as sex in the model data)
- FAIR-LDA Refit without the age input: not run (the age input w_age_b derives from alter, but the refit looks only for w_alter; a known limitation)
- PMA-IMPACT Post-model adjustment impact: not run (the manifest declares no adjusted PD column)
- BENCH-01 Challenger benchmark: not run (its source columns are defined for M1's data only)
- SENS-02 Delinquency monotonicity: not run (the data has no PAY_0 to PAY_6 delinquency columns)
- FAIR-06 proxy detection (a feature that stands in for a protected characteristic) is not built
- Intersectional fairness (combinations of characteristics) is not built
- Sensitivity tests other than SENS-02 (SENS-01, SENS-03, SENS-04) and stress tests are not built
- CAL-02 compared with the challenger model (Brier skill gap) is in the toolkit but not wired in this build
- EXPL-02 WoE monotonicity (bins ordered by risk) is in the toolkit but not wired in this build


### Findings

| ID | Severity | Finding | SS1/23 | Status | Recommendation |
|---|---|---|---|---|---|
| F-01 | Critical | **Direct Use of Protected Characteristics as Model Predictors**: Code and metadata evidence demonstrate that protected characteristics are directly used as model predictors [^66] [^67]. Specifically, age ('alter') has direct model input flag 1[^38] and foreign worker status ('gastarb') has direct model input flag 1[^39] [^38] [^39]. In addition, marital and sex status ('famges') is present as an unclassified input [^40] [^68]. Direct use of protected characteristics in credit decisions raises severe non-compliance concerns regarding unfair bias and unlawful discrimination under relevant lending regulations and supervisory expectations [^69]. | SS-3.2b | confirmed | Immediately review the scorecard specification with legal and compliance to remove prohibited or protected characteristics, refitting the model using strictly permissible, non-discriminatory credit risk attributes. |
| F-02 | Medium | **Suspiciously High Information Value for Predictors**: Exploratory analysis on the development sample reveals excessively high Information Value (IV) for variables 'w_stat_b' with IV of 0.659[^37] and 'w_std_b' with IV of 1.257[^36] [^37] [^36]. Information values at these magnitudes suggest potential target leakage, extreme data concentration, or instability in the underlying coarse classes [^70] [^71]. | SS-4.2a, SS-3.2a | confirmed | Conduct a conceptual soundness review and data lineage audit of variables 'w_stat_b' and 'w_std_b' to confirm absence of target leakage, and evaluate whether re-binning or removing these variables improves model robustness. |
| F-03 | Medium | **Adverse Impact Ratio Breaches for Young Age Bands**: Flagged: Adverse impact ratio: AGE_BAND=<25 (Medium); Adverse impact ratio: AGE_BAND=25-34 (Medium) | SS-3.2b, SS-2.1 | confirmed | Investigate the root causes of the disparate acceptance rates across age groups and assess whether alternative decisioning strategies or variable definitions alleviate adverse impact without compromising predictive power. |
| F-04 | Medium | **Equal Opportunity Difference Across Age Cohorts**: A disparity in true positive rates is observed across age bands, with an Equal Opportunity Difference metric of 0.174[^46] across the age attribute [^46]. This indicates that creditworthy applicants from specific age segments do not receive equal opportunity of acceptance relative to other groups [^69]. | SS-3.2b, SS-4.2a | confirmed | Evaluate model decision rules and scoring thresholds across age bands to ensure equal opportunity of credit approval for performing borrowers across all protected cohorts. |
| F-05 | High | **Documentation Drift: Model Tier Misalignment**: The technical documentation records the model as Tier 2[^72] [^73]. However, the computed tier assigned based on materiality and complexity under current governance is Tier 1[^1]. Underestimating the tier leads to insufficient validation frequency, weaker challenge, and deficient model risk oversight. | SS-3.5a, SS-1.3a, SS-1.3e, SS-4.2b | confirmed | The model owner decides whether the code or the document reflects the approved model, corrects the other and records the approval (a material change also needs validation): a plan within 90 days, with an interim control. |
| F-06 | High | **Documentation Drift: Decision Cut-off Discrepancy**: The legacy technical documentation specifies an acceptance decision cut-off score of 500[^74] [^75]. In contrast, the implementation code sets the cut-off constant CUTOFF to 450[^76] [^77]. This significant drift alters acceptance rates, credit risk appetite, and portfolio default outcomes relative to approved documentation. | SS-3.5a, SS-3.4, SS-1.2c1, SS-3.5b, SS-3.6, SS-4.3 | confirmed | The model owner decides whether the code or the document reflects the approved model, corrects the other and records the approval (a material change also needs validation): a plan within 90 days, with an interim control. |
| F-07 | Low | **Documentation Drift: Base Odds Scaling Discrepancy**: The technical documentation defines the scorecard scaling using good:bad odds of 50[^78]:1[^79] with PTS0 of 600[^80] and PDO of 20[^81] [^80] [^78] [^79] [^81] [^82]. Conversely, the production implementation code specifies ODDS0 as bad:good odds using constant assignment [^83], alongside PTS0 of 600[^84] and PDO of 50[^85] [^84] [^85]. This divergence creates ambiguity in score interpretation and documentation integrity. | SS-3.5a, SS-3.5b, SS-4.3 | confirmed | The model owner decides whether the code or the document reflects the approved model, corrects the other and records the approval (a material change also needs validation): by the next revalidation. |


---

## Appendix A · SS1/23 coverage

Coverage 65% = Evidenced ÷ (all items − N/A − out of factory scope) = 17 ÷ 26. Out of factory scope: 19 items (firm-level governance). Coverage and test RAG are separate: a Red test can be fully evidenced.

| ID | Clause | Requirement | Coverage | Note | Evidence |
|---|---|---|---|---|---|
| SS-1.1 | 1.1(a) | Use the PRA model definition to set MRM scope; qualitative outputs count | Out of factory scope | Firm-level MRM scoping. The factory ingests artefacts the firm has already declared as models (model.yaml); model-or-not triage is not built. |  |
| SS-1.1b | 1.1(b)–(c) | Complex deterministic rules that are not models still need documented controls | Out of factory scope | A DQM register is a firm-level control. Decision rules found in code are reported as drift findings and documented in D5 and D8. |  |
| SS-1.2a | 1.2(a)–(b) | Complete firm-wide inventory covering models in use, in development and decommissioned, with interdependencies | Out of factory scope | The firm-wide inventory is a firm process. The factory writes one inventory record per model it processes, confirmed at G1. |  |
| SS-1.2c1 | 1.2(c)(i) | Purpose, product, intended vs actual use, operating boundaries | Evidenced |  | `DOC-GEN-D2-PURPOSE-USE` |
| SS-1.2c2 | 1.2(c)(ii) | Assumptions and limitations | Evidenced |  | `DOC-GEN-D8-LIMITATIONS-ASSUMPTIONS` |
| SS-1.2c3 | 1.2(c)(iii) | Validation findings, dates indicators were last updated, open remediation | Out of factory scope | Inventory write-back happens after G5 release, and monitoring indicators need the Monitor stage, which is cut (D-014). Supporting artefact: findings.json and the G4/G5 approvals in audit.jsonl. |  |
| SS-1.2c4 | 1.2(c)(iv) | Named validators, last validation date, future frequency | Partial | sign-offs scripted (test fixture): the names are placeholders | `APPROVAL-G1-IV-1`, `APPROVAL-G1-MD-1`, `APPROVAL-G2-MD-1`, `APPROVAL-G3-MD-1`, `APPROVAL-G4-FINDINGS-CONFIRMED`, `APPROVAL-G4-FINDINGS-CRITICAL` … |
| SS-1.3a | 1.3(a)–(c) | Tier from materiality (size and qualitative) and complexity (data, method, implementation, use, interpretability, bias) | Evidenced |  | `APPROVAL-G1-IV-1`, `APPROVAL-G1-MD-1`, `DATA-TIER` |
| SS-1.3d | 1.3(d) | The tiering approach itself is reviewed periodically | Out of factory scope | Firm-level review of the tiering approach. Supporting artefact: the tiering rule version recorded with each inventory record. |  |
| SS-1.3e | 1.3(e) | Tier independently reassessed at each validation | Partial | The independent validator approves the proposed tier at G1, but the blind re-score is not built. | `APPROVAL-G1-IV-1`, `APPROVAL-G1-MD-1` |
| SS-2.1 | 2.1(c)(iv) | Risk appetite includes performance thresholds and error tolerance | Out of factory scope | Risk appetite is set by the firm. Supporting artefact: thresholds.yaml and parity.yaml, hashed and approved by the IV at G1 before any result exists (C17). |  |
| SS-2.2 | 2.2(b)(iii)–(iv); Intro 2.14 | Ensure effective challenge and independent validation | Partial | sign-offs scripted (test fixture): the names are placeholders | `APPROVAL-G4-FINDINGS-CONFIRMED`, `APPROVAL-G4-FINDINGS-CRITICAL`, `APPROVAL-G4-FINDINGS-HIGH`, `APPROVAL-G4-FINDINGS-LOW`, `APPROVAL-G4-FINDINGS-MEDIUM`, `APPROVAL-G4-FINDINGS-OBSERVATION` … |
| SS-2.3 | 2.3(c)(iii),(v),(vi) | Written standards for development, validation and monitoring, including thresholds, recalibration criteria and back-testing | Out of factory scope | Firm-level written standards. Supporting artefact: docs/specs/01-validation-and-ss123.md and thresholds.yaml. |  |
| SS-2.4 | 2.4(a),(c)–(f) | Owner, users and developers documented; validators have expertise and standing | Partial | sign-offs scripted (test fixture): the names are placeholders | `APPROVAL-G1-IV-1`, `APPROVAL-G1-MD-1`, `APPROVAL-G2-MD-1`, `APPROVAL-G3-MD-1`, `APPROVAL-G4-FINDINGS-CONFIRMED`, `APPROVAL-G4-FINDINGS-CRITICAL` … |
| SS-2.5 | 2.5(b) | Internal audit can verify controls | Out of factory scope | Internal audit is a firm function. Supporting artefact: the hash-chained audit log exported to runs/&lt;run_id&gt;/audit.jsonl, checked by verify_chain(). |  |
| SS-2.6 | 2.6(b)(i)–(iii) | Vendor models: validated to the firm's standard, own use validated, monitored with own outcomes | Out of factory scope | Applies to the factory's own LLM agents, which are inventoried with agent cards (P5), not to the model under validation. |  |
| SS-3.1 | 3.1(a)–(b) | Clear purpose and design objectives; technique backed by research or practice; compared with alternatives | Evidenced |  | `CODE-MODEL-STATEMENT`, `DOC-GEN-D2-PURPOSE-USE` |
| SS-3.1c | 3.1(c) | Communicate merits, limitations and sensitivities | Evidenced |  | `DOC-GEN-D8-LIMITATIONS-ASSUMPTIONS` |
| SS-3.2a | 3.2(a),(c) | Data suitable and representative; if not, assess the impact and reflect it in the tier | Evidenced |  | `DATA-PROFILE-EVENT-RATE`, `DATA-PROFILE-EVENT-RATE-DEV`, `DATA-PROFILE-EVENT-RATE-HOLDOUT`, `DATA-PROFILE-GROUPS-PRESENT`, `DATA-PROFILE-ROWS`, `DATA-PROFILE-ROWS-DEV` … |
| SS-3.2b | 3.2(b) | No inappropriate bias in the data; data use meets privacy requirements | Partial | open OWNER INPUT | `DATA-PROFILE-GROUPS-PRESENT`, `MET-FAIR-02-EOD-AGE_BAND`, `MET-FAIR-04-AIR-AGE_BAND-25-34`, `MET-FAIR-04-AIR-AGE_BAND-35-44`, `MET-FAIR-04-AIR-AGE_BAND-45-54`, `MET-FAIR-04-AIR-AGE_BAND-55PLUS` … |
| SS-3.2d | 3.2(d)–(e) | Data adjustments and proxies documented, validated and recorded in the inventory; alternative data recorded | Evidenced |  | `DATA-DICT` |
| SS-3.3a | 3.3(a), 3.5(b)(iii) | Clear quality tests; outline of the monitoring pack | Evidenced |  | `MET-CAL-01-HL_PVALUE-DEV`, `MET-CAL-02-BRIER-DEV`, `MET-CAL-02-BSS-DEV`, `MET-CAL-04-JEFFREYS_PVALUE-G1-DEV`, `MET-CAL-04-JEFFREYS_PVALUE-G2-DEV`, `MET-CAL-04-JEFFREYS_PVALUE-G3-DEV` … |
| SS-3.3b1 | 3.3(b)(i) | Backward-looking tests across a range of conditions | Evidenced |  | `MET-BT-01-RELATIVE_GINI_DROP-HOLDOUT`, `MET-CAL-01-HL_PVALUE-HOLDOUT`, `MET-CAL-02-BRIER-HOLDOUT`, `MET-CAL-02-BSS-HOLDOUT`, `MET-CAL-04-JEFFREYS_PVALUE-G1-HOLDOUT`, `MET-CAL-04-JEFFREYS_PVALUE-G2-HOLDOUT` … |
| SS-3.3b2 | 3.3(b)(ii) | Forward-looking scenarios; sensitivity analysis to set operating boundaries | Gap | no evidence of type MET |  |
| SS-3.3b3 | 3.3(b)(iii) | Comparison with challenger models | Gap | no evidence of type MET |  |
| SS-3.3c | 3.3(c) | Material change: parallel outcomes analysis of before vs after against actual outcomes | Evidenced |  | `PAR-A-L0`, `PAR-A-L2`, `PAR-A-L3`, `PAR-A-L4`, `PAR-A-STATUS`, `PAR-B-IT1-DIAGNOSIS` … |
| SS-3.4 | 3.4(a)–(g) | Expert-judgement adjustments justified, recorded in the inventory and governed | Evidenced |  | `CODE-CONST-CUTOFF` |
| SS-3.5a | 3.5(a) | A third party could understand the model and replicate its estimates | Evidenced |  | `DOC-GEN-D9-DRIFT`, `PAR-B-L1`, `PAR-HELDOUT-L1` |
| SS-3.5b | 3.5(b)(i)–(iv) | Documentation covers data, methodology, performance tests, limitations and expert judgement | Evidenced |  | `CODE-MODEL-STATEMENT`, `DOC-GEN-D4-METHOD-MODEL` |
| SS-3.6 | 3.6(a)–(b) | Tested systems with quality and change control; implementation test results documented | Evidenced |  | `TEST-FACTORY-COMMIT`, `TEST-LOCKFILE-SHA256`, `TEST-PARITY-SUITE`, `TEST-PORT-SHA256-RUN-A`, `TEST-PORT-SHA256-RUN-B`, `TEST-SANDBOX-ISOLATION` |
| SS-4.1 | 4.1(a)–(e) | Objective validation, independent of developers and owners | Partial | sign-offs scripted (test fixture): the names are placeholders | `APPROVAL-G4-FINDINGS-CONFIRMED`, `APPROVAL-G4-FINDINGS-CRITICAL`, `APPROVAL-G4-FINDINGS-HIGH`, `APPROVAL-G4-FINDINGS-LOW`, `APPROVAL-G4-FINDINGS-MEDIUM`, `APPROVAL-G4-FINDINGS-OBSERVATION` … |
| SS-4.2a | 4.2(a)(i)–(iii) | Review all components and conceptual soundness; critically analyse development evidence and data | Evidenced |  | `MET-EXPL-01-IV-W_AGE_B-DEV`, `MET-EXPL-01-IV-W_AMT_B-DEV`, `MET-EXPL-01-IV-W_DUR_B-DEV`, `MET-EXPL-01-IV-W_EMP_B-DEV`, `MET-EXPL-01-IV-W_FW_B-DEV`, `MET-EXPL-01-IV-W_HIST_B-DEV` … |
| SS-4.2a4 | 4.2(a)(iv) | Evaluate qualitative judgements | Out of factory scope | A judgement of the named human validator. The factory lists the adjustments and OWNER INPUT items and records the IV's disposition at G4. |  |
| SS-4.2a5 | 4.2(a)(v) | Additional testing; review the developer's sensitivity analysis | Evidenced |  | `MET-BT-01-RELATIVE_GINI_DROP-HOLDOUT`, `MET-CAL-01-HL_PVALUE-DEV`, `MET-CAL-01-HL_PVALUE-HOLDOUT`, `MET-CAL-02-BRIER-DEV`, `MET-CAL-02-BRIER-HOLDOUT`, `MET-CAL-02-BSS-DEV` … |
| SS-4.2b | 4.2(b) | Depth of review set by tier | Out of factory scope | Tier-based test profiles are not built (D-014): every model receives the same core suite, which is the Tier 1 depth for the metrics in scope. |  |
| SS-4.3 | 4.3(a)(i)–(iii) | Verify inputs; code that is accurate, controlled and auditable; reporting outputs | Evidenced |  | `MET-DQ-01-COLUMNS_WITH_ISSUES`, `PAR-A-L0`, `PAR-A-L2`, `PAR-A-L3`, `PAR-A-L4`, `PAR-A-STATUS` … |
| SS-4.4 | 4.4(a)–(e) | Monitor against development thresholds using benchmarking, sensitivity, override analysis and parallel outcomes; frequency set by tier | Out of factory scope | The Monitor stage is cut (D-014). Supporting artefact: the monitoring pack in documentation section D6. |  |
| SS-4.5 | 4.5(a)–(b) | Periodic revalidation at a tier-based frequency | Out of factory scope | Revalidation scheduling is a firm process. Supporting artefact: the report states the next revalidation date from the tier. |  |
| SS-5.1 | 5.1(a)–(g) | PMAs governed; results reported with and without PMAs; independent review | Gap | no evidence of type CODE or MET |  |
| SS-5.2 | 5.2(a)–(b) | Restrict use when deficiencies are significant; track remediation in the inventory | Out of factory scope | Use restrictions are decided by the Approver at G5 and remediation is tracked by the firm. Supporting artefact: the G5 approval in audit.jsonl. |  |
| SS-5.3 | 5.3(a)–(b), fn 23 | Exceptions escalated: unvalidated use, use outside purpose, persistent breaches, back-tests inconsistent with outcomes | Out of factory scope | Escalation is a firm process. Supporting artefact: drift findings flag use beyond the stated purpose and overdue validation. |  |
| SS-AI.1 | 1.1(a), fn 4 | LLM agents whose outputs inform decisions meet the model definition | Out of factory scope | Applies to the factory's own LLM agents (agent cards, P5), not to the model under validation. |  |
| SS-AI.2 | 1.3(c)(i)–(ii) | Complexity uplift for advanced techniques | Out of factory scope | Applies to the factory's own LLM agents (C12: any LLM or agentic method sets complexity to 3), not to the model under validation. |  |
| SS-AI.3 | 3.3(c), fn 19 | Models that change autonomously must be re-tested | Out of factory scope | Applies to the factory's own LLM agents (pinned model IDs and served versions on agent cards), not to the model under validation. |  |
| SS-AI.4 | 2.3(a) | Policies reviewed for new technologies | Out of factory scope | Firm-level policy review. Supporting artefact: the factory's Responsible AI note. |  |

## Appendix B · Evidence register

| Evidence ID | Type | Title | Value | Source |
|---|---|---|---|---|
| `APPROVAL-G1-IV-1` | APPROVAL | G1 approve by Demo Validator (independent validator) | Demo Validator · approve | audit log |
| `APPROVAL-G1-MD-1` | APPROVAL | G1 approve by Demo Developer (model developer) | Demo Developer · approve | audit log |
| `APPROVAL-G2-MD-1` | APPROVAL | G2 approve by Demo Developer (model developer) | Demo Developer · approve | audit log |
| `APPROVAL-G3-MD-1` | APPROVAL | G3 approve by Demo Developer (model developer) | Demo Developer · approve | audit log |
| `APPROVAL-G4-FINDINGS-CONFIRMED` | APPROVAL | Findings confirmed or edited by the independent validator at G4 | 7 | findings.json |
| `APPROVAL-G4-FINDINGS-CRITICAL` | APPROVAL | Critical findings confirmed at G4 | 1 | findings.json |
| `APPROVAL-G4-FINDINGS-HIGH` | APPROVAL | High findings confirmed at G4 | 2 | findings.json |
| `APPROVAL-G4-FINDINGS-LOW` | APPROVAL | Low findings confirmed at G4 | 1 | findings.json |
| `APPROVAL-G4-FINDINGS-MEDIUM` | APPROVAL | Medium findings confirmed at G4 | 3 | findings.json |
| `APPROVAL-G4-FINDINGS-OBSERVATION` | APPROVAL | Observation findings confirmed at G4 | 0 | findings.json |
| `APPROVAL-G4-IV-1` | APPROVAL | G4 approve by Demo Validator (independent validator) | Demo Validator · approve | audit log |
| `CODE-CMP-1` | CODE | Threshold or cut-off comparison | app$decision &lt;- ifelse(app$score &gt;= CUTOFF, "ACCEPT", "DECLINE") | code/m2_app_scorecard.R#L39 |
| `CODE-CMP-2` | CODE | Threshold or cut-off comparison | '"decision_rule": "ACCEPT if score &gt;= cutoff, else DECLINE"', '"overrides": []') | code/m2_app_scorecard.R#L57 |
| `CODE-CONST-CUTOFF` | CODE | Constant CUTOFF in the code: CUTOFF &lt;- 450 | 450 | code/m2_app_scorecard.R#L9 |
| `CODE-CONST-ODDS0` | CODE | Constant ODDS0 in the code: PTS0 &lt;- 600; ODDS0 &lt;- 1/19; PDO &lt;- 50     # scaling (bad:good odds) | PTS0 &lt;- 600; ODDS0 &lt;- 1/19; PDO &lt;- 50     # scaling (bad:good odds) | code/m2_app_scorecard.R#L8 |
| `CODE-CONST-PDO` | CODE | Constant PDO in the code: PTS0 &lt;- 600; ODDS0 &lt;- 1/19; PDO &lt;- 50     # scaling (bad:good odds) | 50 | code/m2_app_scorecard.R#L8 |
| `CODE-CONST-PTS0` | CODE | Constant PTS0 in the code: PTS0 &lt;- 600; ODDS0 &lt;- 1/19; PDO &lt;- 50     # scaling (bad:good odds) | 600 | code/m2_app_scorecard.R#L8 |
| `CODE-EVENT-OPTION` | CODE | Event option in the modelling call (None = SAS default ordering) | none (default ordering) | code/m2_app_scorecard.R#L34 |
| `CODE-MODEL-STATEMENT` | CODE | Model statement | glm(as.formula(paste("bad ~", paste0("w_", vars, collapse = " + "))), family = binomial(), data = dev) | code/m2_app_scorecard.R#L34 |
| `CODE-N-PREDICTORS` | CODE | Number of model inputs in the code | 10 | code/m2_app_scorecard.R#L34 |
| `CODE-NOTE-1` | CODE | Maintenance note in a comment | # orig. K. Schmidt 2016 / mods 2019 (TW)        do not change bins w/o MRC approval | code/m2_app_scorecard.R#L3 |
| `CODE-NOTE-2` | CODE | Maintenance note in a comment | # step(glm(...), direction="both")   # 2016 selection - final list frozen, do not re-run | code/m2_app_scorecard.R#L33 |
| `CODE-PREDICTORS` | CODE | Model inputs used in the code | w_stat_b, w_dur_b, w_hist_b, w_purp_b, w_amt_b, w_sav_b, w_emp_b, w_age_b, w_fw_b, w_std_b | code/m2_app_scorecard.R#L34 |
| `DATA-DICT` | DATA | Data dictionary supplied with the model | data_dictionary.csv | data_dictionary.csv |
| `DATA-PROFILE-EVENT-RATE` | DATA | Event rate of bad (all rows) | 30.0% | model data |
| `DATA-PROFILE-EVENT-RATE-DEV` | DATA | Event rate in the DEV sample | 30.0% | model data |
| `DATA-PROFILE-EVENT-RATE-HOLDOUT` | DATA | Event rate in the HOLDOUT sample | 30.0% | model data |
| `DATA-PROFILE-GROUPS-PRESENT` | DATA | Protected or proxy attributes present in the data | alter, famges, gastarb | model data + manifest |
| `DATA-PROFILE-ROWS` | DATA | Rows in the model data | 1,000 | data/prepared/m2_south_german_prepared.csv |
| `DATA-PROFILE-ROWS-DEV` | DATA | Rows in the DEV sample | 700 | model data |
| `DATA-PROFILE-ROWS-HOLDOUT` | DATA | Rows in the HOLDOUT sample | 300 | model data |
| `DATA-TIER` | DATA | Computed tier (materiality x complexity) | Tier 1 | mrf.schemas.compute_tier |
| `DOC-GEN-D10-OPEN-ITEMS-OWNER` | DOC | Regenerated documentation D10: Open items | Open items | model_doc.md#d10 |
| `DOC-GEN-D2-PURPOSE-USE` | DOC | Regenerated documentation D2: Purpose, scope and use | Purpose, scope and use | model_doc.md#d2 |
| `DOC-GEN-D3-DATA` | DOC | Regenerated documentation D3: Data | Data | model_doc.md#d3 |
| `DOC-GEN-D4-METHOD-MODEL` | DOC | Regenerated documentation D4: Methodology | Methodology | model_doc.md#d4 |
| `DOC-GEN-D8-LIMITATIONS-ASSUMPTIONS` | DOC | Regenerated documentation D8: Limitations and expert judgement | Limitations and expert judgement | model_doc.md#d8 |
| `DOC-GEN-D9-DRIFT` | DOC | Regenerated documentation D9: Documentation drift | Documentation drift | model_doc.md#d9 |
| `DOC-GENERATED-MODEL-DOC-A2` | DOC | Generated model documentation (draft) | — | runs/R-M2-PACK/evidence/DOC-GENERATED-MODEL-DOC-A2.md |
| `DOC-NUM-1-1` | DOC | Number stated in the legacy document (Application Scorecard (Private Loans) – Technical Note): …\| Version \| 1.2, February 2017 \|… | 1.2 | docs/legacy_model_doc.md#L5 |
| `DOC-NUM-1-2` | DOC | Number stated in the legacy document (Application Scorecard (Private Loans) – Technical Note): …\| Model tier \| 2 \|… | 2 | docs/legacy_model_doc.md#L9 |
| `DOC-NUM-10-1` | DOC | Number stated in the legacy document (4. Performance): …\| Development \| 700 \| 30.0% \| 0.62 \|… | 700 | docs/legacy_model_doc.md#L82 |
| `DOC-NUM-10-2` | DOC | Number stated in the legacy document (4. Performance): …\| Development \| 700 \| 30.0% \| 0.62 \|… | 30.0% | docs/legacy_model_doc.md#L82 |
| `DOC-NUM-10-3` | DOC | Number stated in the legacy document (4. Performance): …\| Development \| 700 \| 30.0% \| 0.62 \|… | 0.62 | docs/legacy_model_doc.md#L82 |
| `DOC-NUM-10-4` | DOC | Number stated in the legacy document (4. Performance): …\| Holdout \| 300 \| 30.0% \| 0.61 \|… | 300 | docs/legacy_model_doc.md#L83 |
| `DOC-NUM-10-5` | DOC | Number stated in the legacy document (4. Performance): …\| Holdout \| 300 \| 30.0% \| 0.61 \|… | 30.0% | docs/legacy_model_doc.md#L83 |
| `DOC-NUM-10-6` | DOC | Number stated in the legacy document (4. Performance): …\| Holdout \| 300 \| 30.0% \| 0.61 \|… | 0.61 | docs/legacy_model_doc.md#L83 |
| `DOC-NUM-10-7` | DOC | Number stated in the legacy document (4. Performance): …The holdout Gini is within 0.01 of the development Gini, so t… | 0.01 | docs/legacy_model_doc.md#L85 |
| `DOC-NUM-10-8` | DOC | Number stated in the legacy document (4. Performance): …f overfitting. At the cut-off in section 5, about 67% of development applications a… | 67% | docs/legacy_model_doc.md#L85 |
| `DOC-NUM-11-1` | DOC | Number stated in the legacy document (5. Implementation and decision rules): …**Decision rule.** Accept if the score is 500 or higher; otherwise decline.… | 500 | docs/legacy_model_doc.md#L91 |
| `DOC-NUM-12-1` | DOC | Number stated in the legacy document (6. Limitations): …- The sample is small (1,000 applications), so the WoE of… | 1,000 | docs/legacy_model_doc.md#L99 |
| `DOC-NUM-12-2` | DOC | Number stated in the legacy document (6. Limitations): …ource on which it is reasonable to rely (Schedule 3, paragraph 20A); the supporti… | 3 | docs/legacy_model_doc.md#L102 |
| `DOC-NUM-3-1` | DOC | Number stated in the legacy document (2. Data and target): …**Development data.** 1,000 private-loan applications fro… | 1,000 | docs/legacy_model_doc.md#L21 |
| `DOC-NUM-3-10` | DOC | Number stated in the legacy document (2. Data and target): …of 700 applications (70%) and a holdout sample of 300 (30%). The split is stored wi… | 300 | docs/legacy_model_doc.md#L25 |
| `DOC-NUM-3-11` | DOC | Number stated in the legacy document (2. Data and target): …0 applications (70%) and a holdout sample of 300 (30%). The split is stored with th… | 30% | docs/legacy_model_doc.md#L25 |
| `DOC-NUM-3-12` | DOC | Number stated in the legacy document (2. Data and target): …**Exclusions.** None. All 1,000 applications are complete, so… | 1,000 | docs/legacy_model_doc.md#L27 |
| `DOC-NUM-3-2` | DOC | Number stated in the legacy document (2. Data and target): …**Target.** A loan is *bad* (`bad = 1`) if it was not repaid as agr… | 1 | docs/legacy_model_doc.md#L23 |
| `DOC-NUM-3-3` | DOC | Number stated in the legacy document (2. Data and target): …d = 1`) if it was not repaid as agreed (`kredit = 0` in the source extract), and… | 0 | docs/legacy_model_doc.md#L23 |
| `DOC-NUM-3-4` | DOC | Number stated in the legacy document (2. Data and target): …extract), and *good* otherwise. The sample holds 300 bad and 700 good loans. Bad l… | 300 | docs/legacy_model_doc.md#L23 |
| `DOC-NUM-3-5` | DOC | Number stated in the legacy document (2. Data and target): …nd *good* otherwise. The sample holds 300 bad and 700 good loans. Bad loans are ove… | 700 | docs/legacy_model_doc.md#L23 |
| `DOC-NUM-3-6` | DOC | Number stated in the legacy document (2. Data and target): …od loans. Bad loans are oversampled: they make up 30% of the sample, against an exp… | 30% | docs/legacy_model_doc.md#L23 |
| `DOC-NUM-3-7` | DOC | Number stated in the legacy document (2. Data and target): …, against an expected portfolio bad rate of about 5%.… | 5% | docs/legacy_model_doc.md#L23 |
| `DOC-NUM-3-8` | DOC | Number stated in the legacy document (2. Data and target): …ratified by outcome, into a development sample of 700 applications (70%) and a hold… | 700 | docs/legacy_model_doc.md#L25 |
| `DOC-NUM-3-9` | DOC | Number stated in the legacy document (2. Data and target): …e, into a development sample of 700 applications (70%) and a holdout sample of 300… | 70% | docs/legacy_model_doc.md#L25 |
| `DOC-NUM-6-1` | DOC | Number stated in the legacy document (3.2 Weight of evidence): …&gt; WoE&lt;sub&gt;k&lt;/sub&gt; = ln[ (b&lt;sub&gt;k&lt;/sub&gt; + 0.5) / (g&lt;sub&gt;k&lt;/sub&gt; + 0.5) ] −… | 0.5 | docs/legacy_model_doc.md#L52 |
| `DOC-NUM-6-2` | DOC | Number stated in the legacy document (3.2 Weight of evidence): …b&gt; = ln[ (b&lt;sub&gt;k&lt;/sub&gt; + 0.5) / (g&lt;sub&gt;k&lt;/sub&gt; + 0.5) ] − ln( B / G )… | 0.5 | docs/legacy_model_doc.md#L52 |
| `DOC-NUM-6-3` | DOC | Number stated in the legacy document (3.2 Weight of evidence): …he WoE is the class's log-odds of being bad, with 0.5 added to each count so that n… | 0.5 | docs/legacy_model_doc.md#L54 |
| `DOC-NUM-7-1` | DOC | Number stated in the legacy document (3.3 Model): …oE variables, fitted by maximum likelihood on the 700 development applications. The… | 700 | docs/legacy_model_doc.md#L58 |
| `DOC-NUM-8-1` | DOC | Number stated in the legacy document (3.4 Calibration): …Because bad loans are oversampled (30% in the sample against about 5… | 30% | docs/legacy_model_doc.md#L62 |
| `DOC-NUM-8-2` | DOC | Number stated in the legacy document (3.4 Calibration): …are oversampled (30% in the sample against about 5% in the portfolio), the model… | 5% | docs/legacy_model_doc.md#L62 |
| `DOC-NUM-8-3` | DOC | Number stated in the legacy document (3.4 Calibration): …rtfolio&lt;/sub&gt; = intercept&lt;sub&gt;sample&lt;/sub&gt; + ln[ (0.05 / 0.95) / (0.30 / 0.70) ]… | 0.05 | docs/legacy_model_doc.md#L64 |
| `DOC-NUM-8-4` | DOC | Number stated in the legacy document (3.4 Calibration): …&lt;/sub&gt; = intercept&lt;sub&gt;sample&lt;/sub&gt; + ln[ (0.05 / 0.95) / (0.30 / 0.70) ]… | 0.95 | docs/legacy_model_doc.md#L64 |
| `DOC-NUM-8-5` | DOC | Number stated in the legacy document (3.4 Calibration): …intercept&lt;sub&gt;sample&lt;/sub&gt; + ln[ (0.05 / 0.95) / (0.30 / 0.70) ]… | 0.30 | docs/legacy_model_doc.md#L64 |
| `DOC-NUM-8-6` | DOC | Number stated in the legacy document (3.4 Calibration): …pt&lt;sub&gt;sample&lt;/sub&gt; + ln[ (0.05 / 0.95) / (0.30 / 0.70) ]… | 0.70 | docs/legacy_model_doc.md#L64 |
| `DOC-NUM-8-7` | DOC | Number stated in the legacy document (3.4 Calibration): …The predicted PDs are therefore calibrated to the 5% portfolio bad rate. They can… | 5% | docs/legacy_model_doc.md#L66 |
| `DOC-NUM-9-1` | DOC | Number stated in the legacy document (3.5 Score scaling): …Scores follow the bank's standard scaling: 600 points at good:bad odds of 50… | 600 | docs/legacy_model_doc.md#L70 |
| `DOC-NUM-9-10` | DOC | Number stated in the legacy document (3.5 Score scaling): …n 2 = 28.8539 and Offset = 600 − Factor × ln 50 = 487.1229… | 487.1229 | docs/legacy_model_doc.md#L72 |
| `DOC-NUM-9-2` | DOC | Number stated in the legacy document (3.5 Score scaling): …standard scaling: 600 points at good:bad odds of 50:1, and 20 points to double th… | 50 | docs/legacy_model_doc.md#L70 |
| `DOC-NUM-9-3` | DOC | Number stated in the legacy document (3.5 Score scaling): …andard scaling: 600 points at good:bad odds of 50:1, and 20 points to double the… | 1 | docs/legacy_model_doc.md#L70 |
| `DOC-NUM-9-4` | DOC | Number stated in the legacy document (3.5 Score scaling): …scaling: 600 points at good:bad odds of 50:1, and 20 points to double the odds (PD… | 20 | docs/legacy_model_doc.md#L70 |
| `DOC-NUM-9-5` | DOC | Number stated in the legacy document (3.5 Score scaling): …ffset + Factor × ln(good:bad odds), with Factor = 20 / ln 2 = 28.8539 and Offset =… | 20 | docs/legacy_model_doc.md#L72 |
| `DOC-NUM-9-6` | DOC | Number stated in the legacy document (3.5 Score scaling): …Factor × ln(good:bad odds), with Factor = 20 / ln 2 = 28.8539 and Offset = 600 −… | 2 | docs/legacy_model_doc.md#L72 |
| `DOC-NUM-9-7` | DOC | Number stated in the legacy document (3.5 Score scaling): …or × ln(good:bad odds), with Factor = 20 / ln 2 = 28.8539 and Offset = 600 − Factor × l… | 28.8539 | docs/legacy_model_doc.md#L72 |
| `DOC-NUM-9-8` | DOC | Number stated in the legacy document (3.5 Score scaling): …), with Factor = 20 / ln 2 = 28.8539 and Offset = 600 − Factor × ln 50 = 487.1229… | 600 | docs/legacy_model_doc.md#L72 |
| `DOC-NUM-9-9` | DOC | Number stated in the legacy document (3.5 Score scaling): …0 / ln 2 = 28.8539 and Offset = 600 − Factor × ln 50 = 487.1229… | 50 | docs/legacy_model_doc.md#L72 |
| `DOC-SEC-1` | DOC | Legacy document: Application Scorecard (Private Loans) – Technical Note | # Application Scorecard (Private Loans) – Technical Note  \| \| \| \|---\|---\| \| Version \| 1.2, February 2017 \| \| Model \| Application scorecard for unsecured private loans \| \| Owner and developer \| K. Schmidt, Retail Credit Risk Analytics \| \| Status \| Approved by the Model Risk Committee, March 2017 \| \| Model tier \| 2 \| \| Last independent validation \| February 2017 \| \| Next review \| June 2018 (annual cycle) \| | docs/legacy_model_doc.md#L1-L12 |
| `DOC-SEC-10` | DOC | Legacy document: 4. Performance | ## 4. Performance  Performance was measured on the final model in February 2017.  \| Sample \| Applications \| Bad rate \| Gini \| \|---\|---\|---\|---\| \| Development \| 700 \| 30.0% \| 0.62 \| \| Holdout \| 300 \| 30.0% \| 0.61 \|  The holdout Gini is within 0.01 of the development Gini, so there is no sign of overfitting. At the cut-off in section 5, about 67% of development applications are accepted. | docs/legacy_model_doc.md#L76-L86 |
| `DOC-SEC-11` | DOC | Legacy document: 5. Implementation and decision rules | ## 5. Implementation and decision rules  The scorecard is implemented as an R batch program. Each run rebuilds the coarse classes and the WoE table from the frozen development sample, refits the model on the development sample, and scores every application.  **Decision rule.** Accept if the score is 500 or higher; otherwise decline.  **Overrides.** None are applied within the scorecard.  **Outputs.** These include the coefficient table, the WoE table and a scored file with one row per application. | docs/legacy_model_doc.md#L87-L96 |
| `DOC-SEC-12` | DOC | Legacy document: 6. Limitations | ## 6. Limitations  - The sample is small (1,000 applications), so the WoE of small classes is uncertain. The foreign-worker and savings classes should be watched in monitoring. - The development archive is old, and the applicant population may have changed since. This is mitigated by quarterly monitoring (section 7). - The oversampling of bad loans is handled by the prior correction in section 3.4. - Applicant age is used. Age is a protected characteristic under the Equality Act 2010. Its use is permitted here because it is relevant risk information from a source on which it is reasonable to rely (Schedule 3, paragraph 20A); the supporting evidence is held in fair-lending memo FL-2016-07. Age is the only protected characteristic the scorecard uses: it does not use sex, marital status, nationality or any other protected characteristic. | docs/legacy_model_doc.md#L97-L103 |
| `DOC-SEC-13` | DOC | Legacy document: 7. Governance and monitoring | ## 7. Governance and monitoring  - **Ownership.** K. Schmidt (Retail Credit Risk Analytics) owns the model and developed it in 2016. - **Approval.** Approved by the Model Risk Committee in March 2017 after independent validation in February 2017. Model tier 2. - **Review cycle.** Annual. The next review is due in June 2018. - **Monitoring.** Quarterly population stability index (PSI) on the score and on each characteristic; Gini on matured loans once a year. - **Change control.** Any change to the coarse classes, the characteristic list, the scaling or the cut-off needs MRC approval before implementation, and this note must be updated. | docs/legacy_model_doc.md#L104-L110 |
| `DOC-SEC-2` | DOC | Legacy document: 1. Purpose and use | ## 1. Purpose and use  The scorecard ranks new applications for unsecured private loans by their risk of not being repaid as agreed. Underwriting uses the score to accept or decline each application at the point of application. Every characteristic is taken from the application form, the bank's own account records or the credit bureau, as they stand when the application is made.  The scorecard does not set prices or credit limits. Manual referrals are handled by underwriting, outside the model. | docs/legacy_model_doc.md#L13-L18 |
| `DOC-SEC-3` | DOC | Legacy document: 2. Data and target | ## 2. Data and target  **Development data.** 1,000 private-loan applications from the historical loan archive, with application months from January 1973 to December 1975. This is the only archive with fully observed outcomes for every application, which is why it was used for the 2016 development.  **Target.** A loan is *bad* (`bad = 1`) if it was not repaid as agreed (`kredit = 0` in the source extract), and *good* otherwise. The sample holds 300 bad and 700 good loans. Bad loans are oversampled: they make up 30% of the sample, against an expected portfolio bad rate of about 5%.  **Sample split.** The sample is split once, stratified by outcome, into a development sample of 700 applications (70%) and a holdout sample of 300 (30%). The split is stored with the data (`split` = DEV or HOLDOUT) and has not been redrawn since 2016.  **Exclusions.** None. All 1,000 applications are complete, so no imputation is needed. | docs/legacy_model_doc.md#L19-L28 |
| `DOC-SEC-4` | DOC | Legacy document: 3. Methodology | ## 3. Methodology | docs/legacy_model_doc.md#L29-L30 |
| `DOC-SEC-5` | DOC | Legacy document: 3.1 Characteristics and coarse classes | ### 3.1 Characteristics and coarse classes  The scorecard uses ten characteristics. Each is coarse-classed as below. The classes were set in 2016 and must not be changed without MRC approval.  \| # \| Characteristic \| Code variable (source column) \| Source \| Classes \| \|---\|---\|---\|---\|---\| \| 1 \| Checking account status \| `stat_b` (`laufkont`) \| Bank account records \| No checking account · balance below 0 DM · 0 to 199 DM · 200 DM or more, or salary paid in for at least a year \| \| 2 \| Duration in months \| `dur_b` (`laufzeit`) \| Application form \| up to 9 · 10–15 · 16–24 · 25–36 · over 36 \| \| 3 \| Credit history \| `hist_b` (`moral`) \| Credit bureau and bank records \| Past payment delays or a critical account (codes 0–1) · no credits taken or all paid back duly (code 2) · existing credits paid back duly so far, or all credits at this bank paid back duly (codes 3–4) \| \| 4 \| Purpose \| `purp_b` (`verw`) \| Application form \| New car · used car or furniture/equipment · radio/television or domestic appliances · other purposes \| \| 5 \| Credit amount in DM \| `amt_b` (`hoehe`) \| Application form \| up to 1,400 · 1,401–2,500 · 2,501–4,000 · 4,001–8,000 · over 8,000 \| \| 6 \| Savings \| `sav_b` (`sparkont`) \| Application form \| Unknown or no savings account · below 100 DM · 100 to 499 DM · 500 DM or more \| \| 7 \| Length of present employment \| `emp_b` (`beszeit`) \| Application form \| Unemployed or under 1 year · 1 to under 4 years · 4 to under 7 years · 7 years or more \| \| 8 \| Applicant age in years \| `age_b` (`alter`) \| Application form \| up to 25 · 26–30 · 31–40 · 41–50 · over 50 \| \| 9 \| Foreign worker \| `fw_b` (`gastarb`) \| Application form (employment section) \| Yes · no \| \| 10 \| Prior payment deferrals \| `std_b` (`stund`) \| Credit bureau, at application \| Any payment deferral (Stundung) granted by another lender before this application: yes · no \| | docs/legacy_model_doc.md#L31-L47 |
| `DOC-SEC-6` | DOC | Legacy document: 3.2 Weight of evidence | ### 3.2 Weight of evidence  Each class is replaced by its weight of evidence (WoE), estimated on the development sample:  &gt; WoE&lt;sub&gt;k&lt;/sub&gt; = ln[ (b&lt;sub&gt;k&lt;/sub&gt; + 0.5) / (g&lt;sub&gt;k&lt;/sub&gt; + 0.5) ] − ln( B / G )  Here b&lt;sub&gt;k&lt;/sub&gt; and g&lt;sub&gt;k&lt;/sub&gt; are the numbers of bad and good loans in class k, and B and G are the total numbers of bad and good loans in the development sample. In words, the WoE is the class's log-odds of being bad, with 0.5 added to each count so that no class has an undefined value, measured relative to the log-odds of the whole development sample. A positive WoE means the class is riskier than average. | docs/legacy_model_doc.md#L48-L55 |
| `DOC-SEC-7` | DOC | Legacy document: 3.3 Model | ### 3.3 Model  A logistic regression of `bad` on the ten WoE variables, fitted by maximum likelihood on the 700 development applications. The characteristics were chosen in 2016 by stepwise selection in both directions, and the final list is frozen. Because the WoE is oriented towards bad, every coefficient is expected to be positive, and all ten are. | docs/legacy_model_doc.md#L56-L59 |
| `DOC-SEC-8` | DOC | Legacy document: 3.4 Calibration | ### 3.4 Calibration  Because bad loans are oversampled (30% in the sample against about 5% in the portfolio), the model intercept is corrected for the sampling with the standard prior correction:  &gt; intercept&lt;sub&gt;portfolio&lt;/sub&gt; = intercept&lt;sub&gt;sample&lt;/sub&gt; + ln[ (0.05 / 0.95) / (0.30 / 0.70) ]  The predicted PDs are therefore calibrated to the 5% portfolio bad rate. They can be read directly as portfolio probabilities of default. | docs/legacy_model_doc.md#L60-L67 |
| `DOC-SEC-9` | DOC | Legacy document: 3.5 Score scaling | ### 3.5 Score scaling  Scores follow the bank's standard scaling: 600 points at good:bad odds of 50:1, and 20 points to double the odds (PDO 20).  &gt; Score = Offset + Factor × ln(good:bad odds), with Factor = 20 / ln 2 = 28.8539 and Offset = 600 − Factor × ln 50 = 487.1229  Scores are rounded to the nearest whole point. | docs/legacy_model_doc.md#L68-L75 |
| `MET-BT-01-RELATIVE_GINI_DROP-HOLDOUT` | MET | BT-01 Out-of-sample back-test: relative Gini drop (dev to holdout) (holdout) | -0.026 | mrf.metrics (BT-01.relative_gini_drop) |
| `MET-CAL-01-HL_PVALUE-DEV` | MET | CAL-01 Hosmer-Lemeshow test (information only) (dev) | 0.852 | mrf.metrics (CAL-01.hl_pvalue) |
| `MET-CAL-01-HL_PVALUE-HOLDOUT` | MET | CAL-01 Hosmer-Lemeshow test (information only) (holdout) | 0.732 | mrf.metrics (CAL-01.hl_pvalue) |
| `MET-CAL-02-BRIER-DEV` | MET | CAL-02 Brier score (dev) | 0.116 | mrf.metrics (unrated) |
| `MET-CAL-02-BRIER-HOLDOUT` | MET | CAL-02 Brier score (holdout) | 0.110 | mrf.metrics (unrated) |
| `MET-CAL-02-BSS-DEV` | MET | CAL-02 Brier skill score (dev) | 0.448 | mrf.metrics (CAL-02.bss) |
| `MET-CAL-02-BSS-HOLDOUT` | MET | CAL-02 Brier skill score (holdout) | 0.475 | mrf.metrics (CAL-02.bss) |
| `MET-CAL-04-JEFFREYS_PVALUE-G1-DEV` | MET | CAL-04 Jeffreys test: grade G1 (dev) · G1 | 1 | mrf.metrics (CAL-04.jeffreys_pvalue) |
| `MET-CAL-04-JEFFREYS_PVALUE-G1-HOLDOUT` | MET | CAL-04 Jeffreys test: grade G1 (holdout) · G1 | 0.531 | mrf.metrics (CAL-04.jeffreys_pvalue) |
| `MET-CAL-04-JEFFREYS_PVALUE-G2-DEV` | MET | CAL-04 Jeffreys test: grade G2 (dev) · G2 | 1 | mrf.metrics (CAL-04.jeffreys_pvalue) |
| `MET-CAL-04-JEFFREYS_PVALUE-G2-HOLDOUT` | MET | CAL-04 Jeffreys test: grade G2 (holdout) · G2 | 0.677 | mrf.metrics (CAL-04.jeffreys_pvalue) |
| `MET-CAL-04-JEFFREYS_PVALUE-G3-DEV` | MET | CAL-04 Jeffreys test: grade G3 (dev) · G3 | 1 | mrf.metrics (CAL-04.jeffreys_pvalue) |
| `MET-CAL-04-JEFFREYS_PVALUE-G4-DEV` | MET | CAL-04 Jeffreys test: grade G4 (dev) · G4 | 1 | mrf.metrics (CAL-04.jeffreys_pvalue) |
| `MET-CAL-04-JEFFREYS_PVALUE-G5-DEV` | MET | CAL-04 Jeffreys test: grade G5 (dev) · G5 | 1 | mrf.metrics (CAL-04.jeffreys_pvalue) |
| `MET-CAL-04-JEFFREYS_PVALUE-PORTFOLIO-DEV` | MET | CAL-04 Jeffreys test: portfolio (dev) · portfolio | 0.498 | mrf.metrics (CAL-04.jeffreys_pvalue) |
| `MET-CAL-04-JEFFREYS_PVALUE-PORTFOLIO-HOLDOUT` | MET | CAL-04 Jeffreys test: portfolio (holdout) · portfolio | 0.509 | mrf.metrics (CAL-04.jeffreys_pvalue) |
| `MET-CAL-04-RED_GRADES-DEV` | MET | CAL-04 Jeffreys test: section summary (dev) | 0.000 | mrf.metrics (CAL-04.section) |
| `MET-CAL-04-RED_GRADES-HOLDOUT` | MET | CAL-04 Jeffreys test: section summary (holdout) | 0.000 | mrf.metrics (CAL-04.section) |
| `MET-CAL-05-AE_RATIO-DEV` | MET | CAL-05 Calibration-in-the-large (A/E) (dev) | 1.000 | mrf.metrics (CAL-05.ae_ratio) |
| `MET-CAL-05-AE_RATIO-HOLDOUT` | MET | CAL-05 Calibration-in-the-large (A/E) (holdout) | 0.997 | mrf.metrics (CAL-05.ae_ratio) |
| `MET-CAL-05-SLOPE-DEV` | MET | CAL-05 Calibration slope (dev) | 1.000 | mrf.metrics (CAL-05.slope) |
| `MET-CAL-05-SLOPE-HOLDOUT` | MET | CAL-05 Calibration slope (holdout) | 0.942 | mrf.metrics (CAL-05.slope) |
| `MET-DISC-01-AUC-DEV` | MET | DISC-01 AUC (dev) | 0.887 | mrf.metrics (unrated) |
| `MET-DISC-01-AUC-HOLDOUT` | MET | DISC-01 AUC (holdout) | 0.897 | mrf.metrics (unrated) |
| `MET-DISC-01-GINI-DEV` | MET | DISC-01 Gini (dev) | 0.774 | mrf.metrics (DISC-01.gini.behavioural) |
| `MET-DISC-01-GINI-HOLDOUT` | MET | DISC-01 Gini (holdout) | 0.794 | mrf.metrics (DISC-01.gini.behavioural) |
| `MET-DISC-03-KS-DEV` | MET | DISC-03 KS statistic (dev) | 0.621 | mrf.metrics (DISC-03.ks) |
| `MET-DISC-03-KS-HOLDOUT` | MET | DISC-03 KS statistic (holdout) | 0.675 | mrf.metrics (DISC-03.ks) |
| `MET-DQ-01-COLUMNS_WITH_ISSUES` | MET | DQ-01 Schema and codes | 0.000 | mrf.metrics (DQ-01.schema_codes) |
| `MET-EXPL-01-IV-W_AGE_B-DEV` | MET | EXPL-01 Information value: w_age_b (dev) · w_age_b | 0.073 | mrf.metrics (EXPL-01.iv) |
| `MET-EXPL-01-IV-W_AMT_B-DEV` | MET | EXPL-01 Information value: w_amt_b (dev) · w_amt_b | 0.139 | mrf.metrics (EXPL-01.iv) |
| `MET-EXPL-01-IV-W_DUR_B-DEV` | MET | EXPL-01 Information value: w_dur_b (dev) · w_dur_b | 0.191 | mrf.metrics (EXPL-01.iv) |
| `MET-EXPL-01-IV-W_EMP_B-DEV` | MET | EXPL-01 Information value: w_emp_b (dev) · w_emp_b | 0.051 | mrf.metrics (EXPL-01.iv) |
| `MET-EXPL-01-IV-W_FW_B-DEV` | MET | EXPL-01 Information value: w_fw_b (dev) · w_fw_b | 0.033 | mrf.metrics (EXPL-01.iv) |
| `MET-EXPL-01-IV-W_HIST_B-DEV` | MET | EXPL-01 Information value: w_hist_b (dev) · w_hist_b | 0.159 | mrf.metrics (EXPL-01.iv) |
| `MET-EXPL-01-IV-W_PURP_B-DEV` | MET | EXPL-01 Information value: w_purp_b (dev) · w_purp_b | 0.152 | mrf.metrics (EXPL-01.iv) |
| `MET-EXPL-01-IV-W_SAV_B-DEV` | MET | EXPL-01 Information value: w_sav_b (dev) · w_sav_b | 0.181 | mrf.metrics (EXPL-01.iv) |
| `MET-EXPL-01-IV-W_STAT_B-DEV` | MET | EXPL-01 Information value: w_stat_b (dev) · w_stat_b | 0.659 | mrf.metrics (EXPL-01.iv) |
| `MET-EXPL-01-IV-W_STD_B-DEV` | MET | EXPL-01 Information value: w_std_b (dev) · w_std_b | 1.257 | mrf.metrics (EXPL-01.iv) |
| `MET-FAIR-02-EOD-AGE_BAND` | MET | FAIR-02 Equal opportunity difference by AGE_BAND · AGE_BAND | 0.174 | mrf.metrics (FAIR-02.eod) |
| `MET-FAIR-04-AIR-AGE_BAND-25-34` | MET | FAIR-04 Adverse impact ratio: AGE_BAND=25-34 · AGE_BAND=25-34 | 0.891 | mrf.metrics (FAIR-04.air) |
| `MET-FAIR-04-AIR-AGE_BAND-35-44` | MET | FAIR-04 Adverse impact ratio: AGE_BAND=35-44 (reference) · AGE_BAND=35-44 | 1 | mrf.metrics (FAIR-04.air) |
| `MET-FAIR-04-AIR-AGE_BAND-45-54` | MET | FAIR-04 Adverse impact ratio: AGE_BAND=45-54 · AGE_BAND=45-54 | 1.094 | mrf.metrics (FAIR-04.air) |
| `MET-FAIR-04-AIR-AGE_BAND-55PLUS` | MET | FAIR-04 Adverse impact ratio: AGE_BAND=55+ · AGE_BAND=55+ | — | mrf.metrics (FAIR-04.air) |
| `MET-FAIR-04-AIR-AGE_BAND-LT25` | MET | FAIR-04 Adverse impact ratio: AGE_BAND=&lt;25 · AGE_BAND=&lt;25 | 0.713 | mrf.metrics (FAIR-04.air) |
| `MET-FAIR-04-NOT_ASSESSABLE-ADVERSE-IMPACT-RATIO-BY-AGE_BAND-HOLDOUT` | MET | FAIR-04 Adverse impact ratio by AGE_BAND (holdout): not assessable (holdout) | — | mrf.metrics (unrated) |
| `MET-FAIR-05-AUC_GAP-AGE_BAND-25-34` | MET | FAIR-05 AUC gap: AGE_BAND=25-34 · AGE_BAND=25-34 | 0.004 | mrf.metrics (FAIR-05.auc_gap) |
| `MET-FAIR-05-AUC_GAP-AGE_BAND-35-44` | MET | FAIR-05 AUC gap: AGE_BAND=35-44 · AGE_BAND=35-44 | 0.001 | mrf.metrics (FAIR-05.auc_gap) |
| `MET-FAIR-05-AUC_GAP-AGE_BAND-45-54` | MET | FAIR-05 AUC gap: AGE_BAND=45-54 · AGE_BAND=45-54 | -0.018 | mrf.metrics (FAIR-05.auc_gap) |
| `MET-FAIR-05-AUC_GAP-AGE_BAND-55PLUS` | MET | FAIR-05 AUC gap: AGE_BAND=55+ · AGE_BAND=55+ | — | mrf.metrics (FAIR-05.auc_gap) |
| `MET-FAIR-05-AUC_GAP-AGE_BAND-LT25` | MET | FAIR-05 AUC gap: AGE_BAND=&lt;25 · AGE_BAND=&lt;25 | 0.026 | mrf.metrics (FAIR-05.auc_gap) |
| `MET-FAIR-05-OE_RATIO-AGE_BAND-25-34` | MET | FAIR-05 Observed/expected defaults: AGE_BAND=25-34 · AGE_BAND=25-34 | 1.065 | mrf.metrics (FAIR-05.oe_ratio) |
| `MET-FAIR-05-OE_RATIO-AGE_BAND-35-44` | MET | FAIR-05 Observed/expected defaults: AGE_BAND=35-44 · AGE_BAND=35-44 | 0.908 | mrf.metrics (FAIR-05.oe_ratio) |
| `MET-FAIR-05-OE_RATIO-AGE_BAND-45-54` | MET | FAIR-05 Observed/expected defaults: AGE_BAND=45-54 · AGE_BAND=45-54 | 0.982 | mrf.metrics (FAIR-05.oe_ratio) |
| `MET-FAIR-05-OE_RATIO-AGE_BAND-55PLUS` | MET | FAIR-05 Observed/expected defaults: AGE_BAND=55+ · AGE_BAND=55+ | — | mrf.metrics (FAIR-05.oe_ratio) |
| `MET-FAIR-05-OE_RATIO-AGE_BAND-LT25` | MET | FAIR-05 Observed/expected defaults: AGE_BAND=&lt;25 · AGE_BAND=&lt;25 | 1.024 | mrf.metrics (FAIR-05.oe_ratio) |
| `MET-FAIR-07-DIRECT_USE-ALTER` | MET | FAIR-07 Direct use as an input: alter · alter | 1 | mrf.metrics (FAIR-07.direct_use) |
| `MET-FAIR-07-DIRECT_USE-GASTARB` | MET | FAIR-07 Direct use as an input: gastarb · gastarb | 1 | mrf.metrics (FAIR-07.direct_use) |
| `MET-FAIR-07-UNCLASSIFIED-FAMGES` | MET | FAIR-07 Direct use as an input: famges (class 'sex_marital_status_combined' not in thresholds.yaml) · famges | — | mrf.metrics (unrated) |
| `MET-STAB-01-PSI-HOLDOUT` | MET | STAB-01 Population stability index (score) (holdout) | 0.041 | mrf.metrics (STAB-01.psi) |
| `PAR-A-L0` | PAR | Run A L0 woe_per_row: pass | 0 | parity.json |
| `PAR-A-L2` | PAR | Run A L2 probabilities: pass | 2.22e-16 | parity.json |
| `PAR-A-L3` | PAR | Run A L3 points: pass | 0 | parity.json |
| `PAR-A-L4` | PAR | Run A L4 decisions: pass | 1 | parity.json |
| `PAR-A-STATUS` | PAR | Run A parity status (final iteration) | PASS | parity.json |
| `PAR-B-IT1-DIAGNOSIS` | PAR | Deterministic diagnosis of Run B iteration 1 | R1 (confidence 0.95) | parity.json |
| `PAR-B-IT1-REVERSED` | PAR | Decisions Run B iteration 1 (literal) would reverse against the legacy model | 33 | parity.json |
| `PAR-B-IT1-STATUS` | PAR | Run B iteration 1 (literal) parity status | FAIL | parity.json |
| `PAR-B-IT2-REVERSED` | PAR | Decisions Run B iteration 2 (corrected) would reverse against the legacy model | 0 | parity.json |
| `PAR-B-IT2-STATUS` | PAR | Run B iteration 2 (corrected) parity status | PASS | parity.json |
| `PAR-B-L0` | PAR | Run B L0 woe_per_row: pass | 0 | parity.json |
| `PAR-B-L1` | PAR | Run B L1 coefficients: pass | 1.95e-08 | parity.json |
| `PAR-B-L2` | PAR | Run B L2 probabilities: pass | 3.07e-09 | parity.json |
| `PAR-B-L3` | PAR | Run B L3 points: pass | 0 | parity.json |
| `PAR-B-L4` | PAR | Run B L4 decisions: pass | 1 | parity.json |
| `PAR-B-STATUS` | PAR | Run B parity status (final iteration) | PASS | parity.json |
| `PAR-EDGE-MATCH` | PAR | Edge cases where the port matches the legacy R code (Rscript) | 41 of 41 | parity.json |
| `PAR-EDGE-STATUS` | PAR | Edge cases against the legacy R code (Rscript) | PASS | parity.json |
| `PAR-HELDOUT-L0` | PAR | Held-out split L0 woe_per_row: pass | 0 | parity.json |
| `PAR-HELDOUT-L1` | PAR | Held-out split L1 coefficients: pass | 5.59e-09 | parity.json |
| `PAR-HELDOUT-L2` | PAR | Held-out split L2 probabilities: pass | 1e-09 | parity.json |
| `PAR-HELDOUT-L3` | PAR | Held-out split L3 points: pass | 0 | parity.json |
| `PAR-HELDOUT-L4` | PAR | Held-out split L4 decisions: pass | 1 | parity.json |
| `PAR-HELDOUT-STATUS` | PAR | Held-out split (seed 7) against the legacy R code (Rscript) | PASS | parity.json |
| `PAR-LEGACY-RERUN` | PAR | Legacy R code rerun by Rscript in the sandbox against the frozen baseline | reproduced (max \|Δp\| 8.88e-16) | parity.json |
| `TEST-FACTORY-COMMIT` | TEST | Git commit of the factory code | 8b43f2c360d1 (uncommitted changes) | mrf.stages.redevelop |
| `TEST-LOCKFILE-SHA256` | TEST | SHA-256 of uv.lock (pinned dependency versions) | 65fd1a55cec31cc9 | mrf.stages.redevelop |
| `TEST-PARITY-SUITE` | TEST | Four-level parity checks run on the rebuild (L0-L4, Run A and Run B) | mrf.parity | mrf.stages.redevelop |
| `TEST-PORT-SHA256-RUN-A` | TEST | SHA-256 of the generated Python scoring the frozen coefficients (Run A) | 878a2f1530a90fd64e9b8a06098dbe64ab96c0abf3268e300e70853e4590c300 | mrf.stages.redevelop |
| `TEST-PORT-SHA256-RUN-B` | TEST | SHA-256 of the corrected generated Python (Run B) | 878a2f1530a90fd64e9b8a06098dbe64ab96c0abf3268e300e70853e4590c300 | mrf.stages.redevelop |
| `TEST-SANDBOX-ISOLATION` | TEST | Sandbox the generated code ran in (isolation mode) | seatbelt | mrf.stages.redevelop |

## Appendix C · Reviewer approvals

| Gate | Role | Reviewer | Decision | Comment | Seconds |
|---|---|---|---|---|---|
| G1 | model_developer | Demo Developer | approve | Code facts confirmed. | scripted |
| G1 | independent_validator | Demo Validator | approve | Tier and thresholds approved. | scripted |
| G2 | model_developer | Demo Developer | approve | Regenerated document accepted; drift goes to validation. | scripted |
| G3 | model_developer | Demo Developer | approve | R1 fix approved: cut() bins are right-closed, as in the legacy R. | scripted |
| G4 | independent_validator | Demo Validator | approve | Findings reviewed. | scripted |

These sign-offs were scripted from a test fixture: the names are placeholders, and no review time was measured.

Separation of duties is enforced in code (the G4 reviewer must differ from the G3 reviewer). In this prototype the roles are played by the team.

## Appendix D · Factory provenance (P5)

| Agent | Tier | Model (served) | Prompt | Gate |
|---|---|---|---|---|
| Discover agent | 2 | gemini-3.5-flash-lite | discover-v2 | G1 (model developer confirms facts; independent validator approves tier and thresholds) |
| Document agent | 2 | gemini-3.5-flash-lite | document-v2 | G2 (model developer) |
| Redevelop agent | 1 | gemini-3.6-flash | redevelop-v2 | G3 (model developer, named) |
| Independent validator agent | 1 | gemini-3.8-flash | validator-v2 | G4 (independent validator, different person from G3) |
| Report writer | 2 | gemini-3.6-flash | report-v2 | G5 (approver) |


[^1]: Computed tier (materiality x complexity). Source: `mrf.schemas.compute_tier`. Evidence: `E-R-M2-PACK-DATA-TIER`.
[^2]: Findings confirmed or edited by the independent validator at G4. Source: `findings.json`. Evidence: `E-R-M2-PACK-APPROVAL-G4-FINDINGS-CONFIRMED`.
[^3]: Critical findings confirmed at G4. Source: `findings.json`. Evidence: `E-R-M2-PACK-APPROVAL-G4-FINDINGS-CRITICAL`.
[^4]: High findings confirmed at G4. Source: `findings.json`. Evidence: `E-R-M2-PACK-APPROVAL-G4-FINDINGS-HIGH`.
[^5]: Medium findings confirmed at G4. Source: `findings.json`. Evidence: `E-R-M2-PACK-APPROVAL-G4-FINDINGS-MEDIUM`.
[^6]: Low findings confirmed at G4. Source: `findings.json`. Evidence: `E-R-M2-PACK-APPROVAL-G4-FINDINGS-LOW`.
[^7]: Observation findings confirmed at G4. Source: `findings.json`. Evidence: `E-R-M2-PACK-APPROVAL-G4-FINDINGS-OBSERVATION`.
[^8]: Rows in the DEV sample. Source: `model data`. Evidence: `E-R-M2-PACK-DATA-PROFILE-ROWS-DEV`.
[^9]: Rows in the HOLDOUT sample. Source: `model data`. Evidence: `E-R-M2-PACK-DATA-PROFILE-ROWS-HOLDOUT`.
[^10]: Rows in the model data. Source: `data/prepared/m2_south_german_prepared.csv`. Evidence: `E-R-M2-PACK-DATA-PROFILE-ROWS`.
[^11]: Event rate of bad (all rows). Source: `model data`. Evidence: `E-R-M2-PACK-DATA-PROFILE-EVENT-RATE`.
[^12]: Event rate in the DEV sample. Source: `model data`. Evidence: `E-R-M2-PACK-DATA-PROFILE-EVENT-RATE-DEV`.
[^13]: Event rate in the HOLDOUT sample. Source: `model data`. Evidence: `E-R-M2-PACK-DATA-PROFILE-EVENT-RATE-HOLDOUT`.
[^14]: DISC-01 AUC (dev). Source: `mrf.metrics (unrated)`. Evidence: `E-R-M2-PACK-MET-DISC-01-AUC-DEV`.
[^15]: DISC-01 AUC (holdout). Source: `mrf.metrics (unrated)`. Evidence: `E-R-M2-PACK-MET-DISC-01-AUC-HOLDOUT`.
[^16]: DISC-01 Gini (dev). Source: `mrf.metrics (DISC-01.gini.behavioural)`. Evidence: `E-R-M2-PACK-MET-DISC-01-GINI-DEV`.
[^17]: DISC-01 Gini (holdout). Source: `mrf.metrics (DISC-01.gini.behavioural)`. Evidence: `E-R-M2-PACK-MET-DISC-01-GINI-HOLDOUT`.
[^18]: BT-01 Out-of-sample back-test: relative Gini drop (dev to holdout) (holdout). Source: `mrf.metrics (BT-01.relative_gini_drop)`. Evidence: `E-R-M2-PACK-MET-BT-01-RELATIVE_GINI_DROP-HOLDOUT`.
[^19]: DISC-03 KS statistic (dev). Source: `mrf.metrics (DISC-03.ks)`. Evidence: `E-R-M2-PACK-MET-DISC-03-KS-DEV`.
[^20]: DISC-03 KS statistic (holdout). Source: `mrf.metrics (DISC-03.ks)`. Evidence: `E-R-M2-PACK-MET-DISC-03-KS-HOLDOUT`.
[^21]: CAL-01 Hosmer-Lemeshow test (information only) (dev). Source: `mrf.metrics (CAL-01.hl_pvalue)`. Evidence: `E-R-M2-PACK-MET-CAL-01-HL_PVALUE-DEV`.
[^22]: CAL-01 Hosmer-Lemeshow test (information only) (holdout). Source: `mrf.metrics (CAL-01.hl_pvalue)`. Evidence: `E-R-M2-PACK-MET-CAL-01-HL_PVALUE-HOLDOUT`.
[^23]: CAL-02 Brier score (dev). Source: `mrf.metrics (unrated)`. Evidence: `E-R-M2-PACK-MET-CAL-02-BRIER-DEV`.
[^24]: CAL-02 Brier score (holdout). Source: `mrf.metrics (unrated)`. Evidence: `E-R-M2-PACK-MET-CAL-02-BRIER-HOLDOUT`.
[^25]: CAL-02 Brier skill score (dev). Source: `mrf.metrics (CAL-02.bss)`. Evidence: `E-R-M2-PACK-MET-CAL-02-BSS-DEV`.
[^26]: CAL-02 Brier skill score (holdout). Source: `mrf.metrics (CAL-02.bss)`. Evidence: `E-R-M2-PACK-MET-CAL-02-BSS-HOLDOUT`.
[^27]: CAL-05 Calibration-in-the-large (A/E) (dev). Source: `mrf.metrics (CAL-05.ae_ratio)`. Evidence: `E-R-M2-PACK-MET-CAL-05-AE_RATIO-DEV`.
[^28]: CAL-05 Calibration-in-the-large (A/E) (holdout). Source: `mrf.metrics (CAL-05.ae_ratio)`. Evidence: `E-R-M2-PACK-MET-CAL-05-AE_RATIO-HOLDOUT`.
[^29]: CAL-05 Calibration slope (dev). Source: `mrf.metrics (CAL-05.slope)`. Evidence: `E-R-M2-PACK-MET-CAL-05-SLOPE-DEV`.
[^30]: CAL-05 Calibration slope (holdout). Source: `mrf.metrics (CAL-05.slope)`. Evidence: `E-R-M2-PACK-MET-CAL-05-SLOPE-HOLDOUT`.
[^31]: CAL-04 Jeffreys test: portfolio (dev). Source: `mrf.metrics (CAL-04.jeffreys_pvalue)`. Evidence: `E-R-M2-PACK-MET-CAL-04-JEFFREYS_PVALUE-PORTFOLIO-DEV`.
[^32]: CAL-04 Jeffreys test: portfolio (holdout). Source: `mrf.metrics (CAL-04.jeffreys_pvalue)`. Evidence: `E-R-M2-PACK-MET-CAL-04-JEFFREYS_PVALUE-PORTFOLIO-HOLDOUT`.
[^33]: CAL-04 Jeffreys test: section summary (dev). Source: `mrf.metrics (CAL-04.section)`. Evidence: `E-R-M2-PACK-MET-CAL-04-RED_GRADES-DEV`.
[^34]: CAL-04 Jeffreys test: section summary (holdout). Source: `mrf.metrics (CAL-04.section)`. Evidence: `E-R-M2-PACK-MET-CAL-04-RED_GRADES-HOLDOUT`.
[^35]: STAB-01 Population stability index (score) (holdout). Source: `mrf.metrics (STAB-01.psi)`. Evidence: `E-R-M2-PACK-MET-STAB-01-PSI-HOLDOUT`.
[^36]: EXPL-01 Information value: w\_std\_b (dev). Source: `mrf.metrics (EXPL-01.iv)`. Evidence: `E-R-M2-PACK-MET-EXPL-01-IV-W_STD_B-DEV`.
[^37]: EXPL-01 Information value: w\_stat\_b (dev). Source: `mrf.metrics (EXPL-01.iv)`. Evidence: `E-R-M2-PACK-MET-EXPL-01-IV-W_STAT_B-DEV`.
[^38]: FAIR-07 Direct use as an input: alter. Source: `mrf.metrics (FAIR-07.direct_use)`. Evidence: `E-R-M2-PACK-MET-FAIR-07-DIRECT_USE-ALTER`.
[^39]: FAIR-07 Direct use as an input: gastarb. Source: `mrf.metrics (FAIR-07.direct_use)`. Evidence: `E-R-M2-PACK-MET-FAIR-07-DIRECT_USE-GASTARB`.
[^40]: FAIR-07 Direct use as an input: famges (class 'sex\_marital\_status\_combined' not in thresholds.yaml). Source: `mrf.metrics (unrated)`. Evidence: `E-R-M2-PACK-MET-FAIR-07-UNCLASSIFIED-FAMGES`.
[^41]: FAIR-04 Adverse impact ratio: AGE\_BAND=&lt;25. Source: `mrf.metrics (FAIR-04.air)`. Evidence: `E-R-M2-PACK-MET-FAIR-04-AIR-AGE_BAND-LT25`.
[^42]: FAIR-04 Adverse impact ratio: AGE\_BAND=25-34. Source: `mrf.metrics (FAIR-04.air)`. Evidence: `E-R-M2-PACK-MET-FAIR-04-AIR-AGE_BAND-25-34`.
[^43]: FAIR-04 Adverse impact ratio: AGE\_BAND=35-44 (reference). Source: `mrf.metrics (FAIR-04.air)`. Evidence: `E-R-M2-PACK-MET-FAIR-04-AIR-AGE_BAND-35-44`.
[^44]: FAIR-04 Adverse impact ratio: AGE\_BAND=45-54. Source: `mrf.metrics (FAIR-04.air)`. Evidence: `E-R-M2-PACK-MET-FAIR-04-AIR-AGE_BAND-45-54`.
[^45]: FAIR-04 Adverse impact ratio by AGE\_BAND (holdout): not assessable (holdout). Source: `mrf.metrics (unrated)`. Evidence: `E-R-M2-PACK-MET-FAIR-04-NOT_ASSESSABLE-ADVERSE-IMPACT-RATIO-BY-AGE_BAND-HOLDOUT`.
[^46]: FAIR-02 Equal opportunity difference by AGE\_BAND. Source: `mrf.metrics (FAIR-02.eod)`. Evidence: `E-R-M2-PACK-MET-FAIR-02-EOD-AGE_BAND`.
[^47]: FAIR-05 AUC gap: AGE\_BAND=&lt;25. Source: `mrf.metrics (FAIR-05.auc_gap)`. Evidence: `E-R-M2-PACK-MET-FAIR-05-AUC_GAP-AGE_BAND-LT25`.
[^48]: FAIR-05 AUC gap: AGE\_BAND=25-34. Source: `mrf.metrics (FAIR-05.auc_gap)`. Evidence: `E-R-M2-PACK-MET-FAIR-05-AUC_GAP-AGE_BAND-25-34`.
[^49]: FAIR-05 AUC gap: AGE\_BAND=35-44. Source: `mrf.metrics (FAIR-05.auc_gap)`. Evidence: `E-R-M2-PACK-MET-FAIR-05-AUC_GAP-AGE_BAND-35-44`.
[^50]: FAIR-05 AUC gap: AGE\_BAND=45-54. Source: `mrf.metrics (FAIR-05.auc_gap)`. Evidence: `E-R-M2-PACK-MET-FAIR-05-AUC_GAP-AGE_BAND-45-54`.
[^51]: FAIR-05 Observed/expected defaults: AGE\_BAND=&lt;25. Source: `mrf.metrics (FAIR-05.oe_ratio)`. Evidence: `E-R-M2-PACK-MET-FAIR-05-OE_RATIO-AGE_BAND-LT25`.
[^52]: FAIR-05 Observed/expected defaults: AGE\_BAND=25-34. Source: `mrf.metrics (FAIR-05.oe_ratio)`. Evidence: `E-R-M2-PACK-MET-FAIR-05-OE_RATIO-AGE_BAND-25-34`.
[^53]: FAIR-05 Observed/expected defaults: AGE\_BAND=35-44. Source: `mrf.metrics (FAIR-05.oe_ratio)`. Evidence: `E-R-M2-PACK-MET-FAIR-05-OE_RATIO-AGE_BAND-35-44`.
[^54]: FAIR-05 Observed/expected defaults: AGE\_BAND=45-54. Source: `mrf.metrics (FAIR-05.oe_ratio)`. Evidence: `E-R-M2-PACK-MET-FAIR-05-OE_RATIO-AGE_BAND-45-54`.
[^55]: DQ-01 Schema and codes. Source: `mrf.metrics (DQ-01.schema_codes)`. Evidence: `E-R-M2-PACK-MET-DQ-01-COLUMNS_WITH_ISSUES`.
[^56]: Run A parity status (final iteration). Source: `parity.json`. Evidence: `E-R-M2-PACK-PAR-A-STATUS`.
[^57]: Run B parity status (final iteration). Source: `parity.json`. Evidence: `E-R-M2-PACK-PAR-B-STATUS`.
[^58]: Edge cases against the legacy R code (Rscript). Source: `parity.json`. Evidence: `E-R-M2-PACK-PAR-EDGE-STATUS`.
[^59]: Held-out split (seed 7) against the legacy R code (Rscript). Source: `parity.json`. Evidence: `E-R-M2-PACK-PAR-HELDOUT-STATUS`.
[^60]: Legacy R code rerun by Rscript in the sandbox against the frozen baseline. Source: `parity.json`. Evidence: `E-R-M2-PACK-PAR-LEGACY-RERUN`.
[^61]: Run A L0 woe\_per\_row: pass. Source: `parity.json`. Evidence: `E-R-M2-PACK-PAR-A-L0`.
[^62]: Run B L4 decisions: pass. Source: `parity.json`. Evidence: `E-R-M2-PACK-PAR-B-L4`.
[^63]: Run B iteration 1 (literal) parity status. Source: `parity.json`. Evidence: `E-R-M2-PACK-PAR-B-IT1-STATUS`.
[^64]: Deterministic diagnosis of Run B iteration 1. Source: `parity.json`. Evidence: `E-R-M2-PACK-PAR-B-IT1-DIAGNOSIS`.
[^65]: Decisions Run B iteration 1 (literal) would reverse against the legacy model. Source: `parity.json`. Evidence: `E-R-M2-PACK-PAR-B-IT1-REVERSED`.
[^66]: Model inputs used in the code. Locator: `code/m2_app_scorecard.R#L34`. Evidence: `E-R-M2-PACK-CODE-PREDICTORS`.
[^67]: Protected or proxy attributes present in the data. Source: `model data + manifest`. Evidence: `E-R-M2-PACK-DATA-PROFILE-GROUPS-PRESENT`.
[^68]: Data dictionary supplied with the model. Source: `data_dictionary.csv`. Evidence: `E-R-M2-PACK-DATA-DICT`.
[^69]: Legacy document: 6. Limitations. Locator: `docs/legacy_model_doc.md#L97-L103`. Evidence: `E-R-M2-PACK-DOC-SEC-12`.
[^70]: Legacy document: 3.1 Characteristics and coarse classes. Locator: `docs/legacy_model_doc.md#L31-L47`. Evidence: `E-R-M2-PACK-DOC-SEC-5`.
[^71]: Legacy document: 3.2 Weight of evidence. Locator: `docs/legacy_model_doc.md#L48-L55`. Evidence: `E-R-M2-PACK-DOC-SEC-6`.
[^72]: Number stated in the legacy document (Application Scorecard (Private Loans) – Technical Note): …\| Model tier \| 2 \|…. Locator: `docs/legacy_model_doc.md#L9`. Evidence: `E-R-M2-PACK-DOC-NUM-1-2`.
[^73]: Legacy document: Application Scorecard (Private Loans) – Technical Note. Locator: `docs/legacy_model_doc.md#L1-L12`. Evidence: `E-R-M2-PACK-DOC-SEC-1`.
[^74]: Number stated in the legacy document (5. Implementation and decision rules): …\*\*Decision rule.\*\* Accept if the score is 500 or higher; otherwise decline.…. Locator: `docs/legacy_model_doc.md#L91`. Evidence: `E-R-M2-PACK-DOC-NUM-11-1`.
[^75]: Legacy document: 5. Implementation and decision rules. Locator: `docs/legacy_model_doc.md#L87-L96`. Evidence: `E-R-M2-PACK-DOC-SEC-11`.
[^76]: Constant CUTOFF in the code: CUTOFF &lt;- 450. Locator: `code/m2_app_scorecard.R#L9`. Evidence: `E-R-M2-PACK-CODE-CONST-CUTOFF`.
[^77]: Threshold or cut-off comparison. Locator: `code/m2_app_scorecard.R#L39`. Evidence: `E-R-M2-PACK-CODE-CMP-1`.
[^78]: Number stated in the legacy document (3.5 Score scaling): …standard scaling: 600 points at good:bad odds of 50:1, and 20 points to double th…. Locator: `docs/legacy_model_doc.md#L70`. Evidence: `E-R-M2-PACK-DOC-NUM-9-2`.
[^79]: Number stated in the legacy document (3.5 Score scaling): …andard scaling: 600 points at good:bad odds of 50:1, and 20 points to double the…. Locator: `docs/legacy_model_doc.md#L70`. Evidence: `E-R-M2-PACK-DOC-NUM-9-3`.
[^80]: Number stated in the legacy document (3.5 Score scaling): …Scores follow the bank's standard scaling: 600 points at good:bad odds of 50…. Locator: `docs/legacy_model_doc.md#L70`. Evidence: `E-R-M2-PACK-DOC-NUM-9-1`.
[^81]: Number stated in the legacy document (3.5 Score scaling): …scaling: 600 points at good:bad odds of 50:1, and 20 points to double the odds (PD…. Locator: `docs/legacy_model_doc.md#L70`. Evidence: `E-R-M2-PACK-DOC-NUM-9-4`.
[^82]: Legacy document: 3.5 Score scaling. Locator: `docs/legacy_model_doc.md#L68-L75`. Evidence: `E-R-M2-PACK-DOC-SEC-9`.
[^83]: Constant ODDS0 in the code: PTS0 &lt;- 600; ODDS0 &lt;- 1/19; PDO &lt;- 50     # scaling (bad:good odds). Locator: `code/m2_app_scorecard.R#L8`. Evidence: `E-R-M2-PACK-CODE-CONST-ODDS0`.
[^84]: Constant PTS0 in the code: PTS0 &lt;- 600; ODDS0 &lt;- 1/19; PDO &lt;- 50     # scaling (bad:good odds). Locator: `code/m2_app_scorecard.R#L8`. Evidence: `E-R-M2-PACK-CODE-CONST-PTS0`.
[^85]: Constant PDO in the code: PTS0 &lt;- 600; ODDS0 &lt;- 1/19; PDO &lt;- 50     # scaling (bad:good odds). Locator: `code/m2_app_scorecard.R#L8`. Evidence: `E-R-M2-PACK-CODE-CONST-PDO`.