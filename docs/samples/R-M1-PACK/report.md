# Model validation report · Credit card behavioural PD scorecard

| | |
|---|---|
| **Model** | m1 · inventory ID CR-PD-0001 · SAS legacy, Python rebuild |
| **Run** | R-M1-PACK · generated 2026-11-15 22:53 UTC · LLM mode: replay · sign-offs: scripted |
| **Validation opinion** | **Fit with conditions** · scripted sign-off (fixture name: Demo Validator) |
| **Opinion floor (computed by code)** | Fit with conditions |
| **Framework** | Supports PRA SS1/23 evidence (April 2026 text). This report is not a statement of compliance. |

> Produced by Proofline: agents draft, code proves, people sign. Every number in this report was inserted from the
> evidence store; footnotes give the evidence ID and its source.

**Key findings (written by code from the evidence):**

- A post-model adjustment in the code changes 897[^35] decisions; the legacy document does not describe it (F-13).
- Documentation drift rated High by code: F-12 (cutoff), F-13 (adjustment), F-14 (override), F-17 (tier).
- Code computes Tier 1[^20]; the old inventory claims Tier 3.
- A literal port of the legacy code reverses 19,831[^24] decisions; after the fix approved at G3, parity passes at every level (section 5).

## 1. Executive summary and opinion

The independent validator recorded an overall validation opinion of Fit with conditions for the Credit card behavioural PD scorecard, which supports SS1/23 evidence [^1]. A total of 17[^1] findings were confirmed at G4, comprising 7[^2] High severity findings and 10[^3] Medium severity findings, with 0[^4] Critical findings [^1] [^2] [^3].

Key High severity findings include F-01 regarding adverse impact ratio flags, F-02 regarding equal opportunity difference by age band, F-03 regarding monotonicity under worsened delinquency, F-12 regarding documentation drift on cutoff, F-13 regarding documentation drift on adjustment, F-14 regarding documentation drift on override, and F-17 regarding documentation drift on tier [^2].

Medium severity findings include F-04, F-05, F-06, F-07, F-08, F-09, F-10, F-11, F-15, and F-16 covering discrimination, stability, explanatory power, direct use of age, back-testing under a synthetic shift for the M1 out-of-time sample, and documentation drift [^3].

**Validator's rationale:** High findings (undocumented manual adjustments and drift between the document and the code) must be remediated before the next annual review; fairness monitoring by age band continues.

## 2. Scope, inventory check and tier reassessment

| Field | Value |
|---|---|
| Purpose | OWNER INPUT REQUIRED: purpose (the draft failed the evidence check) |
| Intended use | Credit-line management for existing credit card accounts, determining eligibility for credit limit increases. |
| Model type | Logistic regression scorecard (WoE) |
| Target | BAD_DEV |
| Inputs | 12 variables: W_DLQ_CUR, W_DLQ_MAX5, W_DLQ_CNT6, W_REV_CNT6, W_NOUSE_CNT6, W_PIF_CNT6, W_UTIL_M1, W_PAYR_M1, W_LIMIT_BAL, W_PAYAMT_AVG3, W_AGE, W_BAL_GRW3 |
| Owner (claimed in the old inventory) | J. Murphy, Retail Credit Risk Analytics |
| Tier (computed) | Tier 1 (materiality 3 × complexity 2) |
| Tier (claimed in old inventory) | Tier 3 |
| Last validated (claimed) | 2019-03-14 |

**Owner input required:**
- Please confirm whether the inclusion of W_AGE (age characteristic) remains approved under current UK Equality Act 2010 and bank fair lending compliance standards.


## 3. Conceptual soundness

| Test | Metric | Split / group | Value | 95% CI | RAG | Evidence |
|---|---|---|---|---|---|---|
| EXPL-01 | Information value: W_DLQ_CUR | dev · W_DLQ_CUR | 0.749 | — | <span class="rag rag-amber">Amber</span> | `MET-EXPL-01-IV-W_DLQ_CUR-DEV` |
| EXPL-01 | Information value: W_DLQ_MAX5 | dev · W_DLQ_MAX5 | 0.509 | — | <span class="rag rag-amber">Amber</span> | `MET-EXPL-01-IV-W_DLQ_MAX5-DEV` |
| EXPL-01 | Information value: W_DLQ_CNT6 | dev · W_DLQ_CNT6 | 0.768 | — | <span class="rag rag-amber">Amber</span> | `MET-EXPL-01-IV-W_DLQ_CNT6-DEV` |
| EXPL-01 | Information value: W_REV_CNT6 | dev · W_REV_CNT6 | 0.241 | — | <span class="rag rag-green">Green</span> | `MET-EXPL-01-IV-W_REV_CNT6-DEV` |
| EXPL-01 | Information value: W_NOUSE_CNT6 | dev · W_NOUSE_CNT6 | 0.007 | — | <span class="rag rag-amber">Amber</span> | `MET-EXPL-01-IV-W_NOUSE_CNT6-DEV` |
| EXPL-01 | Information value: W_PIF_CNT6 | dev · W_PIF_CNT6 | 0.033 | — | <span class="rag rag-green">Green</span> | `MET-EXPL-01-IV-W_PIF_CNT6-DEV` |
| EXPL-01 | Information value: W_UTIL_M1 | dev · W_UTIL_M1 | 0.060 | — | <span class="rag rag-green">Green</span> | `MET-EXPL-01-IV-W_UTIL_M1-DEV` |
| EXPL-01 | Information value: W_PAYR_M1 | dev · W_PAYR_M1 | 0.119 | — | <span class="rag rag-green">Green</span> | `MET-EXPL-01-IV-W_PAYR_M1-DEV` |
| EXPL-01 | Information value: W_LIMIT_BAL | dev · W_LIMIT_BAL | 0.145 | — | <span class="rag rag-green">Green</span> | `MET-EXPL-01-IV-W_LIMIT_BAL-DEV` |
| EXPL-01 | Information value: W_PAYAMT_AVG3 | dev · W_PAYAMT_AVG3 | 0.163 | — | <span class="rag rag-green">Green</span> | `MET-EXPL-01-IV-W_PAYAMT_AVG3-DEV` |
| EXPL-01 | Information value: W_AGE | dev · W_AGE | 0.019 | — | <span class="rag rag-amber">Amber</span> | `MET-EXPL-01-IV-W_AGE-DEV` |
| EXPL-01 | Information value: W_BAL_GRW3 | dev · W_BAL_GRW3 | 0.018 | — | <span class="rag rag-amber">Amber</span> | `MET-EXPL-01-IV-W_BAL_GRW3-DEV` |
| EXPL-02 | Coefficient signs | dev | 0.000 | — | <span class="rag rag-green">Green</span> | `MET-EXPL-02-WRONG_SIGNS-DEV` |

## 4. Data

| Item | Value | Evidence |
|---|---|---|
| Data dictionary supplied with the model | data_dictionary.csv | `DATA-DICT` |
| Event rate of BAD_FLAG (all rows) | 22.1% | `DATA-PROFILE-EVENT-RATE` |
| Event rate in the DEV sample | 20.5% | `DATA-PROFILE-EVENT-RATE-DEV` |
| Event rate in the HOLDOUT sample | 20.5% | `DATA-PROFILE-EVENT-RATE-HOLDOUT` |
| Event rate in the OOT sample | 28.6% | `DATA-PROFILE-EVENT-RATE-OOT` |
| Protected or proxy attributes present in the data | SEX, AGE, MARRIAGE, EDUCATION | `DATA-PROFILE-GROUPS-PRESENT` |
| Rows in the model data | 30,000 | `DATA-PROFILE-ROWS` |
| Rows in the DEV sample | 18,000 | `DATA-PROFILE-ROWS-DEV` |
| Rows in the HOLDOUT sample | 6,000 | `DATA-PROFILE-ROWS-HOLDOUT` |
| Rows in the OOT sample | 6,000 | `DATA-PROFILE-ROWS-OOT` |

| Test | Metric | Split / group | Value | 95% CI | RAG | Evidence |
|---|---|---|---|---|---|---|
| DQ-01 | Schema and codes | — | 0.000 | — | <span class="rag rag-green">Green</span> | `MET-DQ-01-COLUMNS_WITH_ISSUES` |

## 5. Implementation and parity

Production candidate: **Run A** (frozen legacy coefficients in Python scoring code). Redevelopment evidence: **Run B** (re-estimation in the Redevelop stage: a deterministic literal port, then the catalogued fix after a named G3 approval).

| Run | Level | Comparison | Rows | Mismatches | Max abs diff | Tolerance | Result |
|---|---|---|---|---|---|---|---|
| Run B | L0 | woe_per_row | 30,000 | 0 | 0.000 | 0.000 | <span class="rag rag-green">PASS</span> |
| Run B | L1 | coefficients | 13 | 0 | 1.45e-14 | 1.00e-06 | <span class="rag rag-green">PASS</span> |
| Run B | L2 | probabilities | 30,000 | 0 | 3.55e-15 | 1.00e-06 | <span class="rag rag-green">PASS</span> |
| Run B | L3 | points | 30,000 | 0 | 0.000 | 0.000 | <span class="rag rag-green">PASS</span> |
| Run B | L4 | decisions | 30,000 | 0 | 0.000 | 0.000 | <span class="rag rag-green">PASS</span> |
| Run A | L0 | woe_per_row | 30,000 | 0 | 0.000 | 0.000 | <span class="rag rag-green">PASS</span> |
| Run A | L2 | probabilities | 30,000 | 0 | 2.22e-16 | 1.00e-06 | <span class="rag rag-green">PASS</span> |
| Run A | L3 | points | 30,000 | 0 | 0.000 | 0.000 | <span class="rag rag-green">PASS</span> |
| Run A | L4 | decisions | 30,000 | 0 | 0.000 | 0.000 | <span class="rag rag-green">PASS</span> |
| Held-out (seed 7) | L0 | woe_per_row | 30,000 | 0 | 0.000 | 0.000 | <span class="rag rag-green">PASS</span> |
| Held-out (seed 7) | L1 | coefficients | 13 | 0 | 1.27e-14 | 1.00e-06 | <span class="rag rag-green">PASS</span> |
| Held-out (seed 7) | L2 | probabilities | 30,000 | 0 | 7.22e-15 | 1.00e-06 | <span class="rag rag-green">PASS</span> |
| Held-out (seed 7) | L3 | points | 30,000 | 0 | 0.000 | 0.000 | <span class="rag rag-green">PASS</span> |
| Held-out (seed 7) | L4 | decisions | 30,000 | 0 | 0.000 | 0.000 | <span class="rag rag-green">PASS</span> |

**Held-out split.** The split was reshuffled with seed 7 (16,816 rows changed sample), and both the R emulation of the SAS program (D-022) and the approved port re-estimated on it: PASS (rows labelled "Held-out" above).

**Edge cases.** 36 of 36 synthetic cases match the R emulation of the SAS program (D-022): values on every break, missing inputs, and for R factors each listed and an unseen code. Each case compares the transformation's WoE and the final probability, score and decision. 7 missing-input cases are **not verified against SAS**: the port applies SAS's documented rule for a missing value (smaller than any number; MAX and SUM skip it) and the R emulation does not. Parity on missing inputs therefore rests on SAS's documentation, not a SAS run; the reviewed data has no missing values, and every reviewed row matched real SAS output (D-061). Not run: 8 cases no row reaches or with no traced raw input.

| Transformation | Cases | Match | Not matching | Not verified against SAS |
|---|---|---|---|---|
| `W_DLQ_CUR = bins of DLQ_CUR` | 3 | 3 | — | missing PAY_0 |
| `W_DLQ_MAX5 = bins of DLQ_MAX5` | 2 | 2 | — | missing PAY_2, PAY_6 |
| `W_DLQ_CNT6 = bins of DLQ_CNT6` | 3 | 3 | — | — |
| `W_REV_CNT6 = bins of REV_CNT6` | 3 | 3 | — | — |
| `W_NOUSE_CNT6 = bins of NOUSE_CNT6` | 2 | 2 | — | — |
| `W_PIF_CNT6 = bins of PIF_CNT6` | 2 | 2 | — | — |
| `W_UTIL_M1 = bins of UTIL_M1` | 3 | 3 | — | missing BILL_AMT1, LIMIT_BAL |
| `W_PAYR_M1 = bins of PAYR_M1` | 4 | 4 | — | — |
| `W_LIMIT_BAL = bins of LIMIT_BAL` | 4 | 4 | — | missing LIMIT_BAL |
| `W_PAYAMT_AVG3 = bins of PAYAMT_AVG3` | 3 | 3 | — | missing PAY_AMT1, PAY_AMT3 |
| `W_AGE = bins of AGE` | 5 | 5 | — | missing AGE |
| `W_BAL_GRW3 = bins of BAL_GRW3` | 2 | 2 | — | missing BILL_AMT1, BILL_AMT4, LIMIT_BAL |


**Diagnosis of the first-pass failure (approved at G3 by Demo Developer):** At Gate G3 for model M1, deterministic detector G1 identified a target response mismatch in the literal port during Run B, resulting in failure [^21] [^22]. Because SAS PROC LOGISTIC had no explicit event option specified, SAS modeled the lowest ordered target level by default [^23]. The literal port predicted the opposite outcome, reversing 19,831[^24] decision outcomes compared to the legacy baseline [^24].

The first-pass literal port would have reversed 19,831 decisions; the approved fix reverses none.

## 6. Discrimination and back-testing

| Test | Metric | Split / group | Value | 95% CI | RAG | Evidence |
|---|---|---|---|---|---|---|
| DISC-01 | AUC | dev | 0.763 | [0.754, 0.772] | <span class="rag rag-na">N/A</span> | `MET-DISC-01-AUC-DEV` |
| DISC-01 | Gini | dev | 0.526 | [0.508, 0.543] | <span class="rag rag-green">Green</span> | `MET-DISC-01-GINI-DEV` |
| DISC-03 | KS statistic | dev | 0.388 | [0.373, 0.406] | <span class="rag rag-green">Green</span> | `MET-DISC-03-KS-DEV` |
| DISC-01 | AUC | holdout | 0.744 | [0.727, 0.760] | <span class="rag rag-na">N/A</span> | `MET-DISC-01-AUC-HOLDOUT` |
| DISC-01 | Gini | holdout | 0.488 | [0.455, 0.520] | <span class="rag rag-amber">Amber</span> | `MET-DISC-01-GINI-HOLDOUT` |
| DISC-03 | KS statistic | holdout | 0.371 | [0.346, 0.404] | <span class="rag rag-green">Green</span> | `MET-DISC-03-KS-HOLDOUT` |
| DISC-01 | AUC | oot | 0.800 | [0.786, 0.812] | <span class="rag rag-na">N/A</span> | `MET-DISC-01-AUC-OOT` |
| DISC-01 | Gini | oot | 0.600 | [0.572, 0.624] | <span class="rag rag-green">Green</span> | `MET-DISC-01-GINI-OOT` |
| DISC-03 | KS statistic | oot | 0.483 | [0.460, 0.507] | <span class="rag rag-green">Green</span> | `MET-DISC-03-KS-OOT` |
| BT-01 | Out-of-sample back-test: relative Gini drop (dev to holdout) | holdout | 0.072 | [0.002, 0.142] | <span class="rag rag-amber">Amber</span> | `MET-BT-01-RELATIVE_GINI_DROP-HOLDOUT` |
| BT-02 | Out-of-time back-test (synthetic covariate shift) | oot | -0.141 | [-0.205, -0.082] | <span class="rag rag-green">Green</span> | `MET-BT-02-RELATIVE_GINI_DROP-OOT` |

Discriminatory power measured by Gini is 0.526[^5] in development, 0.488[^6] in holdout, and 0.600[^7] in the synthetic shift M1 out-of-time sample [^5] [^6] [^7]. Finding F-04 highlights discrimination performance, while F-05 identifies a relative Gini drop from development to holdout of 0.072[^8]. Back-testing on the synthetic shift M1 out-of-time sample is flagged in F-10 with a relative Gini drop of -0.141[^9]. Score population stability index is 0.003[^10] on holdout and 0.153[^11] on the synthetic shift M1 out-of-time sample, raising stability findings F-06 and F-07 [^10] [^11]. Monotonicity analysis under worsened delinquency revealed non-monotonic behavior recorded in High finding F-03, where 54[^12] accounts exhibited falling default probabilities [^12]. Explanatory power checks flagged results under Medium finding F-08 [^3]. Overall performance supports SS1/23 evidence subject to addressing these findings [^1].

## 7. Calibration

| Test | Metric | Split / group | Value | 95% CI | RAG | Evidence |
|---|---|---|---|---|---|---|
| CAL-02 | Brier score | dev | 0.133 | — | <span class="rag rag-na">N/A</span> | `MET-CAL-02-BRIER-DEV` |
| CAL-02 | Brier skill score | dev | 0.185 | — | <span class="rag rag-green">Green</span> | `MET-CAL-02-BSS-DEV` |
| CAL-05 | Calibration-in-the-large (A/E) | dev | 1.000 | [0.973, 1.025] | <span class="rag rag-green">Green</span> | `MET-CAL-05-AE_RATIO-DEV` |
| CAL-05 | Calibration slope | dev | 1.000 | [0.961, 1.039] | <span class="rag rag-green">Green</span> | `MET-CAL-05-SLOPE-DEV` |
| CAL-04 | Jeffreys test: section summary | dev | 1.000 | — | <span class="rag rag-amber">Amber</span> | `MET-CAL-04-RED_GRADES-DEV` |
| CAL-04 | Jeffreys test: portfolio | dev · portfolio | 0.499 | — | <span class="rag rag-green">Green</span> | `MET-CAL-04-JEFFREYS_PVALUE-PORTFOLIO-DEV` |
| CAL-04 | Jeffreys test: grade G1 | dev · G1 | 1.000 | — | <span class="rag rag-green">Green</span> | `MET-CAL-04-JEFFREYS_PVALUE-G1-DEV` |
| CAL-04 | Jeffreys test: grade G2 | dev · G2 | 1.000 | — | <span class="rag rag-green">Green</span> | `MET-CAL-04-JEFFREYS_PVALUE-G2-DEV` |
| CAL-04 | Jeffreys test: grade G3 | dev · G3 | 1.000 | — | <span class="rag rag-green">Green</span> | `MET-CAL-04-JEFFREYS_PVALUE-G3-DEV` |
| CAL-04 | Jeffreys test: grade G4 | dev · G4 | 1.000 | — | <span class="rag rag-green">Green</span> | `MET-CAL-04-JEFFREYS_PVALUE-G4-DEV` |
| CAL-04 | Jeffreys test: grade G5 | dev · G5 | 1.000 | — | <span class="rag rag-green">Green</span> | `MET-CAL-04-JEFFREYS_PVALUE-G5-DEV` |
| CAL-04 | Jeffreys test: grade G6 | dev · G6 | 5.88e-04 | — | <span class="rag rag-red">Red</span> | `MET-CAL-04-JEFFREYS_PVALUE-G6-DEV` |
| CAL-04 | Jeffreys test: grade G7 | dev · G7 | 0.029 | — | <span class="rag rag-amber">Amber</span> | `MET-CAL-04-JEFFREYS_PVALUE-G7-DEV` |
| CAL-04 | Jeffreys test: grade G8 | dev · G8 | 1.000 | — | <span class="rag rag-green">Green</span> | `MET-CAL-04-JEFFREYS_PVALUE-G8-DEV` |
| CAL-04 | Jeffreys test: grade G9 | dev · G9 | 1.000 | — | <span class="rag rag-green">Green</span> | `MET-CAL-04-JEFFREYS_PVALUE-G9-DEV` |
| CAL-04 | Jeffreys test: grade G10 | dev · G10 | 1.000 | — | <span class="rag rag-green">Green</span> | `MET-CAL-04-JEFFREYS_PVALUE-G10-DEV` |
| CAL-01 | Hosmer-Lemeshow test (information only) | dev | 1.56e-05 | — | <span class="rag rag-na">N/A</span> | `MET-CAL-01-HL_PVALUE-DEV` |
| CAL-02 | Brier score | holdout | 0.136 | — | <span class="rag rag-na">N/A</span> | `MET-CAL-02-BRIER-HOLDOUT` |
| CAL-02 | Brier skill score | holdout | 0.165 | — | <span class="rag rag-green">Green</span> | `MET-CAL-02-BSS-HOLDOUT` |
| CAL-05 | Calibration-in-the-large (A/E) | holdout | 1.014 | [0.969, 1.057] | <span class="rag rag-green">Green</span> | `MET-CAL-05-AE_RATIO-HOLDOUT` |
| CAL-05 | Calibration slope | holdout | 0.953 | [0.885, 1.020] | <span class="rag rag-green">Green</span> | `MET-CAL-05-SLOPE-HOLDOUT` |
| CAL-04 | Jeffreys test: section summary | holdout | 0.000 | — | <span class="rag rag-green">Green</span> | `MET-CAL-04-RED_GRADES-HOLDOUT` |
| CAL-04 | Jeffreys test: portfolio | holdout · portfolio | 0.297 | — | <span class="rag rag-green">Green</span> | `MET-CAL-04-JEFFREYS_PVALUE-PORTFOLIO-HOLDOUT` |
| CAL-04 | Jeffreys test: grade G1 | holdout · G1 | 1.000 | — | <span class="rag rag-green">Green</span> | `MET-CAL-04-JEFFREYS_PVALUE-G1-HOLDOUT` |
| CAL-04 | Jeffreys test: grade G2 | holdout · G2 | 1.000 | — | <span class="rag rag-green">Green</span> | `MET-CAL-04-JEFFREYS_PVALUE-G2-HOLDOUT` |
| CAL-04 | Jeffreys test: grade G3 | holdout · G3 | 1.000 | — | <span class="rag rag-green">Green</span> | `MET-CAL-04-JEFFREYS_PVALUE-G3-HOLDOUT` |
| CAL-04 | Jeffreys test: grade G4 | holdout · G4 | 0.682 | — | <span class="rag rag-green">Green</span> | `MET-CAL-04-JEFFREYS_PVALUE-G4-HOLDOUT` |
| CAL-04 | Jeffreys test: grade G5 | holdout · G5 | 0.571 | — | <span class="rag rag-green">Green</span> | `MET-CAL-04-JEFFREYS_PVALUE-G5-HOLDOUT` |
| CAL-04 | Jeffreys test: grade G6 | holdout · G6 | 1.000 | — | <span class="rag rag-green">Green</span> | `MET-CAL-04-JEFFREYS_PVALUE-G6-HOLDOUT` |
| CAL-04 | Jeffreys test: grade G7 | holdout · G7 | 1.000 | — | <span class="rag rag-green">Green</span> | `MET-CAL-04-JEFFREYS_PVALUE-G7-HOLDOUT` |
| CAL-04 | Jeffreys test: grade G8 | holdout · G8 | 1.000 | — | <span class="rag rag-green">Green</span> | `MET-CAL-04-JEFFREYS_PVALUE-G8-HOLDOUT` |
| CAL-04 | Jeffreys test: grade G9 | holdout · G9 | 1.000 | — | <span class="rag rag-green">Green</span> | `MET-CAL-04-JEFFREYS_PVALUE-G9-HOLDOUT` |
| CAL-04 | Jeffreys test: grade G10 | holdout · G10 | 1.000 | — | <span class="rag rag-green">Green</span> | `MET-CAL-04-JEFFREYS_PVALUE-G10-HOLDOUT` |
| CAL-01 | Hosmer-Lemeshow test (information only) | holdout | 0.608 | — | <span class="rag rag-na">N/A</span> | `MET-CAL-01-HL_PVALUE-HOLDOUT` |
| CAL-02 | Brier score | oot | 0.152 | — | <span class="rag rag-na">N/A</span> | `MET-CAL-02-BRIER-OOT` |
| CAL-02 | Brier skill score | oot | 0.258 | — | <span class="rag rag-green">Green</span> | `MET-CAL-02-BSS-OOT` |
| CAL-05 | Calibration-in-the-large (A/E) | oot | 1.000 | [0.966, 1.035] | <span class="rag rag-green">Green</span> | `MET-CAL-05-AE_RATIO-OOT` |
| CAL-05 | Calibration slope | oot | 0.990 | [0.934, 1.046] | <span class="rag rag-green">Green</span> | `MET-CAL-05-SLOPE-OOT` |
| CAL-04 | Jeffreys test: section summary | oot | 0.000 | — | <span class="rag rag-green">Green</span> | `MET-CAL-04-RED_GRADES-OOT` |
| CAL-04 | Jeffreys test: portfolio | oot · portfolio | 0.497 | — | <span class="rag rag-green">Green</span> | `MET-CAL-04-JEFFREYS_PVALUE-PORTFOLIO-OOT` |
| CAL-04 | Jeffreys test: grade G1 | oot · G1 | 1.000 | — | <span class="rag rag-green">Green</span> | `MET-CAL-04-JEFFREYS_PVALUE-G1-OOT` |
| CAL-04 | Jeffreys test: grade G2 | oot · G2 | 1.000 | — | <span class="rag rag-green">Green</span> | `MET-CAL-04-JEFFREYS_PVALUE-G2-OOT` |
| CAL-04 | Jeffreys test: grade G3 | oot · G3 | 1.000 | — | <span class="rag rag-green">Green</span> | `MET-CAL-04-JEFFREYS_PVALUE-G3-OOT` |
| CAL-04 | Jeffreys test: grade G4 | oot · G4 | 1.000 | — | <span class="rag rag-green">Green</span> | `MET-CAL-04-JEFFREYS_PVALUE-G4-OOT` |
| CAL-04 | Jeffreys test: grade G5 | oot · G5 | 1.000 | — | <span class="rag rag-green">Green</span> | `MET-CAL-04-JEFFREYS_PVALUE-G5-OOT` |
| CAL-04 | Jeffreys test: grade G6 | oot · G6 | 1.000 | — | <span class="rag rag-green">Green</span> | `MET-CAL-04-JEFFREYS_PVALUE-G6-OOT` |
| CAL-04 | Jeffreys test: grade G7 | oot · G7 | 1.000 | — | <span class="rag rag-green">Green</span> | `MET-CAL-04-JEFFREYS_PVALUE-G7-OOT` |
| CAL-04 | Jeffreys test: grade G8 | oot · G8 | 1.000 | — | <span class="rag rag-green">Green</span> | `MET-CAL-04-JEFFREYS_PVALUE-G8-OOT` |
| CAL-04 | Jeffreys test: grade G9 | oot · G9 | 0.074 | — | <span class="rag rag-green">Green</span> | `MET-CAL-04-JEFFREYS_PVALUE-G9-OOT` |
| CAL-04 | Jeffreys test: grade G10 | oot · G10 | 1.000 | — | <span class="rag rag-green">Green</span> | `MET-CAL-04-JEFFREYS_PVALUE-G10-OOT` |
| CAL-01 | Hosmer-Lemeshow test (information only) | oot | 0.229 | — | <span class="rag rag-na">N/A</span> | `MET-CAL-01-HL_PVALUE-OOT` |

## 8. Stability

| Test | Metric | Split / group | Value | 95% CI | RAG | Evidence |
|---|---|---|---|---|---|---|
| STAB-01 | Population stability index (score) | holdout | 0.003 | [0.002, 0.008] | <span class="rag rag-green">Green</span> | `MET-STAB-01-PSI-HOLDOUT` |
| STAB-01 | Population stability index (score) | oot | 0.153 | [0.131, 0.179] | <span class="rag rag-amber">Amber</span> | `MET-STAB-01-PSI-OOT` |
| STAB-02 | Characteristic stability index: W_DLQ_CUR | oot · W_DLQ_CUR | 0.105 | [0.087, 0.127] | <span class="rag rag-amber">Amber</span> | `MET-STAB-02-CSI-W_DLQ_CUR-OOT` |
| STAB-02 | Characteristic stability index: W_DLQ_MAX5 | oot · W_DLQ_MAX5 | 0.137 | [0.115, 0.160] | <span class="rag rag-amber">Amber</span> | `MET-STAB-02-CSI-W_DLQ_MAX5-OOT` |
| STAB-02 | Characteristic stability index: W_DLQ_CNT6 | oot · W_DLQ_CNT6 | 0.178 | [0.154, 0.204] | <span class="rag rag-amber">Amber</span> | `MET-STAB-02-CSI-W_DLQ_CNT6-OOT` |
| STAB-02 | Characteristic stability index: W_REV_CNT6 | oot · W_REV_CNT6 | 0.012 | [0.007, 0.020] | <span class="rag rag-green">Green</span> | `MET-STAB-02-CSI-W_REV_CNT6-OOT` |
| STAB-02 | Characteristic stability index: W_NOUSE_CNT6 | oot · W_NOUSE_CNT6 | 0.057 | [0.044, 0.071] | <span class="rag rag-green">Green</span> | `MET-STAB-02-CSI-W_NOUSE_CNT6-OOT` |
| STAB-02 | Characteristic stability index: W_PIF_CNT6 | oot · W_PIF_CNT6 | 0.062 | [0.048, 0.076] | <span class="rag rag-green">Green</span> | `MET-STAB-02-CSI-W_PIF_CNT6-OOT` |
| STAB-02 | Characteristic stability index: W_UTIL_M1 | oot · W_UTIL_M1 | 0.165 | [0.144, 0.188] | <span class="rag rag-amber">Amber</span> | `MET-STAB-02-CSI-W_UTIL_M1-OOT` |
| STAB-02 | Characteristic stability index: W_PAYR_M1 | oot · W_PAYR_M1 | 0.142 | [0.124, 0.165] | <span class="rag rag-amber">Amber</span> | `MET-STAB-02-CSI-W_PAYR_M1-OOT` |
| STAB-02 | Characteristic stability index: W_LIMIT_BAL | oot · W_LIMIT_BAL | 0.086 | [0.069, 0.104] | <span class="rag rag-green">Green</span> | `MET-STAB-02-CSI-W_LIMIT_BAL-OOT` |
| STAB-02 | Characteristic stability index: W_PAYAMT_AVG3 | oot · W_PAYAMT_AVG3 | 0.030 | [0.021, 0.041] | <span class="rag rag-green">Green</span> | `MET-STAB-02-CSI-W_PAYAMT_AVG3-OOT` |
| STAB-02 | Characteristic stability index: W_AGE | oot · W_AGE | 0.100 | [0.083, 0.121] | <span class="rag rag-green">Green</span> | `MET-STAB-02-CSI-W_AGE-OOT` |
| STAB-02 | Characteristic stability index: W_BAL_GRW3 | oot · W_BAL_GRW3 | 0.010 | [0.005, 0.017] | <span class="rag rag-green">Green</span> | `MET-STAB-02-CSI-W_BAL_GRW3-OOT` |

## 9. Sensitivity and explainability

| Test | Metric | Split / group | Value | 95% CI | RAG | Evidence |
|---|---|---|---|---|---|---|
| SENS-02 | Monotonicity under worsened delinquency | holdout | 54.000 | — | <span class="rag rag-red">Red</span> | `MET-SENS-02-ACCOUNTS_PD_FELL-HOLDOUT` |

## 10. Benchmarking

| Test | Metric | Split / group | Value | 95% CI | RAG | Evidence |
|---|---|---|---|---|---|---|
| BENCH-01 | Gradient-boosting challenger: AUC difference (challenger minus champion) | holdout | 0.014 | [0.005, 0.022] | <span class="rag rag-green">Green</span> | `MET-BENCH-01-DELTA_AUC-HOLDOUT` |

## 11. Fairness and customer outcomes

| Test | Metric | Split / group | Value | 95% CI | RAG | Evidence |
|---|---|---|---|---|---|---|
| FAIR-04 | Adverse impact ratio: AGE_BAND=&lt;25 | AGE_BAND=&lt;25 | 0.752 | [0.721, 0.781] | <span class="rag rag-red">Red</span> | `MET-FAIR-04-AIR-AGE_BAND-LT25` |
| FAIR-04 | Adverse impact ratio: AGE_BAND=25-34 | AGE_BAND=25-34 | 0.992 | [0.974, 1.010] | <span class="rag rag-green">Green</span> | `MET-FAIR-04-AIR-AGE_BAND-25-34` |
| FAIR-04 | Adverse impact ratio: AGE_BAND=35-44 (reference) | AGE_BAND=35-44 | 1.000 | — | <span class="rag rag-na">N/A</span> | `MET-FAIR-04-AIR-AGE_BAND-35-44` |
| FAIR-04 | Adverse impact ratio: AGE_BAND=45-54 | AGE_BAND=45-54 | 0.921 | [0.896, 0.945] | <span class="rag rag-green">Green</span> | `MET-FAIR-04-AIR-AGE_BAND-45-54` |
| FAIR-04 | Adverse impact ratio: AGE_BAND=55+ | AGE_BAND=55+ | 0.812 | [0.767, 0.858] | <span class="rag rag-amber">Amber</span> | `MET-FAIR-04-AIR-AGE_BAND-55PLUS` |
| FAIR-02 | Equal opportunity difference by AGE_BAND | AGE_BAND | 0.161 | [0.138, 0.185] | <span class="rag rag-red">Red</span> | `MET-FAIR-02-EOD-AGE_BAND` |
| FAIR-05 | Observed/expected defaults: AGE_BAND=&lt;25 | AGE_BAND=&lt;25 | 0.926 | [0.881, 0.974] | <span class="rag rag-green">Green</span> | `MET-FAIR-05-OE_RATIO-AGE_BAND-LT25` |
| FAIR-05 | AUC gap: AGE_BAND=&lt;25 | AGE_BAND=&lt;25 | 0.009 | [-0.012, 0.029] | <span class="rag rag-green">Green</span> | `MET-FAIR-05-AUC_GAP-AGE_BAND-LT25` |
| FAIR-05 | Observed/expected defaults: AGE_BAND=25-34 | AGE_BAND=25-34 | 0.989 | [0.959, 1.021] | <span class="rag rag-green">Green</span> | `MET-FAIR-05-OE_RATIO-AGE_BAND-25-34` |
| FAIR-05 | AUC gap: AGE_BAND=25-34 | AGE_BAND=25-34 | 4.40e-05 | [-0.007, 0.007] | <span class="rag rag-green">Green</span> | `MET-FAIR-05-AUC_GAP-AGE_BAND-25-34` |
| FAIR-05 | Observed/expected defaults: AGE_BAND=35-44 | AGE_BAND=35-44 | 1.043 | [1.008, 1.078] | <span class="rag rag-green">Green</span> | `MET-FAIR-05-OE_RATIO-AGE_BAND-35-44` |
| FAIR-05 | AUC gap: AGE_BAND=35-44 | AGE_BAND=35-44 | 2.80e-04 | [-0.010, 0.010] | <span class="rag rag-green">Green</span> | `MET-FAIR-05-AUC_GAP-AGE_BAND-35-44` |
| FAIR-05 | Observed/expected defaults: AGE_BAND=45-54 | AGE_BAND=45-54 | 1.027 | [0.980, 1.077] | <span class="rag rag-green">Green</span> | `MET-FAIR-05-OE_RATIO-AGE_BAND-45-54` |
| FAIR-05 | AUC gap: AGE_BAND=45-54 | AGE_BAND=45-54 | 0.005 | [-0.010, 0.022] | <span class="rag rag-green">Green</span> | `MET-FAIR-05-AUC_GAP-AGE_BAND-45-54` |
| FAIR-05 | Observed/expected defaults: AGE_BAND=55+ | AGE_BAND=55+ | 0.981 | [0.897, 1.065] | <span class="rag rag-green">Green</span> | `MET-FAIR-05-OE_RATIO-AGE_BAND-55PLUS` |
| FAIR-05 | AUC gap: AGE_BAND=55+ | AGE_BAND=55+ | -0.004 | [-0.036, 0.028] | <span class="rag rag-green">Green</span> | `MET-FAIR-05-AUC_GAP-AGE_BAND-55PLUS` |
| FAIR-04 | Adverse impact ratio: AGE_BAND=&lt;25 | holdout · AGE_BAND=&lt;25 | 0.760 | [0.696, 0.826] | <span class="rag rag-amber">Amber</span> | `MET-FAIR-04-AIR-AGE_BAND-LT25-HOLDOUT` |
| FAIR-04 | Adverse impact ratio: AGE_BAND=25-34 | holdout · AGE_BAND=25-34 | 1.006 | [0.971, 1.045] | <span class="rag rag-green">Green</span> | `MET-FAIR-04-AIR-AGE_BAND-25-34-HOLDOUT` |
| FAIR-04 | Adverse impact ratio: AGE_BAND=35-44 (reference) | holdout · AGE_BAND=35-44 | 1.000 | — | <span class="rag rag-na">N/A</span> | `MET-FAIR-04-AIR-AGE_BAND-35-44-HOLDOUT` |
| FAIR-04 | Adverse impact ratio: AGE_BAND=45-54 | holdout · AGE_BAND=45-54 | 0.940 | [0.892, 0.992] | <span class="rag rag-green">Green</span> | `MET-FAIR-04-AIR-AGE_BAND-45-54-HOLDOUT` |
| FAIR-04 | Adverse impact ratio: AGE_BAND=55+ | holdout · AGE_BAND=55+ | 0.855 | [0.767, 0.947] | <span class="rag rag-amber">Amber</span> | `MET-FAIR-04-AIR-AGE_BAND-55PLUS-HOLDOUT` |
| FAIR-04 | Adverse impact ratio: SEX=female | SEX=female | 1.070 | [1.051, 1.089] | <span class="rag rag-green">Green</span> | `MET-FAIR-04-AIR-SEX-FEMALE` |
| FAIR-04 | Adverse impact ratio: SEX=male (reference) | SEX=male | 1.000 | — | <span class="rag rag-na">N/A</span> | `MET-FAIR-04-AIR-SEX-MALE` |
| FAIR-03 | Disparate impact ratio by SEX | SEX | 0.935 | [0.918, 0.951] | <span class="rag rag-green">Green</span> | `MET-FAIR-03-DIR-SEX` |
| FAIR-07 | Direct use as an input: SEX | SEX | 0.000 | — | <span class="rag rag-green">Green</span> | `MET-FAIR-07-DIRECT_USE-SEX` |
| FAIR-07 | Direct use as an input: W_AGE | W_AGE | 1.000 | — | <span class="rag rag-amber">Amber</span> | `MET-FAIR-07-DIRECT_USE-W_AGE` |
| FAIR-07 | Direct use as an input: MARRIAGE | MARRIAGE | 0.000 | — | <span class="rag rag-green">Green</span> | `MET-FAIR-07-DIRECT_USE-MARRIAGE` |
| FAIR-07 | Direct use as an input: EDUCATION | EDUCATION | 0.000 | — | <span class="rag rag-green">Green</span> | `MET-FAIR-07-DIRECT_USE-EDUCATION` |
| FAIR-LDA | Refit without W_AGE: change in Gini | holdout · W_AGE | -4.66e-04 | [-0.003, 0.002] | <span class="rag rag-na">N/A</span> | `MET-FAIR-LDA-DELTA_GINI-W_AGE-HOLDOUT` |
| FAIR-LDA | Refit without W_AGE: change in approval-rate ratio by AGE_BAND | holdout · W_AGE | 0.035 | [0.012, 0.054] | <span class="rag rag-na">N/A</span> | `MET-FAIR-LDA-DELTA_APPROVAL_RATIO-W_AGE-HOLDOUT` |
| PMA-IMPACT | Decisions flipped by PMA | PMA | 897.000 | — | <span class="rag rag-na">N/A</span> | `MET-PMA-IMPACT-DECISIONS_FLIPPED-PMA` |
| PMA-IMPACT | Approval-rate change from PMA | PMA | -0.030 | — | <span class="rag rag-na">N/A</span> | `MET-PMA-IMPACT-APPROVAL_RATE_CHANGE-PMA` |

Fairness testing indicates that the protected attribute variable W_AGE is directly used as a model input with a coefficient of 0.4490[^13], which is recorded as Medium finding F-09 [^13] [^14]. Equal opportunity difference by age band reached 0.161[^15], leading to High finding F-02 [^15]. Adverse impact ratio testing triggered High finding F-01 due to flagged results across age band categories [^16] [^17]. Refitting the model without W_AGE shows a change in approval-rate ratio by age band of 0.035[^18] and a Gini change of -0.000[^19] [^18] [^19]. Remediation of these findings is necessary to ensure fairness supports SS1/23 evidence [^1].

**Owner input required.**

- FAIR-07 Direct use as an input: W_AGE: Supply the Equality Act 2010 Sch. 3 para 20A evidence for using age: the risk assessment it supports and the reliable data source behind it.

## 12. Limitations, adjustments, findings and monitoring

High severity documentation drift findings F-12, F-13, F-14, and F-17 identify significant gaps regarding decision cutoff policy, post-model adjustments, override governance, and tier classification for this Tier 1[^20] scorecard [^20] [^2]. Medium severity documentation drift findings F-11, F-15, and F-16 address incomplete specifications of model variables, approved business uses, and documented limitations [^3]. Additionally, evaluating the synthetic shift M1 out-of-time sample yields a population stability index of 0.153[^11], demonstrating performance limitations under distribution shifts [^11]. Addressing these governance and documentation limitations will ensure model management supports SS1/23 evidence [^1].

**Not tested in this run.** These checks could not reach a result or are outside the prototype's scope; the
opinion does not cover them.

- FAIR-06 proxy detection (a feature that stands in for a protected characteristic) is not built
- Intersectional fairness (combinations of characteristics) is not built
- Sensitivity tests other than SENS-02 (SENS-01, SENS-03, SENS-04) and stress tests are not built
- CAL-02 compared with the challenger model (Brier skill gap) is in the toolkit but not wired in this build
- EXPL-02 WoE monotonicity (bins ordered by risk) is in the toolkit but not wired in this build


### Findings

| ID | Severity | Finding | SS1/23 | Status | Recommendation |
|---|---|---|---|---|---|
| F-01 | High | **FAIR-04 · 4 results flagged**: Flagged: Adverse impact ratio: AGE_BAND=<25 (High); Adverse impact ratio: AGE_BAND=55+ (Medium); Adverse impact ratio: AGE_BAND=<25 · holdout (Medium); Adverse impact ratio: AGE_BAND=55+ · holdout (Medium) | SS-3.2b | confirmed | Investigate the result and record the remediation, or the rationale for accepting it: a plan within 90 days, with an interim control. |
| F-02 | High | **FAIR-02 · Equal opportunity difference by AGE_BAND**: FAIR-02 · Equal opportunity difference by AGE_BAND | SS-3.2b | confirmed | Investigate the result and record the remediation, or the rationale for accepting it: a plan within 90 days, with an interim control. |
| F-03 | High | **SENS-02 · Monotonicity under worsened delinquency**: SENS-02 · Monotonicity under worsened delinquency | SS-3.3b2 | confirmed | Investigate the result and record the remediation, or the rationale for accepting it: a plan within 90 days, with an interim control. |
| F-04 | Medium | **DISC-01 · Gini**: DISC-01 · Gini | SS-3.3b1 | confirmed | Investigate the result and record the remediation, or the rationale for accepting it: within 180 days. |
| F-05 | Medium | **BT-01 · Out-of-sample back-test: relative Gini drop (dev to holdout)**: BT-01 · Out-of-sample back-test: relative Gini drop (dev to holdout) | SS-3.3b1 | confirmed | Investigate the result and record the remediation, or the rationale for accepting it: within 180 days. |
| F-06 | Medium | **STAB-01 · Population stability index (score)**: STAB-01 · Population stability index (score) | SS-4.4 | confirmed | Investigate the result and record the remediation, or the rationale for accepting it: within 180 days. |
| F-07 | Medium | **STAB-02 · 5 results flagged**: Flagged: Characteristic stability index: W_DLQ_CUR · oot (Medium); Characteristic stability index: W_DLQ_MAX5 · oot (Medium); Characteristic stability index: W_DLQ_CNT6 · oot (Medium); Characteristic stability index: W_UTIL_M1 · oot (Medium); Characteristic stability index: W_PAYR_M1 · oot (Medium) | SS-4.4 | confirmed | Investigate the result and record the remediation, or the rationale for accepting it: within 180 days. |
| F-08 | Medium | **EXPL-01 · 6 results flagged**: Flagged: Information value: W_DLQ_CUR · dev (Medium); Information value: W_DLQ_MAX5 · dev (Medium); Information value: W_DLQ_CNT6 · dev (Medium); Information value: W_NOUSE_CNT6 · dev (Medium); Information value: W_AGE · dev (Medium); Information value: W_BAL_GRW3 · dev (Medium) | SS-4.2a | confirmed | Investigate the result and record the remediation, or the rationale for accepting it: within 180 days. |
| F-09 | Medium | **FAIR-07 · Direct use as an input: W_AGE**: FAIR-07 · Direct use as an input: W_AGE | SS-3.2b | confirmed | Investigate the result and record the remediation, or the rationale for accepting it: within 180 days. |
| F-10 | Medium | **BT-02 synthetic**: No genuine out-of-time data: the OOT sample is a synthetic covariate shift. | SS-3.3b1 | confirmed | Investigate the result and record the remediation, or the rationale for accepting it: within 180 days. |
| F-11 | Medium | **Documentation drift: variables**: Documentation drift (variables): compare the document evidence [^25] with the code evidence [^26] | SS-3.5a, SS-3.1, SS-3.5b | confirmed | The model owner decides whether the code or the document reflects the approved model, corrects the other and records the approval (a material change also needs validation): within 180 days. |
| F-12 | High | **Documentation drift: cutoff**: Documentation drift (cutoff): compare the document evidence [^27] with the code evidence 520[^28] | SS-3.5a, SS-3.4 | confirmed | The model owner decides whether the code or the document reflects the approved model, corrects the other and records the approval (a material change also needs validation): a plan within 90 days, with an interim control. |
| F-13 | High | **Documentation drift: adjustment**: Documentation drift (adjustment): compare the document evidence [^27] with the code evidence [^29] | SS-3.5a, SS-5.1, SS-3.4, SS-3.5b | confirmed | Record the post-model adjustment as unapproved. The model owner then either removes it through change control, with its impact on decisions assessed and approved, or justifies it with results with and without it, its approval and a review or expiry date; the independent validator reviews either outcome: a plan within 90 days, with an interim control. |
| F-14 | High | **Documentation drift: override**: Documentation drift (override): compare the document evidence [^27] with the code evidence [^30] | SS-3.5a, SS-3.4 | confirmed | Record the override rules as unapproved. The model owner then either removes them through change control, with their impact on decisions assessed and approved, or documents and justifies them: who may override, on what grounds, how each override is approved and how overrides are monitored; the independent validator reviews either outcome: a plan within 90 days, with an interim control. |
| F-15 | Medium | **Documentation drift: use**: Documentation drift (use): compare the document evidence [^31] with the code evidence [^32] | SS-3.5a, SS-1.2c1, SS-5.3 | confirmed | Escalate this use to model risk management: the model owner either has the model approved and validated for it and recorded in the inventory, or stops it; until then it is recorded as an exception: within 180 days. |
| F-16 | Medium | **Documentation drift: limitation**: Documentation drift (limitation): compare the document evidence [^33] with the code evidence [^26] | SS-3.5a, SS-1.2c2, SS-3.1c | confirmed | The model owner decides whether the code or the document reflects the approved model, corrects the other and records the approval (a material change also needs validation): within 180 days. |
| F-17 | High | **Documentation drift: tier**: Documentation drift (tier): compare the document evidence [^34] with the code evidence Tier 1[^20] | SS-3.5a, SS-1.3a, SS-1.3e | confirmed | The model owner decides whether the code or the document reflects the approved model, corrects the other and records the approval (a material change also needs validation): a plan within 90 days, with an interim control. |


---

## Appendix A · SS1/23 coverage

Coverage 62% = Evidenced ÷ (all items − N/A − out of factory scope) = 16 ÷ 26. Out of factory scope: 19 items (firm-level governance). Coverage and test RAG are separate: a Red test can be fully evidenced.

| ID | Clause | Requirement | Coverage | Note | Evidence |
|---|---|---|---|---|---|
| SS-1.1 | 1.1(a) | Use the PRA model definition to set MRM scope; qualitative outputs count | Out of factory scope | Firm-level MRM scoping. The factory ingests artefacts the firm has already declared as models (model.yaml); model-or-not triage is not built. |  |
| SS-1.1b | 1.1(b)–(c) | Complex deterministic rules that are not models still need documented controls | Out of factory scope | A DQM register is a firm-level control. Decision rules found in code are reported as drift findings and documented in D5 and D8. |  |
| SS-1.2a | 1.2(a)–(b) | Complete firm-wide inventory covering models in use, in development and decommissioned, with interdependencies | Out of factory scope | The firm-wide inventory is a firm process. The factory writes one inventory record per model it processes, confirmed at G1. |  |
| SS-1.2c1 | 1.2(c)(i) | Purpose, product, intended vs actual use, operating boundaries | Partial | open OWNER INPUT | `DOC-GEN-D2-PURPOSE-USE` |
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
| SS-3.1 | 3.1(a)–(b) | Clear purpose and design objectives; technique backed by research or practice; compared with alternatives | Evidenced |  | `CODE-MODEL-STATEMENT`, `DOC-GEN-D2-PURPOSE-USE`, `MET-BENCH-01-DELTA_AUC-HOLDOUT` |
| SS-3.1c | 3.1(c) | Communicate merits, limitations and sensitivities | Evidenced |  | `DOC-GEN-D8-LIMITATIONS-ASSUMPTIONS`, `MET-SENS-02-ACCOUNTS_PD_FELL-HOLDOUT` |
| SS-3.2a | 3.2(a),(c) | Data suitable and representative; if not, assess the impact and reflect it in the tier | Evidenced |  | `DATA-PROFILE-EVENT-RATE`, `DATA-PROFILE-EVENT-RATE-DEV`, `DATA-PROFILE-EVENT-RATE-HOLDOUT`, `DATA-PROFILE-EVENT-RATE-OOT`, `DATA-PROFILE-GROUPS-PRESENT`, `DATA-PROFILE-ROWS` … |
| SS-3.2b | 3.2(b) | No inappropriate bias in the data; data use meets privacy requirements | Partial | open OWNER INPUT | `DATA-PROFILE-GROUPS-PRESENT`, `MET-FAIR-02-EOD-AGE_BAND`, `MET-FAIR-03-DIR-SEX`, `MET-FAIR-04-AIR-AGE_BAND-25-34`, `MET-FAIR-04-AIR-AGE_BAND-25-34-HOLDOUT`, `MET-FAIR-04-AIR-AGE_BAND-35-44` … |
| SS-3.2d | 3.2(d)–(e) | Data adjustments and proxies documented, validated and recorded in the inventory; alternative data recorded | Evidenced |  | `DATA-DICT` |
| SS-3.3a | 3.3(a), 3.5(b)(iii) | Clear quality tests; outline of the monitoring pack | Evidenced |  | `MET-CAL-01-HL_PVALUE-DEV`, `MET-CAL-02-BRIER-DEV`, `MET-CAL-02-BSS-DEV`, `MET-CAL-04-JEFFREYS_PVALUE-G1-DEV`, `MET-CAL-04-JEFFREYS_PVALUE-G10-DEV`, `MET-CAL-04-JEFFREYS_PVALUE-G2-DEV` … |
| SS-3.3b1 | 3.3(b)(i) | Backward-looking tests across a range of conditions | Evidenced |  | `MET-BENCH-01-DELTA_AUC-HOLDOUT`, `MET-BT-01-RELATIVE_GINI_DROP-HOLDOUT`, `MET-BT-02-RELATIVE_GINI_DROP-OOT`, `MET-CAL-01-HL_PVALUE-HOLDOUT`, `MET-CAL-01-HL_PVALUE-OOT`, `MET-CAL-02-BRIER-HOLDOUT` … |
| SS-3.3b2 | 3.3(b)(ii) | Forward-looking scenarios; sensitivity analysis to set operating boundaries | Partial | Only SENS-02 (monotonicity) is in the MVP; SENS-01, SENS-03, SENS-04 and STRESS-01 are cut (D-014). | `MET-SENS-02-ACCOUNTS_PD_FELL-HOLDOUT` |
| SS-3.3b3 | 3.3(b)(iii) | Comparison with challenger models | Evidenced |  | `MET-BENCH-01-DELTA_AUC-HOLDOUT` |
| SS-3.3c | 3.3(c) | Material change: parallel outcomes analysis of before vs after against actual outcomes | Evidenced |  | `PAR-A-L0`, `PAR-A-L2`, `PAR-A-L3`, `PAR-A-L4`, `PAR-A-STATUS`, `PAR-B-IT1-DIAGNOSIS` … |
| SS-3.4 | 3.4(a)–(g) | Expert-judgement adjustments justified, recorded in the inventory and governed | Partial | open documentation drift, DRIFT-03 (adjustment), DRIFT-04 (override): the document and the code disagree until the owner resolves it | `CODE-ADJ-1`, `CODE-CONST-CUTOFF` |
| SS-3.5a | 3.5(a) | A third party could understand the model and replicate its estimates | Evidenced |  | `DOC-GEN-D9-DRIFT`, `PAR-B-L1`, `PAR-HELDOUT-L1` |
| SS-3.5b | 3.5(b)(i)–(iv) | Documentation covers data, methodology, performance tests, limitations and expert judgement | Evidenced |  | `CODE-MODEL-STATEMENT`, `DOC-GEN-D4-METHOD-MODEL` |
| SS-3.6 | 3.6(a)–(b) | Tested systems with quality and change control; implementation test results documented | Evidenced |  | `TEST-FACTORY-COMMIT`, `TEST-LOCKFILE-SHA256`, `TEST-PARITY-SUITE`, `TEST-PORT-SHA256-RUN-A`, `TEST-PORT-SHA256-RUN-B`, `TEST-SANDBOX-ISOLATION` |
| SS-4.1 | 4.1(a)–(e) | Objective validation, independent of developers and owners | Partial | sign-offs scripted (test fixture): the names are placeholders | `APPROVAL-G4-FINDINGS-CONFIRMED`, `APPROVAL-G4-FINDINGS-CRITICAL`, `APPROVAL-G4-FINDINGS-HIGH`, `APPROVAL-G4-FINDINGS-LOW`, `APPROVAL-G4-FINDINGS-MEDIUM`, `APPROVAL-G4-FINDINGS-OBSERVATION` … |
| SS-4.2a | 4.2(a)(i)–(iii) | Review all components and conceptual soundness; critically analyse development evidence and data | Evidenced |  | `MET-EXPL-01-IV-W_AGE-DEV`, `MET-EXPL-01-IV-W_BAL_GRW3-DEV`, `MET-EXPL-01-IV-W_DLQ_CNT6-DEV`, `MET-EXPL-01-IV-W_DLQ_CUR-DEV`, `MET-EXPL-01-IV-W_DLQ_MAX5-DEV`, `MET-EXPL-01-IV-W_LIMIT_BAL-DEV` … |
| SS-4.2a4 | 4.2(a)(iv) | Evaluate qualitative judgements | Out of factory scope | A judgement of the named human validator. The factory lists the adjustments and OWNER INPUT items and records the IV's disposition at G4. |  |
| SS-4.2a5 | 4.2(a)(v) | Additional testing; review the developer's sensitivity analysis | Evidenced |  | `MET-BENCH-01-DELTA_AUC-HOLDOUT`, `MET-BT-01-RELATIVE_GINI_DROP-HOLDOUT`, `MET-BT-02-RELATIVE_GINI_DROP-OOT`, `MET-CAL-01-HL_PVALUE-DEV`, `MET-CAL-01-HL_PVALUE-HOLDOUT`, `MET-CAL-01-HL_PVALUE-OOT` … |
| SS-4.2b | 4.2(b) | Depth of review set by tier | Out of factory scope | Tier-based test profiles are not built (D-014): every model receives the same core suite, which is the Tier 1 depth for the metrics in scope. |  |
| SS-4.3 | 4.3(a)(i)–(iii) | Verify inputs; code that is accurate, controlled and auditable; reporting outputs | Evidenced |  | `MET-DQ-01-COLUMNS_WITH_ISSUES`, `PAR-A-L0`, `PAR-A-L2`, `PAR-A-L3`, `PAR-A-L4`, `PAR-A-STATUS` … |
| SS-4.4 | 4.4(a)–(e) | Monitor against development thresholds using benchmarking, sensitivity, override analysis and parallel outcomes; frequency set by tier | Out of factory scope | The Monitor stage is cut (D-014). Supporting artefact: the monitoring pack in documentation section D6. |  |
| SS-4.5 | 4.5(a)–(b) | Periodic revalidation at a tier-based frequency | Out of factory scope | Revalidation scheduling is a firm process. Supporting artefact: the report states the next revalidation date from the tier. |  |
| SS-5.1 | 5.1(a)–(g) | PMAs governed; results reported with and without PMAs; independent review | Partial | open documentation drift, DRIFT-03 (adjustment): the document and the code disagree until the owner resolves it | `CODE-CONST-PMA_F`, `MET-PMA-IMPACT-APPROVAL_RATE_CHANGE-PMA`, `MET-PMA-IMPACT-DECISIONS_FLIPPED-PMA` |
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
| `APPROVAL-G4-FINDINGS-CONFIRMED` | APPROVAL | Findings confirmed or edited by the independent validator at G4 | 17 | findings.json |
| `APPROVAL-G4-FINDINGS-CRITICAL` | APPROVAL | Critical findings confirmed at G4 | 0 | findings.json |
| `APPROVAL-G4-FINDINGS-HIGH` | APPROVAL | High findings confirmed at G4 | 7 | findings.json |
| `APPROVAL-G4-FINDINGS-LOW` | APPROVAL | Low findings confirmed at G4 | 0 | findings.json |
| `APPROVAL-G4-FINDINGS-MEDIUM` | APPROVAL | Medium findings confirmed at G4 | 10 | findings.json |
| `APPROVAL-G4-FINDINGS-OBSERVATION` | APPROVAL | Observation findings confirmed at G4 | 0 | findings.json |
| `APPROVAL-G4-IV-1` | APPROVAL | G4 approve by Demo Validator (independent validator) | Demo Validator · approve | audit log |
| `CODE-ADJ-1` | CODE | Adjustment to PD or score | PD_ADJ = min(PD * &amp;PMA_F, 0.9999); | code/m1_pd_scorecard.sas#L52 |
| `CODE-CMP-1` | CODE | Threshold or cut-off comparison | if      SCORE &gt;= 560 then BAND = 'A'; | code/m1_pd_scorecard.sas#L54 |
| `CODE-CMP-2` | CODE | Threshold or cut-off comparison | else if SCORE &gt;= 540 then BAND = 'B'; | code/m1_pd_scorecard.sas#L55 |
| `CODE-CMP-3` | CODE | Threshold or cut-off comparison | else if SCORE &gt;= 520 then BAND = 'C'; | code/m1_pd_scorecard.sas#L56 |
| `CODE-CMP-4` | CODE | Threshold or cut-off comparison | else if SCORE &gt;= 500 then BAND = 'D'; | code/m1_pd_scorecard.sas#L57 |
| `CODE-CMP-5` | CODE | Threshold or cut-off comparison | else if SCORE &gt;= 480 then BAND = 'E'; | code/m1_pd_scorecard.sas#L58 |
| `CODE-CMP-6` | CODE | Threshold or cut-off comparison | if SCORE &gt;= &amp;CUTOFF then DECISION = 'APPROVE'; else DECISION = 'DECLINE'; | code/m1_pd_scorecard.sas#L60 |
| `CODE-CMP-7` | CODE | Threshold or cut-off comparison | if LIMIT_BAL &gt;= 500000 and DECISION = 'DECLINE' and DLQ_CUR &lt; 2 and SCORE &gt;= &amp;CUTOFF - 15 | code/m1_pd_scorecard.sas#L62 |
| `CODE-CONST-CUTOFF` | CODE | Constant CUTOFF in the code: %let CUTOFF = 520; | 520 | code/m1_pd_scorecard.sas#L10 |
| `CODE-CONST-FACTOR` | CODE | Constant FACTOR in the code: %let FACTOR = 28.8539; | 28.8539 | code/m1_pd_scorecard.sas#L8 |
| `CODE-CONST-MODVARS` | CODE | Constant MODVARS in the code: %let MODVARS = W_DLQ_CUR W_DLQ_MAX5 W_DLQ_CNT6 W_REV_CNT6 W_NOUSE_CNT6 W_PIF_CNT6 W_UTIL_M1 W_PAYR_M1 W_LIMIT_BAL W_PAYA | %let MODVARS = W_DLQ_CUR W_DLQ_MAX5 W_DLQ_CNT6 W_REV_CNT6 W_NOUSE_CNT6 W_PIF_CNT6 W_UTIL_M1 W_PAYR_M1 W_LIMIT_BAL W_PAYAMT_AVG3 W_AGE W_BAL_GRW3; | code/m1_pd_scorecard.sas#L12-L13 |
| `CODE-CONST-N` | CODE | Constant N in the code: %let N = %sysfunc(countw(&amp;EDGES, %str( ))); | %let N = %sysfunc(countw(&amp;EDGES, %str( ))); | code/m1_woe_bins.sas#L4 |
| `CODE-CONST-OFFSET` | CODE | Constant OFFSET in the code: %let OFFSET = 487.1229; | 487.1229 | code/m1_pd_scorecard.sas#L9 |
| `CODE-CONST-OUT` | CODE | Constant OUT in the code: %let OUT = &amp;ROOT/out; | %let OUT = &amp;ROOT/out; | code/m1_pd_scorecard.sas#L7 |
| `CODE-CONST-PMA_F` | CODE | Constant PMA_F in the code: %let PMA_F = 1.15; | 1.15 | code/m1_pd_scorecard.sas#L11 |
| `CODE-CONST-ROOT` | CODE | Constant ROOT in the code: %let ROOT = %sysget(HOME)/m1; | %let ROOT = %sysget(HOME)/m1; | code/m1_pd_scorecard.sas#L6 |
| `CODE-EVENT-OPTION` | CODE | Event option in the modelling call (None = SAS default ordering) | none (default ordering) | code/m1_pd_scorecard.sas#L43 |
| `CODE-FORMULA-1` | CODE | Scoring formula | PD     = 1 / (1 + exp(XB)); | code/m1_pd_scorecard.sas#L51 |
| `CODE-FORMULA-2` | CODE | Scoring formula | PD_ADJ = min(PD * &amp;PMA_F, 0.9999); | code/m1_pd_scorecard.sas#L52 |
| `CODE-FORMULA-3` | CODE | Scoring formula | SCORE  = round(&amp;OFFSET + &amp;FACTOR * log((1 - PD_ADJ) / PD_ADJ), 1); | code/m1_pd_scorecard.sas#L53 |
| `CODE-MODEL-STATEMENT` | CODE | Model statement | model BAD_DEV = &amp;MODVARS; | code/m1_pd_scorecard.sas#L43 |
| `CODE-N-PREDICTORS` | CODE | Number of model inputs in the code | 12 | code/m1_pd_scorecard.sas#L43 |
| `CODE-NOTE-1` | CODE | Maintenance note in a comment | %let PMA_F   = 1.15;                 /* TEMP COVID OVERLAY - REMOVE 31DEC2021 */ | code/m1_pd_scorecard.sas#L11 |
| `CODE-NOTE-2` | CODE | Maintenance note in a comment | /* M1_WOE_BINS.SAS - FROZEN COARSE CLASSING 2018. WOE=LN(%GOOD/%BAD). AGE,BAL_GRW3 ADDED 2021 */ | code/m1_woe_bins.sas#L1 |
| `CODE-OVR-1` | CODE | Override rule | if UTIL_M1 &gt;= 1 and DECISION = 'APPROVE' then do; DECISION = 'DECLINE'; OVR_CODE = 'P01'; end; | code/m1_pd_scorecard.sas#L61 |
| `CODE-OVR-2` | CODE | Override rule | then do; DECISION = 'APPROVE'; OVR_CODE = 'V01'; end;          /* VIP - RISK DIR 2019 */ | code/m1_pd_scorecard.sas#L63 |
| `CODE-PREDICTORS` | CODE | Model inputs used in the code | W_DLQ_CUR, W_DLQ_MAX5, W_DLQ_CNT6, W_REV_CNT6, W_NOUSE_CNT6, W_PIF_CNT6, W_UTIL_M1, W_PAYR_M1, W_LIMIT_BAL, W_PAYAMT_AVG3, W_AGE, W_BAL_GRW3 | code/m1_pd_scorecard.sas#L43 |
| `DATA-COEF-INTERCEPT` | DATA | Legacy coefficient for Intercept | 1.3454 | baseline/coefficients.csv |
| `DATA-COEF-W_AGE` | DATA | Legacy coefficient for W_AGE | 0.4490 | baseline/coefficients.csv |
| `DATA-COEF-W_BAL_GRW3` | DATA | Legacy coefficient for W_BAL_GRW3 | 0.7202 | baseline/coefficients.csv |
| `DATA-COEF-W_DLQ_CNT6` | DATA | Legacy coefficient for W_DLQ_CNT6 | 0.1916 | baseline/coefficients.csv |
| `DATA-COEF-W_DLQ_CUR` | DATA | Legacy coefficient for W_DLQ_CUR | 0.6040 | baseline/coefficients.csv |
| `DATA-COEF-W_DLQ_MAX5` | DATA | Legacy coefficient for W_DLQ_MAX5 | 0.2082 | baseline/coefficients.csv |
| `DATA-COEF-W_LIMIT_BAL` | DATA | Legacy coefficient for W_LIMIT_BAL | 0.1528 | baseline/coefficients.csv |
| `DATA-COEF-W_NOUSE_CNT6` | DATA | Legacy coefficient for W_NOUSE_CNT6 | 0.6949 | baseline/coefficients.csv |
| `DATA-COEF-W_PAYAMT_AVG3` | DATA | Legacy coefficient for W_PAYAMT_AVG3 | 0.6125 | baseline/coefficients.csv |
| `DATA-COEF-W_PAYR_M1` | DATA | Legacy coefficient for W_PAYR_M1 | 0.1651 | baseline/coefficients.csv |
| `DATA-COEF-W_PIF_CNT6` | DATA | Legacy coefficient for W_PIF_CNT6 | 0.1970 | baseline/coefficients.csv |
| `DATA-COEF-W_REV_CNT6` | DATA | Legacy coefficient for W_REV_CNT6 | 0.4114 | baseline/coefficients.csv |
| `DATA-COEF-W_UTIL_M1` | DATA | Legacy coefficient for W_UTIL_M1 | 0.6741 | baseline/coefficients.csv |
| `DATA-DICT` | DATA | Data dictionary supplied with the model | data_dictionary.csv | data_dictionary.csv |
| `DATA-PROFILE-EVENT-RATE` | DATA | Event rate of BAD_FLAG (all rows) | 22.1% | model data |
| `DATA-PROFILE-EVENT-RATE-DEV` | DATA | Event rate in the DEV sample | 20.5% | model data |
| `DATA-PROFILE-EVENT-RATE-HOLDOUT` | DATA | Event rate in the HOLDOUT sample | 20.5% | model data |
| `DATA-PROFILE-EVENT-RATE-OOT` | DATA | Event rate in the OOT sample | 28.6% | model data |
| `DATA-PROFILE-GROUPS-PRESENT` | DATA | Protected or proxy attributes present in the data | SEX, AGE, MARRIAGE, EDUCATION | model data + manifest |
| `DATA-PROFILE-ROWS` | DATA | Rows in the model data | 30,000 | data/prepared/m1_taiwan_prepared.csv |
| `DATA-PROFILE-ROWS-DEV` | DATA | Rows in the DEV sample | 18,000 | model data |
| `DATA-PROFILE-ROWS-HOLDOUT` | DATA | Rows in the HOLDOUT sample | 6,000 | model data |
| `DATA-PROFILE-ROWS-OOT` | DATA | Rows in the OOT sample | 6,000 | model data |
| `DATA-TIER` | DATA | Computed tier (materiality x complexity) | Tier 1 | mrf.schemas.compute_tier |
| `DOC-GEN-D10-OPEN-ITEMS-OWNER` | DOC | Regenerated documentation D10: Open items | Open items | model_doc.md#d10 |
| `DOC-GEN-D2-PURPOSE-USE` | DOC | Regenerated documentation D2: Purpose, scope and use | Purpose, scope and use | model_doc.md#d2 |
| `DOC-GEN-D3-DATA` | DOC | Regenerated documentation D3: Data | Data | model_doc.md#d3 |
| `DOC-GEN-D4-METHOD-MODEL` | DOC | Regenerated documentation D4: Methodology | Methodology | model_doc.md#d4 |
| `DOC-GEN-D8-LIMITATIONS-ASSUMPTIONS` | DOC | Regenerated documentation D8: Limitations and expert judgement | Limitations and expert judgement | model_doc.md#d8 |
| `DOC-GEN-D9-DRIFT` | DOC | Regenerated documentation D9: Documentation drift | Documentation drift | model_doc.md#d9 |
| `DOC-GENERATED-MODEL-DOC-A1` | DOC | Generated model documentation (draft) | — | runs/R-M1-PACK/evidence/DOC-GENERATED-MODEL-DOC-A1.md |
| `DOC-NUM-4-1` | DOC | Number stated in the legacy document (2. Data and target): …t definition.** An account is *bad* if it reaches 90 or more days past due at any… | 90 | docs/legacy_model_doc.md#L44 |
| `DOC-NUM-4-10` | DOC | Number stated in the legacy document (2. Data and target): …n the development sample (3,692 bad accounts) and 20.5% in the holdout.… | 20.5% | docs/legacy_model_doc.md#L57 |
| `DOC-NUM-4-11` | DOC | Number stated in the legacy document (2. Data and target): …o missing values. Repayment status uses the codes -2 (no balance), -1 (paid in ful… | -2 | docs/legacy_model_doc.md#L59 |
| `DOC-NUM-4-12` | DOC | Number stated in the legacy document (2. Data and target): …Repayment status uses the codes -2 (no balance), -1 (paid in full), 0 (revolving,… | -1 | docs/legacy_model_doc.md#L59 |
| `DOC-NUM-4-13` | DOC | Number stated in the legacy document (2. Data and target): …ses the codes -2 (no balance), -1 (paid in full), 0 (revolving, minimum paid) and… | 0 | docs/legacy_model_doc.md#L59 |
| `DOC-NUM-4-14` | DOC | Number stated in the legacy document (2. Data and target): …1 (paid in full), 0 (revolving, minimum paid) and 1 to 9 (months in arrears). Cod… | 1 | docs/legacy_model_doc.md#L59 |
| `DOC-NUM-4-15` | DOC | Number stated in the legacy document (2. Data and target): …id in full), 0 (revolving, minimum paid) and 1 to 9 (months in arrears). Codes -2… | 9 | docs/legacy_model_doc.md#L59 |
| `DOC-NUM-4-16` | DOC | Number stated in the legacy document (2. Data and target): …nimum paid) and 1 to 9 (months in arrears). Codes -2 and 0 are not defined in the… | -2 | docs/legacy_model_doc.md#L59 |
| `DOC-NUM-4-17` | DOC | Number stated in the legacy document (2. Data and target): …aid) and 1 to 9 (months in arrears). Codes -2 and 0 are not defined in the source… | 0 | docs/legacy_model_doc.md#L59 |
| `DOC-NUM-4-2` | DOC | Number stated in the legacy document (2. Data and target): …ches 90 or more days past due at any point in the 12 months after the observation… | 12 | docs/legacy_model_doc.md#L44 |
| `DOC-NUM-4-3` | DOC | Number stated in the legacy document (2. Data and target): …\| Development \| 18,000 \| In-time accounts used to fi… | 18,000 | docs/legacy_model_doc.md#L52 |
| `DOC-NUM-4-4` | DOC | Number stated in the legacy document (2. Data and target): …\| Holdout \| 6,000 \| 25% stratified random sampl… | 6,000 | docs/legacy_model_doc.md#L53 |
| `DOC-NUM-4-5` | DOC | Number stated in the legacy document (2. Data and target): …\| Holdout \| 6,000 \| 25% stratified random sample of t… | 25% | docs/legacy_model_doc.md#L53 |
| `DOC-NUM-4-6` | DOC | Number stated in the legacy document (2. Data and target): …\| Out-of-time \| 6,000 \| Accounts observed from Janu… | 6,000 | docs/legacy_model_doc.md#L54 |
| `DOC-NUM-4-7` | DOC | Number stated in the legacy document (2. Data and target): …\| **Total** \| **30,000** \| \|… | 30,000 | docs/legacy_model_doc.md#L55 |
| `DOC-NUM-4-8` | DOC | Number stated in the legacy document (2. Data and target): …2.5 **Bad rate.** 20.5% in the development sample (3,… | 20.5% | docs/legacy_model_doc.md#L57 |
| `DOC-NUM-4-9` | DOC | Number stated in the legacy document (2. Data and target): ….5 **Bad rate.** 20.5% in the development sample (3,692 bad accounts) and 20.5% in th… | 3,692 | docs/legacy_model_doc.md#L57 |
| `DOC-NUM-5-1` | DOC | Number stated in the legacy document (3. Methodology): …3.3 **Final characteristics.** The scorecard uses 10 characteristics. Bins are rig… | 10 | docs/legacy_model_doc.md#L67 |
| `DOC-NUM-5-10` | DOC | Number stated in the legacy document (3. Methodology): …\| A \| 560 and above \|… | 560 | docs/legacy_model_doc.md#L90 |
| `DOC-NUM-5-11` | DOC | Number stated in the legacy document (3. Methodology): …\| B \| 540 to 559 \|… | 540 | docs/legacy_model_doc.md#L91 |
| `DOC-NUM-5-12` | DOC | Number stated in the legacy document (3. Methodology): …\| B \| 540 to 559 \|… | 559 | docs/legacy_model_doc.md#L91 |
| `DOC-NUM-5-13` | DOC | Number stated in the legacy document (3. Methodology): …\| C \| 520 to 539 \|… | 520 | docs/legacy_model_doc.md#L92 |
| `DOC-NUM-5-14` | DOC | Number stated in the legacy document (3. Methodology): …\| C \| 520 to 539 \|… | 539 | docs/legacy_model_doc.md#L92 |
| `DOC-NUM-5-15` | DOC | Number stated in the legacy document (3. Methodology): …\| D \| 500 to 519 \|… | 500 | docs/legacy_model_doc.md#L93 |
| `DOC-NUM-5-16` | DOC | Number stated in the legacy document (3. Methodology): …\| D \| 500 to 519 \|… | 519 | docs/legacy_model_doc.md#L93 |
| `DOC-NUM-5-17` | DOC | Number stated in the legacy document (3. Methodology): …\| E \| 480 to 499 \|… | 480 | docs/legacy_model_doc.md#L94 |
| `DOC-NUM-5-18` | DOC | Number stated in the legacy document (3. Methodology): …\| E \| 480 to 499 \|… | 499 | docs/legacy_model_doc.md#L94 |
| `DOC-NUM-5-19` | DOC | Number stated in the legacy document (3. Methodology): …\| F \| below 480 \|… | 480 | docs/legacy_model_doc.md#L95 |
| `DOC-NUM-5-2` | DOC | Number stated in the legacy document (3. Methodology): …3.4 **Score scaling.** A score of 600 corresponds to good:bad odds… | 600 | docs/legacy_model_doc.md#L84 |
| `DOC-NUM-5-3` | DOC | Number stated in the legacy document (3. Methodology): …** A score of 600 corresponds to good:bad odds of 50:1, and every 20 points double… | 50 | docs/legacy_model_doc.md#L84 |
| `DOC-NUM-5-4` | DOC | Number stated in the legacy document (3. Methodology): …A score of 600 corresponds to good:bad odds of 50:1, and every 20 points double t… | 1 | docs/legacy_model_doc.md#L84 |
| `DOC-NUM-5-5` | DOC | Number stated in the legacy document (3. Methodology): …0 corresponds to good:bad odds of 50:1, and every 20 points double the odds (PDO =… | 20 | docs/legacy_model_doc.md#L84 |
| `DOC-NUM-5-6` | DOC | Number stated in the legacy document (3. Methodology): …50:1, and every 20 points double the odds (PDO = 20). Score = 487.1229 + 28.8539… | 20 | docs/legacy_model_doc.md#L84 |
| `DOC-NUM-5-7` | DOC | Number stated in the legacy document (3. Methodology): …ery 20 points double the odds (PDO = 20). Score = 487.1229 + 28.8539 × ln(odds), rounded… | 487.1229 | docs/legacy_model_doc.md#L84 |
| `DOC-NUM-5-8` | DOC | Number stated in the legacy document (3. Methodology): …ts double the odds (PDO = 20). Score = 487.1229 + 28.8539 × ln(odds), rounded to the ne… | 28.8539 | docs/legacy_model_doc.md#L84 |
| `DOC-NUM-5-9` | DOC | Number stated in the legacy document (3. Methodology): …rounded to the nearest whole point, where odds = (1 - PD) / PD and PD is the scor… | 1 | docs/legacy_model_doc.md#L84 |
| `DOC-NUM-6-1` | DOC | Number stated in the legacy document (4. Performance): …\| Development \| 0.62 \| 0.47 \|… | 0.62 | docs/legacy_model_doc.md#L103 |
| `DOC-NUM-6-2` | DOC | Number stated in the legacy document (4. Performance): …\| Development \| 0.62 \| 0.47 \|… | 0.47 | docs/legacy_model_doc.md#L103 |
| `DOC-NUM-6-3` | DOC | Number stated in the legacy document (4. Performance): …\| Holdout \| 0.60 \| 0.45 \|… | 0.60 | docs/legacy_model_doc.md#L104 |
| `DOC-NUM-6-4` | DOC | Number stated in the legacy document (4. Performance): …\| Holdout \| 0.60 \| 0.45 \|… | 0.45 | docs/legacy_model_doc.md#L104 |
| `DOC-NUM-7-1` | DOC | Number stated in the legacy document (5. Implementation and decision rule): …mit increase (decision APPROVE) when its score is 540 or above, that is, bands A an… | 540 | docs/legacy_model_doc.md#L114 |
| `DOC-NUM-7-2` | DOC | Number stated in the legacy document (5. Implementation and decision rule): …NE. At this cut-off the expected approval rate is 49% of scored accounts.… | 49% | docs/legacy_model_doc.md#L114 |
| `DOC-NUM-8-1` | DOC | Number stated in the legacy document (6. Limitations): …6.3 Repayment status codes -2 and 0 rely on the 2018 interp… | -2 | docs/legacy_model_doc.md#L126 |
| `DOC-NUM-8-2` | DOC | Number stated in the legacy document (6. Limitations): …6.3 Repayment status codes -2 and 0 rely on the 2018 interpretati… | 0 | docs/legacy_model_doc.md#L126 |
| `DOC-NUM-9-1` | DOC | Number stated in the legacy document (7. Governance): …comes, and the approval rate against the expected 49%.… | 49% | docs/legacy_model_doc.md#L140 |
| `DOC-SEC-1` | DOC | Legacy document: Cards Behavioural PD Scorecard | # Cards Behavioural PD Scorecard  **Model Documentation, Version 2.3, March 2019** Retail Credit Risk Analytics · Classification: Internal  \| Item \| Detail \| \|---\|---\| \| Model name \| Cards Behavioural PD Scorecard \| \| Inventory reference \| CR-PD-0001 \| \| Model type \| Logistic regression scorecard on weight-of-evidence (WoE) characteristics \| \| Portfolio \| Credit cards, existing accounts \| \| Model owner \| J. Murphy, Retail Credit Risk Analytics \| \| Model developer \| J. Murphy \| \| Model tier \| Tier 3 \| \| Status \| Approved for production use \| \| Last independent validation \| 14 March 2019 (Model Validation, Retail), no open findings \| \| Next scheduled review \| March 2020 \| \| Approving committee \| Retail Credit Model Committee (RCMC) \| | docs/legacy_model_doc.md#L1-L19 |
| `DOC-SEC-10` | DOC | Legacy document: Sign-off | ### Sign-off  \| Role \| Name \| Date \| \|---\|---\|---\| \| Model owner \| J. Murphy \| 20 March 2019 \| \| Head of Retail Credit Risk Analytics \| S. Kelly \| 22 March 2019 \| \| Model Validation \| P. Byrne \| 14 March 2019 \|  --- | docs/legacy_model_doc.md#L144-L153 |
| `DOC-SEC-11` | DOC | Legacy document: Appendix A. Glossary | ## Appendix A. Glossary  \| Term \| Meaning \| \|---\|---\| \| WoE \| Weight of evidence of a bin: ln(%good / %bad) \| \| IV \| Information value: the sum over bins of (%good - %bad) × WoE \| \| Gini \| 2 × AUC - 1, a measure of rank-ordering power \| \| KS \| Kolmogorov-Smirnov statistic: the maximum gap between the cumulative score distributions of goods and bads \| \| PDO \| Points to double the odds \| \| PD \| Probability of default (here: of going bad, section 2.2) \| | docs/legacy_model_doc.md#L154-L163 |
| `DOC-SEC-2` | DOC | Legacy document: Version history | ### Version history  \| Version \| Date \| Author \| Summary of changes \| \|---\|---\|---\|---\| \| 1.0 \| May 2018 \| J. Murphy \| Development documentation for RCMC approval \| \| 2.0 \| November 2018 \| J. Murphy \| Validation comments addressed: characteristic definitions, holdout results \| \| 2.3 \| March 2019 \| J. Murphy \| Annual review following the validation of 14 March 2019. No change to the model, the scaling or the decision rule \|  --- | docs/legacy_model_doc.md#L20-L29 |
| `DOC-SEC-3` | DOC | Legacy document: 1. Purpose and use | ## 1. Purpose and use  1.1 The scorecard ranks existing credit card accounts by their risk of going bad (as defined in section 2.2) and converts that risk into a score.  1.2 **Use.** The score is used for credit-line management only. Each month it determines whether an account is eligible for a credit-limit increase. Eligible accounts are passed to the limit-increase programme run by Cards Credit Strategy.  1.3 **Out of scope.** The model is not used for impairment provisioning (IFRS 9), regulatory capital, pricing, collections or account closure. Any new use requires a model change request and a validation before go-live.  1.4 **Users.** Cards Credit Strategy (decision owner) and Retail Credit Risk Analytics (model owner). | docs/legacy_model_doc.md#L30-L39 |
| `DOC-SEC-4` | DOC | Legacy document: 2. Data and target | ## 2. Data and target  2.1 **Source.** Monthly account-level snapshots from the card management system. Each record holds the credit limit, six months of repayment status, statement balances and payment amounts. Sex, education, marital status and age are held on the development file for portfolio monitoring only.  2.2 **Target definition.** An account is *bad* if it reaches 90 or more days past due at any point in the 12 months after the observation month. All other accounts are *good*. There is no indeterminate category.  2.3 **Sample window.** Observation months January 2016 to December 2017. The development file was extracted and frozen in March 2018.  2.4 **Samples.**  \| Sample \| Accounts \| Definition \| \|---\|---\|---\| \| Development \| 18,000 \| In-time accounts used to fit the model \| \| Holdout \| 6,000 \| 25% stratified random sample of the in-time accounts, held back for testing \| \| Out-of-time \| 6,000 \| Accounts observed from January to March 2018, reserved for ongoing monitoring \| \| **Total** \| **30,000** \| \|  2.5 **Bad rate.** 20.5% in the development sample (3,692 bad accounts) and 20.5% in the holdout.  2.6 **Data quality.** There are no missing values. Repayment status uses the codes -2 (no balance), -1 (paid in full), 0 (revolving, minimum paid) and 1 to 9 (months in arrears). Codes -2 and 0 are not defined in the source system dictionary; their meaning was agreed with Cards Operations in 2018. | docs/legacy_model_doc.md#L40-L60 |
| `DOC-SEC-5` | DOC | Legacy document: 3. Methodology | ## 3. Methodology  3.1 **Approach.** Each candidate characteristic was coarse-classed on the development sample and replaced by its weight of evidence, WoE = ln(%good / %bad), so that a higher WoE means lower risk. A logistic regression was then fitted by maximum likelihood on the WoE-transformed characteristics (SAS PROC LOGISTIC), using the development sample only.  3.2 **Characteristic selection.** Forty-one candidate characteristics were reviewed. Selection combined information value (IV), correlation checks and business review. The final list was frozen in April 2018.  3.3 **Final characteristics.** The scorecard uses 10 characteristics. Bins are right-open (lower &lt;= x &lt; upper), and the WoE values are listed from the lowest bin to the highest. IV is measured on the development sample.  \| # \| Characteristic \| Definition \| Bin edges \| WoE by bin \| IV \| \|---\|---\|---\|---\|---\|---\| \| 1 \| DLQ_CUR \| Current arrears: max(PAY_0, 0) \| 1, 2, 3 \| 0.4855, -0.5889, -2.0936, -2.3241 \| 0.749 \| \| 2 \| DLQ_MAX5 \| Worst arrears in months t-2 to t-6: max(0, PAY_2 ... PAY_6) \| 1, 3 \| 0.4678, -0.9901, -1.7896 \| 0.508 \| \| 3 \| DLQ_CNT6 \| Months in arrears (status 1 or more) in the last six \| 1, 2, 4 \| 0.6834, -0.4844, -1.0857, -1.9165 \| 0.768 \| \| 4 \| REV_CNT6 \| Revolving months (status 0) in the last six \| 1, 4, 6 \| -0.2037, -0.4021, -0.2960, 0.8384 \| 0.241 \| \| 5 \| NOUSE_CNT6 \| No-balance months (status -2) in the last six \| 1, 4 \| -0.0432, 0.0917, 0.1937 \| 0.007 \| \| 6 \| PIF_CNT6 \| Paid-in-full months (status -1) in the last six \| 1, 4 \| -0.1271, 0.1900, 0.3164 \| 0.033 \| \| 7 \| UTIL_M1 \| Utilisation: BILL_AMT1 / LIMIT_BAL \| 0.05, 0.30, 0.60, 0.90 \| 0.0784, 0.4421, -0.0353, -0.2725, -0.2664 \| 0.060 \| \| 8 \| PAYR_M1 \| Payment ratio: PAY_AMT1 / BILL_AMT2, or -1 when BILL_AMT2 &lt;= 0 \| 0, 0.04, 0.10, 0.50, 1 \| -0.0949, -0.5857, 0.0441, 0.0535, 0.2702, 0.4655 \| 0.119 \| \| 9 \| LIMIT_BAL \| Credit limit \| 50,000; 100,000; 200,000; 360,000 \| -0.6945, -0.2207, 0.0985, 0.3269, 0.5370 \| 0.145 \| \| 10 \| PAYAMT_AVG3 \| Average payment over the last three months: mean(PAY_AMT1 ... PAY_AMT3) \| 1,000; 3,000; 10,000 \| -0.4702, -0.1844, 0.3657, 0.7789 \| 0.163 \|  Coefficients and the points allocation are held in the model build pack (RCMC paper 2018-05) and are not reproduced here.  3.4 **Score scaling.** A score of 600 corresponds to good:bad odds of 50:1, and every 20 points double the odds (PDO = 20). Score = 487.1229 + 28.8539 × ln(odds), rounded to the nearest whole point, where odds = (1 - PD) / PD and PD is the scorecard PD.  3.5 **Score bands.**  \| Band \| Score \| \|---\|---\| \| A \| 560 and above \| \| B \| 540 to 559 \| \| C \| 520 to 539 \| \| D \| 500 to 519 \| \| E \| 480 to 499 \| \| F \| below 480 \| | docs/legacy_model_doc.md#L61-L96 |
| `DOC-SEC-6` | DOC | Legacy document: 4. Performance | ## 4. Performance  4.1 **Discrimination at development.**  \| Sample \| Gini \| KS \| \|---\|---\|---\| \| Development \| 0.62 \| 0.47 \| \| Holdout \| 0.60 \| 0.45 \|  4.2 The validation of 14 March 2019 reproduced these results. Out-of-time results are reported through quarterly monitoring and are not repeated here. | docs/legacy_model_doc.md#L97-L107 |
| `DOC-SEC-7` | DOC | Legacy document: 5. Implementation and decision rule | ## 5. Implementation and decision rule  5.1 **Platform.** SAS 9.4, monthly batch. Program `m1_pd_scorecard.sas` derives the characteristics, applies the frozen bins held in `m1_woe_bins.sas`, estimates the model on the frozen development sample and scores all accounts.  5.2 **Post-model adjustments.** None. No adjustments are applied: the PD produced by the scorecard is used as it stands, with no overlays, scaling factors or management adjustments.  5.3 **Decision rule.** An account is eligible for a credit-limit increase (decision APPROVE) when its score is 540 or above, that is, bands A and B. All other accounts are DECLINE. At this cut-off the expected approval rate is 49% of scored accounts.  5.4 **Overrides.** None. The decision follows the cut-off for every account, and Cards Credit Strategy does not override individual decisions.  5.5 **Outputs.** The batch produces one business output: the account-level file of score, band and decision used by the limit-increase programme. The model has no other downstream consumers. | docs/legacy_model_doc.md#L108-L119 |
| `DOC-SEC-8` | DOC | Legacy document: 6. Limitations | ## 6. Limitations  6.1 The target uses a 12-month outcome window, so the score ranks accounts on 12-month risk. It is not a point-in-time or lifetime PD.  6.2 Behavioural history is limited to the last six months.  6.3 Repayment status codes -2 and 0 rely on the 2018 interpretation agreed with Cards Operations (section 2.6).  6.4 **Protected characteristics.** No protected characteristics are used as model inputs. Age, sex and marital status are excluded from the scorecard and are used only to monitor outcomes by group.  6.5 The model has not been validated for any use other than credit-line management (section 1.3). | docs/legacy_model_doc.md#L120-L131 |
| `DOC-SEC-9` | DOC | Legacy document: 7. Governance | ## 7. Governance  7.1 **Ownership.** Model owner and developer: J. Murphy, Retail Credit Risk Analytics.  7.2 **Tier.** Tier 3: limited materiality, because the decisions concern limit increases on existing accounts and can be reversed.  7.3 **Validation.** Independent validation was completed on 14 March 2019 with no open findings. Next scheduled review: March 2020.  7.4 **Monitoring.** A quarterly monitoring pack goes to RCMC: population stability of the score and of each characteristic, Gini on recent outcomes, and the approval rate against the expected 49%.  7.5 **Change control.** Any change to the characteristics, bins, coefficients, scaling, cut-off, decision rule or post-model adjustments requires RCMC approval and an update to this document before implementation. | docs/legacy_model_doc.md#L132-L143 |
| `MET-BENCH-01-DELTA_AUC-HOLDOUT` | MET | BENCH-01 Gradient-boosting challenger: AUC difference (challenger minus champion) (holdout) | 0.014 | mrf.metrics (BENCH-01.delta_auc) |
| `MET-BT-01-RELATIVE_GINI_DROP-HOLDOUT` | MET | BT-01 Out-of-sample back-test: relative Gini drop (dev to holdout) (holdout) | 0.072 | mrf.metrics (BT-01.relative_gini_drop) |
| `MET-BT-02-RELATIVE_GINI_DROP-OOT` | MET | BT-02 Out-of-time back-test (synthetic covariate shift) (oot) | -0.141 | mrf.metrics (BT-02.relative_gini_drop) |
| `MET-CAL-01-HL_PVALUE-DEV` | MET | CAL-01 Hosmer-Lemeshow test (information only) (dev) | 0.000 | mrf.metrics (CAL-01.hl_pvalue) |
| `MET-CAL-01-HL_PVALUE-HOLDOUT` | MET | CAL-01 Hosmer-Lemeshow test (information only) (holdout) | 0.608 | mrf.metrics (CAL-01.hl_pvalue) |
| `MET-CAL-01-HL_PVALUE-OOT` | MET | CAL-01 Hosmer-Lemeshow test (information only) (oot) | 0.229 | mrf.metrics (CAL-01.hl_pvalue) |
| `MET-CAL-02-BRIER-DEV` | MET | CAL-02 Brier score (dev) | 0.133 | mrf.metrics (unrated) |
| `MET-CAL-02-BRIER-HOLDOUT` | MET | CAL-02 Brier score (holdout) | 0.136 | mrf.metrics (unrated) |
| `MET-CAL-02-BRIER-OOT` | MET | CAL-02 Brier score (oot) | 0.152 | mrf.metrics (unrated) |
| `MET-CAL-02-BSS-DEV` | MET | CAL-02 Brier skill score (dev) | 0.185 | mrf.metrics (CAL-02.bss) |
| `MET-CAL-02-BSS-HOLDOUT` | MET | CAL-02 Brier skill score (holdout) | 0.165 | mrf.metrics (CAL-02.bss) |
| `MET-CAL-02-BSS-OOT` | MET | CAL-02 Brier skill score (oot) | 0.258 | mrf.metrics (CAL-02.bss) |
| `MET-CAL-04-JEFFREYS_PVALUE-G1-DEV` | MET | CAL-04 Jeffreys test: grade G1 (dev) · G1 | 1 | mrf.metrics (CAL-04.jeffreys_pvalue) |
| `MET-CAL-04-JEFFREYS_PVALUE-G1-HOLDOUT` | MET | CAL-04 Jeffreys test: grade G1 (holdout) · G1 | 1 | mrf.metrics (CAL-04.jeffreys_pvalue) |
| `MET-CAL-04-JEFFREYS_PVALUE-G1-OOT` | MET | CAL-04 Jeffreys test: grade G1 (oot) · G1 | 1 | mrf.metrics (CAL-04.jeffreys_pvalue) |
| `MET-CAL-04-JEFFREYS_PVALUE-G10-DEV` | MET | CAL-04 Jeffreys test: grade G10 (dev) · G10 | 1 | mrf.metrics (CAL-04.jeffreys_pvalue) |
| `MET-CAL-04-JEFFREYS_PVALUE-G10-HOLDOUT` | MET | CAL-04 Jeffreys test: grade G10 (holdout) · G10 | 1 | mrf.metrics (CAL-04.jeffreys_pvalue) |
| `MET-CAL-04-JEFFREYS_PVALUE-G10-OOT` | MET | CAL-04 Jeffreys test: grade G10 (oot) · G10 | 1 | mrf.metrics (CAL-04.jeffreys_pvalue) |
| `MET-CAL-04-JEFFREYS_PVALUE-G2-DEV` | MET | CAL-04 Jeffreys test: grade G2 (dev) · G2 | 1 | mrf.metrics (CAL-04.jeffreys_pvalue) |
| `MET-CAL-04-JEFFREYS_PVALUE-G2-HOLDOUT` | MET | CAL-04 Jeffreys test: grade G2 (holdout) · G2 | 1 | mrf.metrics (CAL-04.jeffreys_pvalue) |
| `MET-CAL-04-JEFFREYS_PVALUE-G2-OOT` | MET | CAL-04 Jeffreys test: grade G2 (oot) · G2 | 1 | mrf.metrics (CAL-04.jeffreys_pvalue) |
| `MET-CAL-04-JEFFREYS_PVALUE-G3-DEV` | MET | CAL-04 Jeffreys test: grade G3 (dev) · G3 | 1 | mrf.metrics (CAL-04.jeffreys_pvalue) |
| `MET-CAL-04-JEFFREYS_PVALUE-G3-HOLDOUT` | MET | CAL-04 Jeffreys test: grade G3 (holdout) · G3 | 1 | mrf.metrics (CAL-04.jeffreys_pvalue) |
| `MET-CAL-04-JEFFREYS_PVALUE-G3-OOT` | MET | CAL-04 Jeffreys test: grade G3 (oot) · G3 | 1 | mrf.metrics (CAL-04.jeffreys_pvalue) |
| `MET-CAL-04-JEFFREYS_PVALUE-G4-DEV` | MET | CAL-04 Jeffreys test: grade G4 (dev) · G4 | 1 | mrf.metrics (CAL-04.jeffreys_pvalue) |
| `MET-CAL-04-JEFFREYS_PVALUE-G4-HOLDOUT` | MET | CAL-04 Jeffreys test: grade G4 (holdout) · G4 | 0.682 | mrf.metrics (CAL-04.jeffreys_pvalue) |
| `MET-CAL-04-JEFFREYS_PVALUE-G4-OOT` | MET | CAL-04 Jeffreys test: grade G4 (oot) · G4 | 1 | mrf.metrics (CAL-04.jeffreys_pvalue) |
| `MET-CAL-04-JEFFREYS_PVALUE-G5-DEV` | MET | CAL-04 Jeffreys test: grade G5 (dev) · G5 | 1 | mrf.metrics (CAL-04.jeffreys_pvalue) |
| `MET-CAL-04-JEFFREYS_PVALUE-G5-HOLDOUT` | MET | CAL-04 Jeffreys test: grade G5 (holdout) · G5 | 0.571 | mrf.metrics (CAL-04.jeffreys_pvalue) |
| `MET-CAL-04-JEFFREYS_PVALUE-G5-OOT` | MET | CAL-04 Jeffreys test: grade G5 (oot) · G5 | 1 | mrf.metrics (CAL-04.jeffreys_pvalue) |
| `MET-CAL-04-JEFFREYS_PVALUE-G6-DEV` | MET | CAL-04 Jeffreys test: grade G6 (dev) · G6 | 0.001 | mrf.metrics (CAL-04.jeffreys_pvalue) |
| `MET-CAL-04-JEFFREYS_PVALUE-G6-HOLDOUT` | MET | CAL-04 Jeffreys test: grade G6 (holdout) · G6 | 1 | mrf.metrics (CAL-04.jeffreys_pvalue) |
| `MET-CAL-04-JEFFREYS_PVALUE-G6-OOT` | MET | CAL-04 Jeffreys test: grade G6 (oot) · G6 | 1 | mrf.metrics (CAL-04.jeffreys_pvalue) |
| `MET-CAL-04-JEFFREYS_PVALUE-G7-DEV` | MET | CAL-04 Jeffreys test: grade G7 (dev) · G7 | 0.029 | mrf.metrics (CAL-04.jeffreys_pvalue) |
| `MET-CAL-04-JEFFREYS_PVALUE-G7-HOLDOUT` | MET | CAL-04 Jeffreys test: grade G7 (holdout) · G7 | 1 | mrf.metrics (CAL-04.jeffreys_pvalue) |
| `MET-CAL-04-JEFFREYS_PVALUE-G7-OOT` | MET | CAL-04 Jeffreys test: grade G7 (oot) · G7 | 1 | mrf.metrics (CAL-04.jeffreys_pvalue) |
| `MET-CAL-04-JEFFREYS_PVALUE-G8-DEV` | MET | CAL-04 Jeffreys test: grade G8 (dev) · G8 | 1 | mrf.metrics (CAL-04.jeffreys_pvalue) |
| `MET-CAL-04-JEFFREYS_PVALUE-G8-HOLDOUT` | MET | CAL-04 Jeffreys test: grade G8 (holdout) · G8 | 1 | mrf.metrics (CAL-04.jeffreys_pvalue) |
| `MET-CAL-04-JEFFREYS_PVALUE-G8-OOT` | MET | CAL-04 Jeffreys test: grade G8 (oot) · G8 | 1 | mrf.metrics (CAL-04.jeffreys_pvalue) |
| `MET-CAL-04-JEFFREYS_PVALUE-G9-DEV` | MET | CAL-04 Jeffreys test: grade G9 (dev) · G9 | 1 | mrf.metrics (CAL-04.jeffreys_pvalue) |
| `MET-CAL-04-JEFFREYS_PVALUE-G9-HOLDOUT` | MET | CAL-04 Jeffreys test: grade G9 (holdout) · G9 | 1 | mrf.metrics (CAL-04.jeffreys_pvalue) |
| `MET-CAL-04-JEFFREYS_PVALUE-G9-OOT` | MET | CAL-04 Jeffreys test: grade G9 (oot) · G9 | 0.074 | mrf.metrics (CAL-04.jeffreys_pvalue) |
| `MET-CAL-04-JEFFREYS_PVALUE-PORTFOLIO-DEV` | MET | CAL-04 Jeffreys test: portfolio (dev) · portfolio | 0.499 | mrf.metrics (CAL-04.jeffreys_pvalue) |
| `MET-CAL-04-JEFFREYS_PVALUE-PORTFOLIO-HOLDOUT` | MET | CAL-04 Jeffreys test: portfolio (holdout) · portfolio | 0.297 | mrf.metrics (CAL-04.jeffreys_pvalue) |
| `MET-CAL-04-JEFFREYS_PVALUE-PORTFOLIO-OOT` | MET | CAL-04 Jeffreys test: portfolio (oot) · portfolio | 0.497 | mrf.metrics (CAL-04.jeffreys_pvalue) |
| `MET-CAL-04-RED_GRADES-DEV` | MET | CAL-04 Jeffreys test: section summary (dev) | 1 | mrf.metrics (CAL-04.section) |
| `MET-CAL-04-RED_GRADES-HOLDOUT` | MET | CAL-04 Jeffreys test: section summary (holdout) | 0.000 | mrf.metrics (CAL-04.section) |
| `MET-CAL-04-RED_GRADES-OOT` | MET | CAL-04 Jeffreys test: section summary (oot) | 0.000 | mrf.metrics (CAL-04.section) |
| `MET-CAL-05-AE_RATIO-DEV` | MET | CAL-05 Calibration-in-the-large (A/E) (dev) | 1.000 | mrf.metrics (CAL-05.ae_ratio) |
| `MET-CAL-05-AE_RATIO-HOLDOUT` | MET | CAL-05 Calibration-in-the-large (A/E) (holdout) | 1.014 | mrf.metrics (CAL-05.ae_ratio) |
| `MET-CAL-05-AE_RATIO-OOT` | MET | CAL-05 Calibration-in-the-large (A/E) (oot) | 1.000 | mrf.metrics (CAL-05.ae_ratio) |
| `MET-CAL-05-SLOPE-DEV` | MET | CAL-05 Calibration slope (dev) | 1.000 | mrf.metrics (CAL-05.slope) |
| `MET-CAL-05-SLOPE-HOLDOUT` | MET | CAL-05 Calibration slope (holdout) | 0.953 | mrf.metrics (CAL-05.slope) |
| `MET-CAL-05-SLOPE-OOT` | MET | CAL-05 Calibration slope (oot) | 0.990 | mrf.metrics (CAL-05.slope) |
| `MET-DISC-01-AUC-DEV` | MET | DISC-01 AUC (dev) | 0.763 | mrf.metrics (unrated) |
| `MET-DISC-01-AUC-HOLDOUT` | MET | DISC-01 AUC (holdout) | 0.744 | mrf.metrics (unrated) |
| `MET-DISC-01-AUC-OOT` | MET | DISC-01 AUC (oot) | 0.800 | mrf.metrics (unrated) |
| `MET-DISC-01-GINI-DEV` | MET | DISC-01 Gini (dev) | 0.526 | mrf.metrics (DISC-01.gini.behavioural) |
| `MET-DISC-01-GINI-HOLDOUT` | MET | DISC-01 Gini (holdout) | 0.488 | mrf.metrics (DISC-01.gini.behavioural) |
| `MET-DISC-01-GINI-OOT` | MET | DISC-01 Gini (oot) | 0.600 | mrf.metrics (DISC-01.gini.behavioural) |
| `MET-DISC-03-KS-DEV` | MET | DISC-03 KS statistic (dev) | 0.388 | mrf.metrics (DISC-03.ks) |
| `MET-DISC-03-KS-HOLDOUT` | MET | DISC-03 KS statistic (holdout) | 0.371 | mrf.metrics (DISC-03.ks) |
| `MET-DISC-03-KS-OOT` | MET | DISC-03 KS statistic (oot) | 0.483 | mrf.metrics (DISC-03.ks) |
| `MET-DQ-01-COLUMNS_WITH_ISSUES` | MET | DQ-01 Schema and codes | 0.000 | mrf.metrics (DQ-01.schema_codes) |
| `MET-EXPL-01-IV-W_AGE-DEV` | MET | EXPL-01 Information value: W_AGE (dev) · W_AGE | 0.019 | mrf.metrics (EXPL-01.iv) |
| `MET-EXPL-01-IV-W_BAL_GRW3-DEV` | MET | EXPL-01 Information value: W_BAL_GRW3 (dev) · W_BAL_GRW3 | 0.018 | mrf.metrics (EXPL-01.iv) |
| `MET-EXPL-01-IV-W_DLQ_CNT6-DEV` | MET | EXPL-01 Information value: W_DLQ_CNT6 (dev) · W_DLQ_CNT6 | 0.768 | mrf.metrics (EXPL-01.iv) |
| `MET-EXPL-01-IV-W_DLQ_CUR-DEV` | MET | EXPL-01 Information value: W_DLQ_CUR (dev) · W_DLQ_CUR | 0.749 | mrf.metrics (EXPL-01.iv) |
| `MET-EXPL-01-IV-W_DLQ_MAX5-DEV` | MET | EXPL-01 Information value: W_DLQ_MAX5 (dev) · W_DLQ_MAX5 | 0.509 | mrf.metrics (EXPL-01.iv) |
| `MET-EXPL-01-IV-W_LIMIT_BAL-DEV` | MET | EXPL-01 Information value: W_LIMIT_BAL (dev) · W_LIMIT_BAL | 0.145 | mrf.metrics (EXPL-01.iv) |
| `MET-EXPL-01-IV-W_NOUSE_CNT6-DEV` | MET | EXPL-01 Information value: W_NOUSE_CNT6 (dev) · W_NOUSE_CNT6 | 0.007 | mrf.metrics (EXPL-01.iv) |
| `MET-EXPL-01-IV-W_PAYAMT_AVG3-DEV` | MET | EXPL-01 Information value: W_PAYAMT_AVG3 (dev) · W_PAYAMT_AVG3 | 0.163 | mrf.metrics (EXPL-01.iv) |
| `MET-EXPL-01-IV-W_PAYR_M1-DEV` | MET | EXPL-01 Information value: W_PAYR_M1 (dev) · W_PAYR_M1 | 0.119 | mrf.metrics (EXPL-01.iv) |
| `MET-EXPL-01-IV-W_PIF_CNT6-DEV` | MET | EXPL-01 Information value: W_PIF_CNT6 (dev) · W_PIF_CNT6 | 0.033 | mrf.metrics (EXPL-01.iv) |
| `MET-EXPL-01-IV-W_REV_CNT6-DEV` | MET | EXPL-01 Information value: W_REV_CNT6 (dev) · W_REV_CNT6 | 0.241 | mrf.metrics (EXPL-01.iv) |
| `MET-EXPL-01-IV-W_UTIL_M1-DEV` | MET | EXPL-01 Information value: W_UTIL_M1 (dev) · W_UTIL_M1 | 0.060 | mrf.metrics (EXPL-01.iv) |
| `MET-EXPL-02-WRONG_SIGNS-DEV` | MET | EXPL-02 Coefficient signs (dev) | 0.000 | mrf.metrics (EXPL-02.coefficient_signs) |
| `MET-FAIR-02-EOD-AGE_BAND` | MET | FAIR-02 Equal opportunity difference by AGE_BAND · AGE_BAND | 0.161 | mrf.metrics (FAIR-02.eod) |
| `MET-FAIR-03-DIR-SEX` | MET | FAIR-03 Disparate impact ratio by SEX · SEX | 0.935 | mrf.metrics (FAIR-03.dir) |
| `MET-FAIR-04-AIR-AGE_BAND-25-34` | MET | FAIR-04 Adverse impact ratio: AGE_BAND=25-34 · AGE_BAND=25-34 | 0.992 | mrf.metrics (FAIR-04.air) |
| `MET-FAIR-04-AIR-AGE_BAND-25-34-HOLDOUT` | MET | FAIR-04 Adverse impact ratio: AGE_BAND=25-34 (holdout) · AGE_BAND=25-34 | 1.006 | mrf.metrics (FAIR-04.air) |
| `MET-FAIR-04-AIR-AGE_BAND-35-44` | MET | FAIR-04 Adverse impact ratio: AGE_BAND=35-44 (reference) · AGE_BAND=35-44 | 1 | mrf.metrics (FAIR-04.air) |
| `MET-FAIR-04-AIR-AGE_BAND-35-44-HOLDOUT` | MET | FAIR-04 Adverse impact ratio: AGE_BAND=35-44 (reference) (holdout) · AGE_BAND=35-44 | 1 | mrf.metrics (FAIR-04.air) |
| `MET-FAIR-04-AIR-AGE_BAND-45-54` | MET | FAIR-04 Adverse impact ratio: AGE_BAND=45-54 · AGE_BAND=45-54 | 0.921 | mrf.metrics (FAIR-04.air) |
| `MET-FAIR-04-AIR-AGE_BAND-45-54-HOLDOUT` | MET | FAIR-04 Adverse impact ratio: AGE_BAND=45-54 (holdout) · AGE_BAND=45-54 | 0.940 | mrf.metrics (FAIR-04.air) |
| `MET-FAIR-04-AIR-AGE_BAND-55PLUS` | MET | FAIR-04 Adverse impact ratio: AGE_BAND=55+ · AGE_BAND=55+ | 0.812 | mrf.metrics (FAIR-04.air) |
| `MET-FAIR-04-AIR-AGE_BAND-55PLUS-HOLDOUT` | MET | FAIR-04 Adverse impact ratio: AGE_BAND=55+ (holdout) · AGE_BAND=55+ | 0.855 | mrf.metrics (FAIR-04.air) |
| `MET-FAIR-04-AIR-AGE_BAND-LT25` | MET | FAIR-04 Adverse impact ratio: AGE_BAND=&lt;25 · AGE_BAND=&lt;25 | 0.752 | mrf.metrics (FAIR-04.air) |
| `MET-FAIR-04-AIR-AGE_BAND-LT25-HOLDOUT` | MET | FAIR-04 Adverse impact ratio: AGE_BAND=&lt;25 (holdout) · AGE_BAND=&lt;25 | 0.760 | mrf.metrics (FAIR-04.air) |
| `MET-FAIR-04-AIR-SEX-FEMALE` | MET | FAIR-04 Adverse impact ratio: SEX=female · SEX=female | 1.070 | mrf.metrics (FAIR-04.air) |
| `MET-FAIR-04-AIR-SEX-MALE` | MET | FAIR-04 Adverse impact ratio: SEX=male (reference) · SEX=male | 1 | mrf.metrics (FAIR-04.air) |
| `MET-FAIR-05-AUC_GAP-AGE_BAND-25-34` | MET | FAIR-05 AUC gap: AGE_BAND=25-34 · AGE_BAND=25-34 | 0.000 | mrf.metrics (FAIR-05.auc_gap) |
| `MET-FAIR-05-AUC_GAP-AGE_BAND-35-44` | MET | FAIR-05 AUC gap: AGE_BAND=35-44 · AGE_BAND=35-44 | 0.000 | mrf.metrics (FAIR-05.auc_gap) |
| `MET-FAIR-05-AUC_GAP-AGE_BAND-45-54` | MET | FAIR-05 AUC gap: AGE_BAND=45-54 · AGE_BAND=45-54 | 0.005 | mrf.metrics (FAIR-05.auc_gap) |
| `MET-FAIR-05-AUC_GAP-AGE_BAND-55PLUS` | MET | FAIR-05 AUC gap: AGE_BAND=55+ · AGE_BAND=55+ | -0.004 | mrf.metrics (FAIR-05.auc_gap) |
| `MET-FAIR-05-AUC_GAP-AGE_BAND-LT25` | MET | FAIR-05 AUC gap: AGE_BAND=&lt;25 · AGE_BAND=&lt;25 | 0.009 | mrf.metrics (FAIR-05.auc_gap) |
| `MET-FAIR-05-OE_RATIO-AGE_BAND-25-34` | MET | FAIR-05 Observed/expected defaults: AGE_BAND=25-34 · AGE_BAND=25-34 | 0.989 | mrf.metrics (FAIR-05.oe_ratio) |
| `MET-FAIR-05-OE_RATIO-AGE_BAND-35-44` | MET | FAIR-05 Observed/expected defaults: AGE_BAND=35-44 · AGE_BAND=35-44 | 1.043 | mrf.metrics (FAIR-05.oe_ratio) |
| `MET-FAIR-05-OE_RATIO-AGE_BAND-45-54` | MET | FAIR-05 Observed/expected defaults: AGE_BAND=45-54 · AGE_BAND=45-54 | 1.027 | mrf.metrics (FAIR-05.oe_ratio) |
| `MET-FAIR-05-OE_RATIO-AGE_BAND-55PLUS` | MET | FAIR-05 Observed/expected defaults: AGE_BAND=55+ · AGE_BAND=55+ | 0.981 | mrf.metrics (FAIR-05.oe_ratio) |
| `MET-FAIR-05-OE_RATIO-AGE_BAND-LT25` | MET | FAIR-05 Observed/expected defaults: AGE_BAND=&lt;25 · AGE_BAND=&lt;25 | 0.926 | mrf.metrics (FAIR-05.oe_ratio) |
| `MET-FAIR-07-DIRECT_USE-EDUCATION` | MET | FAIR-07 Direct use as an input: EDUCATION · EDUCATION | 0.000 | mrf.metrics (FAIR-07.direct_use) |
| `MET-FAIR-07-DIRECT_USE-MARRIAGE` | MET | FAIR-07 Direct use as an input: MARRIAGE · MARRIAGE | 0.000 | mrf.metrics (FAIR-07.direct_use) |
| `MET-FAIR-07-DIRECT_USE-SEX` | MET | FAIR-07 Direct use as an input: SEX · SEX | 0.000 | mrf.metrics (FAIR-07.direct_use) |
| `MET-FAIR-07-DIRECT_USE-W_AGE` | MET | FAIR-07 Direct use as an input: W_AGE · W_AGE | 1 | mrf.metrics (FAIR-07.direct_use) |
| `MET-FAIR-LDA-DELTA_APPROVAL_RATIO-W_AGE-HOLDOUT` | MET | FAIR-LDA Refit without W_AGE: change in approval-rate ratio by AGE_BAND (holdout) · W_AGE | 0.035 | mrf.metrics (unrated) |
| `MET-FAIR-LDA-DELTA_GINI-W_AGE-HOLDOUT` | MET | FAIR-LDA Refit without W_AGE: change in Gini (holdout) · W_AGE | -0.000 | mrf.metrics (unrated) |
| `MET-PMA-IMPACT-APPROVAL_RATE_CHANGE-PMA` | MET | PMA-IMPACT Approval-rate change from PMA · PMA | -0.030 | mrf.metrics (unrated) |
| `MET-PMA-IMPACT-DECISIONS_FLIPPED-PMA` | MET | PMA-IMPACT Decisions flipped by PMA · PMA | 897 | mrf.metrics (unrated) |
| `MET-SENS-02-ACCOUNTS_PD_FELL-HOLDOUT` | MET | SENS-02 Monotonicity under worsened delinquency (holdout) | 54 | mrf.metrics (SENS-02.monotonicity) |
| `MET-STAB-01-PSI-HOLDOUT` | MET | STAB-01 Population stability index (score) (holdout) | 0.003 | mrf.metrics (STAB-01.psi) |
| `MET-STAB-01-PSI-OOT` | MET | STAB-01 Population stability index (score) (oot) | 0.153 | mrf.metrics (STAB-01.psi) |
| `MET-STAB-02-CSI-W_AGE-OOT` | MET | STAB-02 Characteristic stability index: W_AGE (oot) · W_AGE | 0.100 | mrf.metrics (STAB-02.csi) |
| `MET-STAB-02-CSI-W_BAL_GRW3-OOT` | MET | STAB-02 Characteristic stability index: W_BAL_GRW3 (oot) · W_BAL_GRW3 | 0.010 | mrf.metrics (STAB-02.csi) |
| `MET-STAB-02-CSI-W_DLQ_CNT6-OOT` | MET | STAB-02 Characteristic stability index: W_DLQ_CNT6 (oot) · W_DLQ_CNT6 | 0.178 | mrf.metrics (STAB-02.csi) |
| `MET-STAB-02-CSI-W_DLQ_CUR-OOT` | MET | STAB-02 Characteristic stability index: W_DLQ_CUR (oot) · W_DLQ_CUR | 0.105 | mrf.metrics (STAB-02.csi) |
| `MET-STAB-02-CSI-W_DLQ_MAX5-OOT` | MET | STAB-02 Characteristic stability index: W_DLQ_MAX5 (oot) · W_DLQ_MAX5 | 0.137 | mrf.metrics (STAB-02.csi) |
| `MET-STAB-02-CSI-W_LIMIT_BAL-OOT` | MET | STAB-02 Characteristic stability index: W_LIMIT_BAL (oot) · W_LIMIT_BAL | 0.086 | mrf.metrics (STAB-02.csi) |
| `MET-STAB-02-CSI-W_NOUSE_CNT6-OOT` | MET | STAB-02 Characteristic stability index: W_NOUSE_CNT6 (oot) · W_NOUSE_CNT6 | 0.057 | mrf.metrics (STAB-02.csi) |
| `MET-STAB-02-CSI-W_PAYAMT_AVG3-OOT` | MET | STAB-02 Characteristic stability index: W_PAYAMT_AVG3 (oot) · W_PAYAMT_AVG3 | 0.030 | mrf.metrics (STAB-02.csi) |
| `MET-STAB-02-CSI-W_PAYR_M1-OOT` | MET | STAB-02 Characteristic stability index: W_PAYR_M1 (oot) · W_PAYR_M1 | 0.142 | mrf.metrics (STAB-02.csi) |
| `MET-STAB-02-CSI-W_PIF_CNT6-OOT` | MET | STAB-02 Characteristic stability index: W_PIF_CNT6 (oot) · W_PIF_CNT6 | 0.062 | mrf.metrics (STAB-02.csi) |
| `MET-STAB-02-CSI-W_REV_CNT6-OOT` | MET | STAB-02 Characteristic stability index: W_REV_CNT6 (oot) · W_REV_CNT6 | 0.012 | mrf.metrics (STAB-02.csi) |
| `MET-STAB-02-CSI-W_UTIL_M1-OOT` | MET | STAB-02 Characteristic stability index: W_UTIL_M1 (oot) · W_UTIL_M1 | 0.165 | mrf.metrics (STAB-02.csi) |
| `PAR-A-L0` | PAR | Run A L0 woe_per_row: pass | 0 | parity.json |
| `PAR-A-L2` | PAR | Run A L2 probabilities: pass | 2.22e-16 | parity.json |
| `PAR-A-L3` | PAR | Run A L3 points: pass | 0 | parity.json |
| `PAR-A-L4` | PAR | Run A L4 decisions: pass | 1 | parity.json |
| `PAR-A-STATUS` | PAR | Run A parity status (final iteration) | PASS | parity.json |
| `PAR-B-IT1-DIAGNOSIS` | PAR | Deterministic diagnosis of Run B iteration 1 | G1 (confidence 1.00) | parity.json |
| `PAR-B-IT1-REVERSED` | PAR | Decisions Run B iteration 1 (literal) would reverse against the legacy model | 19,831 | parity.json |
| `PAR-B-IT1-STATUS` | PAR | Run B iteration 1 (literal) parity status | FAIL | parity.json |
| `PAR-B-IT2-REVERSED` | PAR | Decisions Run B iteration 2 (corrected) would reverse against the legacy model | 0 | parity.json |
| `PAR-B-IT2-STATUS` | PAR | Run B iteration 2 (corrected) parity status | PASS | parity.json |
| `PAR-B-L0` | PAR | Run B L0 woe_per_row: pass | 0 | parity.json |
| `PAR-B-L1` | PAR | Run B L1 coefficients: pass | 1.45e-14 | parity.json |
| `PAR-B-L2` | PAR | Run B L2 probabilities: pass | 3.55e-15 | parity.json |
| `PAR-B-L3` | PAR | Run B L3 points: pass | 0 | parity.json |
| `PAR-B-L4` | PAR | Run B L4 decisions: pass | 1 | parity.json |
| `PAR-B-STATUS` | PAR | Run B parity status (final iteration) | PASS | parity.json |
| `PAR-EDGE-MATCH` | PAR | Edge cases where the port matches the R emulation of the SAS program (D-022) | 36 of 36 · 7 not verified against SAS | parity.json |
| `PAR-EDGE-STATUS` | PAR | Edge cases against the R emulation of the SAS program (D-022) | PASS | parity.json |
| `PAR-HELDOUT-L0` | PAR | Held-out split L0 woe_per_row: pass | 0 | parity.json |
| `PAR-HELDOUT-L1` | PAR | Held-out split L1 coefficients: pass | 1.27e-14 | parity.json |
| `PAR-HELDOUT-L2` | PAR | Held-out split L2 probabilities: pass | 7.22e-15 | parity.json |
| `PAR-HELDOUT-L3` | PAR | Held-out split L3 points: pass | 0 | parity.json |
| `PAR-HELDOUT-L4` | PAR | Held-out split L4 decisions: pass | 1 | parity.json |
| `PAR-HELDOUT-STATUS` | PAR | Held-out split (seed 7) against the R emulation of the SAS program (D-022) | PASS | parity.json |
| `TEST-FACTORY-COMMIT` | TEST | Git commit of the factory code | 8b43f2c360d1 (uncommitted changes) | mrf.stages.redevelop |
| `TEST-LOCKFILE-SHA256` | TEST | SHA-256 of uv.lock (pinned dependency versions) | 65fd1a55cec31cc9 | mrf.stages.redevelop |
| `TEST-PARITY-SUITE` | TEST | Four-level parity checks run on the rebuild (L0-L4, Run A and Run B) | mrf.parity | mrf.stages.redevelop |
| `TEST-PORT-SHA256-RUN-A` | TEST | SHA-256 of the generated Python scoring the frozen coefficients (Run A) | 0ba4069a04ce1d5ac509e30b865ed84a1d7e0efb88920dc8bc3cda1e70b83471 | mrf.stages.redevelop |
| `TEST-PORT-SHA256-RUN-B` | TEST | SHA-256 of the corrected generated Python (Run B) | be82ffc22ea2c1aea2bcc5427fea3fe3792526326d49301f742d2ccd0a44fa78 | mrf.stages.redevelop |
| `TEST-SANDBOX-ISOLATION` | TEST | Sandbox the generated code ran in (isolation mode) | seatbelt | mrf.stages.redevelop |

## Appendix C · Reviewer approvals

| Gate | Role | Reviewer | Decision | Comment | Seconds |
|---|---|---|---|---|---|
| G1 | model_developer | Demo Developer | approve | Code facts match the source; inventory record confirmed. | scripted |
| G1 | independent_validator | Demo Validator | approve | Tier 1 confirmed (the claimed Tier 3 is understated). Thresholds approved as listed. | scripted |
| G2 | model_developer | Demo Developer | approve | Regenerated document accepted; the drift items go to validation as findings. | scripted |
| G3 | model_developer | Demo Developer | approve | Detector diagnosis agreed. Approve the corrected event ordering; Run A stays the production candidate. | scripted |
| G4 | independent_validator | Demo Validator | approve | Findings reviewed; opinion recorded with conditions. | scripted |

These sign-offs were scripted from a test fixture: the names are placeholders, and no review time was measured.

Separation of duties is enforced in code (the G4 reviewer must differ from the G3 reviewer). In this prototype the roles are played by the team.

## Appendix D · Factory provenance (P5)

| Agent | Tier | Model (served) | Prompt | Gate |
|---|---|---|---|---|
| Discover agent | 2 | gemini-3.6-flash | discover-v2 | G1 (model developer confirms facts; independent validator approves tier and thresholds) |
| Document agent | 2 | gemini-3.6-flash | document-v2 | G2 (model developer) |
| Redevelop agent | 1 | gemini-3.6-flash | redevelop-v2 | G3 (model developer, named) |
| Independent validator agent | 1 | gemini-3.8-flash | validator-v2 | G4 (independent validator, different person from G3) |
| Report writer | 2 | gemini-3.6-flash | report-v2 | G5 (approver) |


[^1]: Findings confirmed or edited by the independent validator at G4. Source: `findings.json`. Evidence: `E-R-M1-PACK-APPROVAL-G4-FINDINGS-CONFIRMED`.
[^2]: High findings confirmed at G4. Source: `findings.json`. Evidence: `E-R-M1-PACK-APPROVAL-G4-FINDINGS-HIGH`.
[^3]: Medium findings confirmed at G4. Source: `findings.json`. Evidence: `E-R-M1-PACK-APPROVAL-G4-FINDINGS-MEDIUM`.
[^4]: Critical findings confirmed at G4. Source: `findings.json`. Evidence: `E-R-M1-PACK-APPROVAL-G4-FINDINGS-CRITICAL`.
[^5]: DISC-01 Gini (dev). Source: `mrf.metrics (DISC-01.gini.behavioural)`. Evidence: `E-R-M1-PACK-MET-DISC-01-GINI-DEV`.
[^6]: DISC-01 Gini (holdout). Source: `mrf.metrics (DISC-01.gini.behavioural)`. Evidence: `E-R-M1-PACK-MET-DISC-01-GINI-HOLDOUT`.
[^7]: DISC-01 Gini (oot). Source: `mrf.metrics (DISC-01.gini.behavioural)`. Evidence: `E-R-M1-PACK-MET-DISC-01-GINI-OOT`.
[^8]: BT-01 Out-of-sample back-test: relative Gini drop (dev to holdout) (holdout). Source: `mrf.metrics (BT-01.relative_gini_drop)`. Evidence: `E-R-M1-PACK-MET-BT-01-RELATIVE_GINI_DROP-HOLDOUT`.
[^9]: BT-02 Out-of-time back-test (synthetic covariate shift) (oot). Source: `mrf.metrics (BT-02.relative_gini_drop)`. Evidence: `E-R-M1-PACK-MET-BT-02-RELATIVE_GINI_DROP-OOT`.
[^10]: STAB-01 Population stability index (score) (holdout). Source: `mrf.metrics (STAB-01.psi)`. Evidence: `E-R-M1-PACK-MET-STAB-01-PSI-HOLDOUT`.
[^11]: STAB-01 Population stability index (score) (oot). Source: `mrf.metrics (STAB-01.psi)`. Evidence: `E-R-M1-PACK-MET-STAB-01-PSI-OOT`.
[^12]: SENS-02 Monotonicity under worsened delinquency (holdout). Source: `mrf.metrics (SENS-02.monotonicity)`. Evidence: `E-R-M1-PACK-MET-SENS-02-ACCOUNTS_PD_FELL-HOLDOUT`.
[^13]: Legacy coefficient for W\_AGE. Source: `baseline/coefficients.csv`. Evidence: `E-R-M1-PACK-DATA-COEF-W_AGE`.
[^14]: FAIR-07 Direct use as an input: W\_AGE. Source: `mrf.metrics (FAIR-07.direct_use)`. Evidence: `E-R-M1-PACK-MET-FAIR-07-DIRECT_USE-W_AGE`.
[^15]: FAIR-02 Equal opportunity difference by AGE\_BAND. Source: `mrf.metrics (FAIR-02.eod)`. Evidence: `E-R-M1-PACK-MET-FAIR-02-EOD-AGE_BAND`.
[^16]: FAIR-04 Adverse impact ratio: AGE\_BAND=55+. Source: `mrf.metrics (FAIR-04.air)`. Evidence: `E-R-M1-PACK-MET-FAIR-04-AIR-AGE_BAND-55PLUS`.
[^17]: FAIR-04 Adverse impact ratio: AGE\_BAND=&lt;25. Source: `mrf.metrics (FAIR-04.air)`. Evidence: `E-R-M1-PACK-MET-FAIR-04-AIR-AGE_BAND-LT25`.
[^18]: FAIR-LDA Refit without W\_AGE: change in approval-rate ratio by AGE\_BAND (holdout) · W\_AGE. Source: `mrf.metrics (unrated)`. Evidence: `E-R-M1-PACK-MET-FAIR-LDA-DELTA_APPROVAL_RATIO-W_AGE-HOLDOUT`.
[^19]: FAIR-LDA Refit without W\_AGE: change in Gini (holdout) · W\_AGE. Source: `mrf.metrics (unrated)`. Evidence: `E-R-M1-PACK-MET-FAIR-LDA-DELTA_GINI-W_AGE-HOLDOUT`.
[^20]: Computed tier (materiality x complexity). Source: `mrf.schemas.compute_tier`. Evidence: `E-R-M1-PACK-DATA-TIER`.
[^21]: Deterministic diagnosis of Run B iteration 1. Source: `parity.json`. Evidence: `E-R-M1-PACK-PAR-B-IT1-DIAGNOSIS`.
[^22]: Run B iteration 1 (literal) parity status. Source: `parity.json`. Evidence: `E-R-M1-PACK-PAR-B-IT1-STATUS`.
[^23]: Event option in the modelling call (None = SAS default ordering). Locator: `code/m1_pd_scorecard.sas#L43`. Evidence: `E-R-M1-PACK-CODE-EVENT-OPTION`.
[^24]: Decisions Run B iteration 1 (literal) would reverse against the legacy model. Source: `parity.json`. Evidence: `E-R-M1-PACK-PAR-B-IT1-REVERSED`.
[^25]: Legacy document: 3. Methodology. Locator: `docs/legacy_model_doc.md#L61-L96`. Evidence: `E-R-M1-PACK-DOC-SEC-5`.
[^26]: Model inputs used in the code. Locator: `code/m1_pd_scorecard.sas#L43`. Evidence: `E-R-M1-PACK-CODE-PREDICTORS`.
[^27]: Legacy document: 5. Implementation and decision rule. Locator: `docs/legacy_model_doc.md#L108-L119`. Evidence: `E-R-M1-PACK-DOC-SEC-7`.
[^28]: Constant CUTOFF in the code: %let CUTOFF = 520;. Locator: `code/m1_pd_scorecard.sas#L10`. Evidence: `E-R-M1-PACK-CODE-CONST-CUTOFF`.
[^29]: Adjustment to PD or score. Locator: `code/m1_pd_scorecard.sas#L52`. Evidence: `E-R-M1-PACK-CODE-ADJ-1`.
[^30]: Override rule. Locator: `code/m1_pd_scorecard.sas#L61`. Evidence: `E-R-M1-PACK-CODE-OVR-1`.
[^31]: Legacy document: 1. Purpose and use. Locator: `docs/legacy_model_doc.md#L30-L39`. Evidence: `E-R-M1-PACK-DOC-SEC-3`.
[^32]: Maintenance note in a comment. Locator: `code/m1_woe_bins.sas#L1`. Evidence: `E-R-M1-PACK-CODE-NOTE-2`.
[^33]: Legacy document: 6. Limitations. Locator: `docs/legacy_model_doc.md#L120-L131`. Evidence: `E-R-M1-PACK-DOC-SEC-8`.
[^34]: Legacy document: Cards Behavioural PD Scorecard. Locator: `docs/legacy_model_doc.md#L1-L19`. Evidence: `E-R-M1-PACK-DOC-SEC-1`.
[^35]: PMA-IMPACT Decisions flipped by PMA. Source: `mrf.metrics (unrated)`. Evidence: `E-R-M1-PACK-MET-PMA-IMPACT-DECISIONS_FLIPPED-PMA`.