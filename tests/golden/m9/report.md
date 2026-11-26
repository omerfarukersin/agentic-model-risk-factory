# Model validation report · Application credit scorecard (scorecard package)

| | |
|---|---|
| **Model** | m9 · inventory ID CR-APP-0009 · R legacy |
| **Run** | <RUN> · generated <TS> · LLM mode: replay · sign-offs: scripted |
| **Validation opinion** | **Fit with conditions** · scripted sign-off (fixture name: Demo Validator) |
| **Opinion floor (computed by code)** | Fit with conditions |
| **Framework** | Supports PRA SS1/23 evidence (April 2026 text). This report is not a statement of compliance. |

> Produced by Proofline: agents draft, code proves, people sign. Every number in this report was inserted from the
> evidence store; footnotes give the evidence ID and its source.

**Key findings (written by code from the evidence):**

- Documentation drift rated High by code: F-07 (adjustment), F-08 (methodology).

## 1. Executive summary and opinion

This validation report assesses the Application credit scorecard, classified as Tier 1[^1]. The independent validator recorded an overall validation opinion of Fit with conditions, which matches the floor computed by code of Fit with conditions [^2].

A total of 8[^2] findings were confirmed by the validator [^2]. The severity distribution comprises 0[^3] Critical findings [^3], 3[^4] High findings [^4], 5[^5] Medium findings [^5], 0[^6] Low findings [^6], and 0[^7] Observation findings [^7].

The High severity findings identified include F-01 for Jeffreys test grade G3 calibration failure on holdout [^8], F-07 for documentation drift in sample weighting and probability adjustment [^4], and F-08 for documentation drift in binning adjustment cut-points [^4].

The Medium severity findings comprise F-02 for calibration-in-the-large actual-to-expected ratio divergence [^9], F-03 for out-of-sample back-test discriminatory power deterioration [^10], F-04 for predictor information value threshold breaches during variable selection [^11], F-05 for fairness metric disparities across protected age segments [^12], and F-06 for direct incorporation of protected demographic age attribute in model [^13]. Correcting these items supports SS1/23 evidence.

**Validator's rationale:** The High findings must be remediated before the next review; the opinion is the floor computed by code from the confirmed findings.

## 2. Scope, inventory check and tier reassessment

| Field | Value |
|---|---|
| Purpose | To predict the creditability of loan applicants using a traditional credit scorecard approach based on logistic regression and Weight-of-Evidence binning. |
| Intended use | Used in UK retail banking for automated application credit scoring and decision-making on retail loan underwriting. |
| Model type | Logistic Regression (Binomial GLM with Weight-of-Evidence binning) |
| Target | creditability |
| Inputs | 1 variables: . |
| Owner (claimed in the old inventory) | OWNER INPUT REQUIRED |
| Tier (computed) | Tier 1 (materiality 3 × complexity 2) |
| Tier (claimed in old inventory) | — |
| Last validated (claimed) | — |

**Owner input required:**
- What are the specific production data pipelines feeding into this scorecard package?


## 3. Conceptual soundness

| Test | Metric | Split / group | Value | 95% CI | RAG | Evidence |
|---|---|---|---|---|---|---|
| EXPL-01 | Information value: w_status.of.existing.checking.account | dev · w_status.of.existing.checking.account | 0.593 | — | <span class="rag rag-amber">Amber</span> | `MET-EXPL-01-IV-W_STATUS-OF-EXISTING-CHECKING-ACCOUNT-DEV` |
| EXPL-01 | Information value: w_duration.in.month | dev · w_duration.in.month | 0.353 | — | <span class="rag rag-green">Green</span> | `MET-EXPL-01-IV-W_DURATION-IN-MONTH-DEV` |
| EXPL-01 | Information value: w_credit.history | dev · w_credit.history | 0.380 | — | <span class="rag rag-green">Green</span> | `MET-EXPL-01-IV-W_CREDIT-HISTORY-DEV` |
| EXPL-01 | Information value: w_purpose | dev · w_purpose | 0.114 | — | <span class="rag rag-green">Green</span> | `MET-EXPL-01-IV-W_PURPOSE-DEV` |
| EXPL-01 | Information value: w_credit.amount | dev · w_credit.amount | 0.181 | — | <span class="rag rag-green">Green</span> | `MET-EXPL-01-IV-W_CREDIT-AMOUNT-DEV` |
| EXPL-01 | Information value: w_savings.account.and.bonds | dev · w_savings.account.and.bonds | 0.170 | — | <span class="rag rag-green">Green</span> | `MET-EXPL-01-IV-W_SAVINGS-ACCOUNT-AND-BONDS-DEV` |
| EXPL-01 | Information value: w_present.employment.since | dev · w_present.employment.since | 0.106 | — | <span class="rag rag-green">Green</span> | `MET-EXPL-01-IV-W_PRESENT-EMPLOYMENT-SINCE-DEV` |
| EXPL-01 | Information value: w_installment.rate.in.percentage.of.disposable.income | dev · w_installment.rate.in.percentage.of.disposable.income | 0.015 | — | <span class="rag rag-amber">Amber</span> | `MET-EXPL-01-IV-W_INSTALLMENT-RATE-IN-PERCENTAGE-OF-DISPOSABLE-INCOME-DEV` |
| EXPL-01 | Information value: w_other.debtors.or.guarantors | dev · w_other.debtors.or.guarantors | 4.06e-04 | — | <span class="rag rag-amber">Amber</span> | `MET-EXPL-01-IV-W_OTHER-DEBTORS-OR-GUARANTORS-DEV` |
| EXPL-01 | Information value: w_property | dev · w_property | 0.105 | — | <span class="rag rag-green">Green</span> | `MET-EXPL-01-IV-W_PROPERTY-DEV` |
| EXPL-01 | Information value: w_age.in.years | dev · w_age.in.years | 0.161 | — | <span class="rag rag-green">Green</span> | `MET-EXPL-01-IV-W_AGE-IN-YEARS-DEV` |
| EXPL-01 | Information value: w_other.installment.plans | dev · w_other.installment.plans | 0.067 | — | <span class="rag rag-green">Green</span> | `MET-EXPL-01-IV-W_OTHER-INSTALLMENT-PLANS-DEV` |
| EXPL-01 | Information value: w_housing | dev · w_housing | 0.138 | — | <span class="rag rag-green">Green</span> | `MET-EXPL-01-IV-W_HOUSING-DEV` |

## 4. Data

| Item | Value | Evidence |
|---|---|---|
| Event rate of creditability (all rows) | nan% | `DATA-PROFILE-EVENT-RATE` |
| Event rate in the DEV sample | nan% | `DATA-PROFILE-EVENT-RATE-DEV` |
| Event rate in the HOLDOUT sample | nan% | `DATA-PROFILE-EVENT-RATE-HOLDOUT` |
| Protected or proxy attributes present in the data | age.in.years, personal.status.and.sex, foreign.worker | `DATA-PROFILE-GROUPS-PRESENT` |
| Rows in the model data | 1,000 | `DATA-PROFILE-ROWS` |
| Rows in the DEV sample | 620 | `DATA-PROFILE-ROWS-DEV` |
| Rows in the HOLDOUT sample | 380 | `DATA-PROFILE-ROWS-HOLDOUT` |



## 5. Implementation and parity

Not in scope for this model: no rebuild: the literal R porter cannot translate this code (line 1: the R porter cannot translate 'library(scorecard)'); porting it is left to a person. No rebuild or parity evidence is claimed.





## 6. Discrimination and back-testing

| Test | Metric | Split / group | Value | 95% CI | RAG | Evidence |
|---|---|---|---|---|---|---|
| DISC-01 | AUC | dev | 0.823 | [0.788, 0.857] | <span class="rag rag-na">N/A</span> | `MET-DISC-01-AUC-DEV` |
| DISC-01 | Gini | dev | 0.647 | [0.575, 0.713] | <span class="rag rag-green">Green</span> | `MET-DISC-01-GINI-DEV` |
| DISC-03 | KS statistic | dev | 0.552 | [0.488, 0.623] | <span class="rag rag-green">Green</span> | `MET-DISC-03-KS-DEV` |
| DISC-01 | AUC | holdout | 0.807 | [0.765, 0.850] | <span class="rag rag-na">N/A</span> | `MET-DISC-01-AUC-HOLDOUT` |
| DISC-01 | Gini | holdout | 0.613 | [0.530, 0.700] | <span class="rag rag-green">Green</span> | `MET-DISC-01-GINI-HOLDOUT` |
| DISC-03 | KS statistic | holdout | 0.518 | [0.439, 0.610] | <span class="rag rag-green">Green</span> | `MET-DISC-03-KS-HOLDOUT` |
| BT-01 | Out-of-sample back-test: relative Gini drop (dev to holdout) | holdout | 0.051 | [-0.127, 0.205] | <span class="rag rag-amber">Amber</span> | `MET-BT-01-RELATIVE_GINI_DROP-HOLDOUT` |

Model discriminatory power was evaluated across DEV (620[^14] rows) and holdout (380[^15] rows) datasets [^14] [^15]. Gini moves from 0.647[^16] on DEV to 0.613[^17] on holdout [^16] [^17], while AUC changes from 0.823[^18] to 0.807[^19] [^18] [^19] and KS statistic changes from 0.552[^20] to 0.518[^21] [^20] [^21]. Out-of-sample back-test relative Gini drop is 0.051[^10], which led to confirmed finding F-03 [^10]. Population stability remains strong with a score PSI on holdout of 0.025[^22]. However, calibration performance shows notable weaknesses: calibration-in-the-large actual-to-expected ratio shifts from 1.000[^23] on DEV to 1.117[^9] on holdout, resulting in finding F-02 [^23] [^9]. The holdout Hosmer-Lemeshow p-value drops to 0.018[^24], while Brier score is 0.166[^25] with a Brier skill score of 0.234[^26] [^25] [^26]. Crucially, the Jeffreys test flagged 1[^27] red grade on holdout [^27], driven by grade G3 with a p-value of 0.008[^8], giving rise to High finding F-01 [^8]. Additionally, variable selection exhibited IV threshold breaches such as predictor w_other.debtors.or.guarantors with IV of 0.000[^11], recorded in finding F-04 [^11]. Remediating these issues supports SS1/23 evidence for performance tracking.

## 7. Calibration

| Test | Metric | Split / group | Value | 95% CI | RAG | Evidence |
|---|---|---|---|---|---|---|
| CAL-02 | Brier score | dev | 0.149 | — | <span class="rag rag-na">N/A</span> | `MET-CAL-02-BRIER-DEV` |
| CAL-02 | Brier skill score | dev | 0.275 | — | <span class="rag rag-green">Green</span> | `MET-CAL-02-BSS-DEV` |
| CAL-05 | Calibration-in-the-large (A/E) | dev | 1.000 | [0.897, 1.108] | <span class="rag rag-green">Green</span> | `MET-CAL-05-AE_RATIO-DEV` |
| CAL-05 | Calibration slope | dev | 1.000 | [0.820, 1.180] | <span class="rag rag-green">Green</span> | `MET-CAL-05-SLOPE-DEV` |
| CAL-04 | Jeffreys test: section summary | dev | 0.000 | — | <span class="rag rag-green">Green</span> | `MET-CAL-04-RED_GRADES-DEV` |
| CAL-04 | Jeffreys test: portfolio | dev · portfolio | 0.498 | — | <span class="rag rag-green">Green</span> | `MET-CAL-04-JEFFREYS_PVALUE-PORTFOLIO-DEV` |
| CAL-04 | Jeffreys test: grade G1 | dev · G1 | 1.000 | — | <span class="rag rag-green">Green</span> | `MET-CAL-04-JEFFREYS_PVALUE-G1-DEV` |
| CAL-04 | Jeffreys test: grade G2 | dev · G2 | 1.000 | — | <span class="rag rag-green">Green</span> | `MET-CAL-04-JEFFREYS_PVALUE-G2-DEV` |
| CAL-04 | Jeffreys test: grade G3 | dev · G3 | 1.000 | — | <span class="rag rag-green">Green</span> | `MET-CAL-04-JEFFREYS_PVALUE-G3-DEV` |
| CAL-04 | Jeffreys test: grade G4 | dev · G4 | 0.531 | — | <span class="rag rag-green">Green</span> | `MET-CAL-04-JEFFREYS_PVALUE-G4-DEV` |
| CAL-04 | Jeffreys test: grade G5 | dev · G5 | 0.901 | — | <span class="rag rag-green">Green</span> | `MET-CAL-04-JEFFREYS_PVALUE-G5-DEV` |
| CAL-04 | Jeffreys test: grade G6 | dev · G6 | 1.000 | — | <span class="rag rag-green">Green</span> | `MET-CAL-04-JEFFREYS_PVALUE-G6-DEV` |
| CAL-04 | Jeffreys test: grade G7 | dev · G7 | 1.000 | — | <span class="rag rag-green">Green</span> | `MET-CAL-04-JEFFREYS_PVALUE-G7-DEV` |
| CAL-01 | Hosmer-Lemeshow test (information only) | dev | 0.540 | — | <span class="rag rag-na">N/A</span> | `MET-CAL-01-HL_PVALUE-DEV` |
| CAL-02 | Brier score | holdout | 0.166 | — | <span class="rag rag-na">N/A</span> | `MET-CAL-02-BRIER-HOLDOUT` |
| CAL-02 | Brier skill score | holdout | 0.234 | — | <span class="rag rag-green">Green</span> | `MET-CAL-02-BSS-HOLDOUT` |
| CAL-05 | Calibration-in-the-large (A/E) | holdout | 1.117 | [0.975, 1.264] | <span class="rag rag-amber">Amber</span> | `MET-CAL-05-AE_RATIO-HOLDOUT` |
| CAL-05 | Calibration slope | holdout | 0.933 | [0.714, 1.153] | <span class="rag rag-green">Green</span> | `MET-CAL-05-SLOPE-HOLDOUT` |
| CAL-04 | Jeffreys test: section summary | holdout | 1.000 | — | <span class="rag rag-amber">Amber</span> | `MET-CAL-04-RED_GRADES-HOLDOUT` |
| CAL-04 | Jeffreys test: portfolio | holdout · portfolio | 0.077 | — | <span class="rag rag-green">Green</span> | `MET-CAL-04-JEFFREYS_PVALUE-PORTFOLIO-HOLDOUT` |
| CAL-04 | Jeffreys test: grade G1 | holdout · G1 | 0.452 | — | <span class="rag rag-green">Green</span> | `MET-CAL-04-JEFFREYS_PVALUE-G1-HOLDOUT` |
| CAL-04 | Jeffreys test: grade G2 | holdout · G2 | 1.000 | — | <span class="rag rag-green">Green</span> | `MET-CAL-04-JEFFREYS_PVALUE-G2-HOLDOUT` |
| CAL-04 | Jeffreys test: grade G3 | holdout · G3 | 0.008 | — | <span class="rag rag-red">Red</span> | `MET-CAL-04-JEFFREYS_PVALUE-G3-HOLDOUT` |
| CAL-04 | Jeffreys test: grade G4 | holdout · G4 | 1.000 | — | <span class="rag rag-green">Green</span> | `MET-CAL-04-JEFFREYS_PVALUE-G4-HOLDOUT` |
| CAL-04 | Jeffreys test: grade G5 | holdout · G5 | 1.000 | — | <span class="rag rag-green">Green</span> | `MET-CAL-04-JEFFREYS_PVALUE-G5-HOLDOUT` |
| CAL-01 | Hosmer-Lemeshow test (information only) | holdout | 0.018 | — | <span class="rag rag-na">N/A</span> | `MET-CAL-01-HL_PVALUE-HOLDOUT` |

## 8. Stability

| Test | Metric | Split / group | Value | 95% CI | RAG | Evidence |
|---|---|---|---|---|---|---|
| STAB-01 | Population stability index (score) | holdout | 0.025 | [0.022, 0.128] | <span class="rag rag-green">Green</span> | `MET-STAB-01-PSI-HOLDOUT` |

## 9. Sensitivity and explainability

_No results._

## 10. Benchmarking

_No results._

## 11. Fairness and customer outcomes

| Test | Metric | Split / group | Value | 95% CI | RAG | Evidence |
|---|---|---|---|---|---|---|
| FAIR-05 | Observed/expected defaults: AGE_BAND=&lt;25 | AGE_BAND=&lt;25 | 0.961 | [0.803, 1.129] | <span class="rag rag-green">Green</span> | `MET-FAIR-05-OE_RATIO-AGE_BAND-LT25` |
| FAIR-05 | AUC gap: AGE_BAND=&lt;25 | AGE_BAND=&lt;25 | 0.069 | [8.19e-04, 0.147] | <span class="rag rag-amber">Amber</span> | `MET-FAIR-05-AUC_GAP-AGE_BAND-LT25` |
| FAIR-05 | Observed/expected defaults: AGE_BAND=25-34 | AGE_BAND=25-34 | 1.042 | [0.911, 1.165] | <span class="rag rag-green">Green</span> | `MET-FAIR-05-OE_RATIO-AGE_BAND-25-34` |
| FAIR-05 | AUC gap: AGE_BAND=25-34 | AGE_BAND=25-34 | 0.026 | [-0.007, 0.063] | <span class="rag rag-green">Green</span> | `MET-FAIR-05-AUC_GAP-AGE_BAND-25-34` |
| FAIR-05 | Observed/expected defaults: AGE_BAND=35-44 | AGE_BAND=35-44 | 1.162 | [0.957, 1.394] | <span class="rag rag-amber">Amber</span> | `MET-FAIR-05-OE_RATIO-AGE_BAND-35-44` |
| FAIR-05 | AUC gap: AGE_BAND=35-44 | AGE_BAND=35-44 | -0.018 | [-0.067, 0.035] | <span class="rag rag-green">Green</span> | `MET-FAIR-05-AUC_GAP-AGE_BAND-35-44` |
| FAIR-05 | Observed/expected defaults: AGE_BAND=45-54 | AGE_BAND=45-54 | 1.017 | [0.739, 1.303] | <span class="rag rag-green">Green</span> | `MET-FAIR-05-OE_RATIO-AGE_BAND-45-54` |
| FAIR-05 | AUC gap: AGE_BAND=45-54 | AGE_BAND=45-54 | -0.054 | [-0.112, 0.019] | <span class="rag rag-green">Green</span> | `MET-FAIR-05-AUC_GAP-AGE_BAND-45-54` |
| FAIR-05 | Observed/expected defaults: AGE_BAND=55+ | AGE_BAND=55+ | — | — | <span class="rag rag-na">N/A</span> | `MET-FAIR-05-OE_RATIO-AGE_BAND-55PLUS` |
| FAIR-05 | AUC gap: AGE_BAND=55+ | AGE_BAND=55+ | — | — | <span class="rag rag-na">N/A</span> | `MET-FAIR-05-AUC_GAP-AGE_BAND-55PLUS` |
| FAIR-07 | Direct use as an input: w_age.in.years | w_age.in.years | 1.000 | — | <span class="rag rag-amber">Amber</span> | `MET-FAIR-07-DIRECT_USE-W_AGE-IN-YEARS` |
| FAIR-07 | Direct use as an input: foreign.worker | foreign.worker | 0.000 | — | <span class="rag rag-green">Green</span> | `MET-FAIR-07-DIRECT_USE-FOREIGN-WORKER` |
| FAIR-07 | Direct use as an input: personal.status.and.sex (class 'sex_marital_status_combined' not in thresholds.yaml) | personal.status.and.sex | — | — | <span class="rag rag-na">N/A</span> | `MET-FAIR-07-UNCLASSIFIED-PERSONAL-STATUS-AND-SEX` |
| FAIR-LDA | Refit without w_age.in.years: change in Gini | holdout · w_age.in.years | 5.77e-04 | [-0.017, 0.020] | <span class="rag rag-na">N/A</span> | `MET-FAIR-LDA-DELTA_GINI-W_AGE-IN-YEARS-HOLDOUT` |
| FAIR-LDA | Refit without w_age.in.years: change in approval-rate ratio by AGE_BAND | holdout · w_age.in.years | 0.062 | [-0.001, 0.117] | <span class="rag rag-na">N/A</span> | `MET-FAIR-LDA-DELTA_APPROVAL_RATIO-W_AGE-IN-YEARS-HOLDOUT` |

Fairness testing established direct incorporation of the protected demographic attribute w_age.in.years with direct use indicator 1[^13], resulting in finding F-06. Performance parity across age segments shows disparities, including an AUC gap of 0.069[^12] for segment AGE_BAND=<25 [^12] and an observed-to-expected default ratio of 1.162[^28] for segment AGE_BAND=35-44 [^28], which triggered finding F-05. A refit sensitivity analysis excluding w_age.in.years demonstrated an approval-rate ratio delta of 0.062[^29] alongside a Gini delta of 0.001[^30] on holdout [^30]. Addressing demographic attribute usage supports SS1/23 evidence.

**Owner input required.**

- FAIR-07 Direct use as an input: w_age.in.years: Supply the Equality Act 2010 Sch. 3 para 20A evidence for using age: the risk assessment it supports and the reliable data source behind it.
- FAIR-07 Direct use as an input: personal.status.and.sex (class 'sex_marital_status_combined' not in thresholds.yaml): Classify the protected attribute 'personal.status.and.sex' (sex_marital_status_combined) in thresholds.yaml

## 12. Limitations, adjustments, findings and monitoring

The validation highlighted model documentation and governance limitations. Documentation drift in sample weighting and probability adjustment was identified as High finding F-07 [^4], while documentation drift in binning adjustment cut-points was identified as High finding F-08 [^4]. Dataset size represents another constraint, as total model data contains 1,000[^31] rows divided into 620[^14] DEV rows and 380[^15] holdout rows [^31] [^14] [^15]. Future monitoring using an M1 out-of-time sample must treat such data as a synthetic shift to avoid misleading stability conclusions. Resolving documentation drift supports SS1/23 evidence.

**Not tested in this run.** These checks could not reach a result or are outside the prototype's scope; the
opinion does not cover them.

- FAIR-02, FAIR-03 and FAIR-04: not run (the model sets no cut-off, so it makes no approve or decline decisions to compare across groups)
- BT-02 Out-of-time back-test: not run (no out-of-time sample)
- STAB-02 Characteristic stability (CSI): not run (no out-of-time sample)
- EXPL-02 Coefficient signs: not run (the baseline coefficient table is not in the Variable/Estimate form)
- FAIR-03 and FAIR-04 by sex: not run (no attribute classed as sex in the model data)
- PMA-IMPACT Post-model adjustment impact: not run (no score scaling among the baseline outputs)
- BENCH-01 Challenger benchmark: not run (its source columns are defined for M1's data only)
- DQ-01 Data against its dictionary: not run (no data dictionary)
- SENS-02 Delinquency monotonicity: not run (the data has no PAY_0 to PAY_6 delinquency columns)
- FAIR-06 proxy detection (a feature that stands in for a protected characteristic) is not built
- Intersectional fairness (combinations of characteristics) is not built
- Sensitivity tests other than SENS-02 (SENS-01, SENS-03, SENS-04) and stress tests are not built
- CAL-02 compared with the challenger model (Brier skill gap) is in the toolkit but not wired in this build
- EXPL-02 WoE monotonicity (bins ordered by risk) is in the toolkit but not wired in this build


### Findings

| ID | Severity | Finding | SS1/23 | Status | Recommendation |
|---|---|---|---|---|---|
| F-01 | High | **Jeffreys test grade G3 calibration failure on holdout**: CAL-04 · Jeffreys test: grade G3 | SS-3.3b1, SS-2.1, SS-4.2a | confirmed | Investigate the root cause of rating grade G3 under-prediction or over-prediction on holdout data and assess the necessity of recalibration or margin of conservatism adjustments. |
| F-02 | Medium | **Calibration-in-the-large actual-to-expected ratio divergence**: Holdout calibration-in-the-large shows an actual-to-expected (A/E) ratio of 1.117[^9], compared to 1.000[^23] observed in development [^23]. The holdout calibration slope also shifts to 0.933[^32] against the development baseline slope of 1.000[^33], indicating systematic under-estimation of default risk across out-of-sample segments. | SS-3.3b1, SS-2.1, SS-4.2a | confirmed | Review intercept calibration and portfolio event dynamics, establishing an ongoing monitoring threshold for out-of-sample actual-to-expected divergence. |
| F-03 | Medium | **Out-of-sample back-test discriminatory power deterioration**: Discriminatory power back-testing shows a relative Gini drop from development to holdout of 0.051[^10]. Gini moves from 0.647[^16] in development [^16] to 0.613[^17] in holdout [^17], alongside an AUC change from 0.823[^18] down to 0.807[^19] and KS from 0.552[^20] to 0.518[^21]. | SS-3.3b1, SS-2.1, SS-4.4 | confirmed | Document Gini deterioration thresholds in the validation and monitoring framework and test stability across multiple out-of-time sample windows. |
| F-04 | Medium | **Predictor information value threshold breaches during variable selection**: Variable information value metrics flag irregularities against legacy document screening standards [^34] [^35]. The attribute w_status.of.existing.checking.account exhibits an unusually high information value of 0.593[^36], while w_installment.rate.in.percentage.of.disposable.income falls below screening limits with 0.015[^37] and w_other.debtors.or.guarantors yields 0.000[^11]. | SS-4.2a, SS-3.1, SS-3.2a | confirmed | Re-evaluate variable selection criteria, assessing low-information-value predictors for removal and examining extreme information value predictors for potential over-concentration. |
| F-05 | Medium | **Fairness metric disparities across protected age segments**: Flagged: AUC gap: AGE_BAND=<25 (Medium); Observed/expected defaults: AGE_BAND=35-44 (Medium) | SS-3.2b, SS-3.1c, SS-4.2a | confirmed | Conduct fairness and disparate impact analyses across all defined age cohorts to establish whether underwriting or scoring imbalances breach policy tolerance. |
| F-06 | Medium | **Direct incorporation of protected demographic age attribute in model**: The transformation variable w_age.in.years is incorporated directly into the model inputs [^13] [^38]. A leave-one-attribute-out test removing this variable changes the approval rate ratio across age bands by 0.062[^29] while altering Gini by only 0.001[^30]. | SS-3.2b, SS-3.1c, SS-4.2a | confirmed | Evaluate justification for retaining age as a direct score input, balancing legal and conduct requirements against the marginal discriminatory gain. |
| F-07 | High | **Documentation drift in sample weighting and probability adjustment**: Documentation specifies an oversampling correction weight adjustment based on population bad probability and sample bad probability [^39] [^40] [^41] [^42], with training using weighted logistic regression [^43] [^44]. However, the actual code model statement demonstrates an unweighted formulation without applying the specified sample weighting adjustment [^45] [^46]. | SS-3.5a, SS-5.1, SS-3.4, SS-3.5b, SS-4.3 | confirmed | Record the post-model adjustment as unapproved. The model owner then either removes it through change control, with its impact on decisions assessed and approved, or justifies it with results with and without it, its approval and a review or expiry date; the independent validator reviews either outcome: a plan within 90 days, with an interim control. |
| F-08 | High | **Documentation drift in binning adjustment cut-points**: Documentation records manual WoE binning adjustments for age at specific cut-points including 26[^47], 35[^48], and 40[^49] [^50] [^47] [^48] [^49]. The active code implementation deviates from the documented binning specifications, creating a divergence between the documented scoring model and the implementation [^45] [^38]. | SS-3.5a, SS-3.1, SS-3.5b, SS-3.3c, SS-3.4 | confirmed | The model owner decides whether the code or the document reflects the approved model, corrects the other and records the approval (a material change also needs validation): a plan within 90 days, with an interim control. |


---

## Appendix A · SS1/23 coverage

Coverage 46% = Evidenced ÷ (all items − N/A − out of factory scope) = 12 ÷ 26. Out of factory scope: 19 items (firm-level governance). Coverage and test RAG are separate: a Red test can be fully evidenced.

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
| SS-2.4 | 2.4(a),(c)–(f) | Owner, users and developers documented; validators have expertise and standing | Partial | open OWNER INPUT | `APPROVAL-G1-IV-1`, `APPROVAL-G1-MD-1`, `APPROVAL-G2-MD-1`, `APPROVAL-G3-MD-1`, `APPROVAL-G4-FINDINGS-CONFIRMED`, `APPROVAL-G4-FINDINGS-CRITICAL` … |
| SS-2.5 | 2.5(b) | Internal audit can verify controls | Out of factory scope | Internal audit is a firm function. Supporting artefact: the hash-chained audit log exported to runs/&lt;run_id&gt;/audit.jsonl, checked by verify_chain(). |  |
| SS-2.6 | 2.6(b)(i)–(iii) | Vendor models: validated to the firm's standard, own use validated, monitored with own outcomes | Out of factory scope | Applies to the factory's own LLM agents, which are inventoried with agent cards (P5), not to the model under validation. |  |
| SS-3.1 | 3.1(a)–(b) | Clear purpose and design objectives; technique backed by research or practice; compared with alternatives | Evidenced |  | `CODE-MODEL-STATEMENT`, `DOC-GEN-D2-PURPOSE-USE` |
| SS-3.1c | 3.1(c) | Communicate merits, limitations and sensitivities | Evidenced |  | `DOC-GEN-D8-LIMITATIONS-ASSUMPTIONS` |
| SS-3.2a | 3.2(a),(c) | Data suitable and representative; if not, assess the impact and reflect it in the tier | Evidenced |  | `DATA-PROFILE-EVENT-RATE`, `DATA-PROFILE-EVENT-RATE-DEV`, `DATA-PROFILE-EVENT-RATE-HOLDOUT`, `DATA-PROFILE-GROUPS-PRESENT`, `DATA-PROFILE-ROWS`, `DATA-PROFILE-ROWS-DEV` … |
| SS-3.2b | 3.2(b) | No inappropriate bias in the data; data use meets privacy requirements | Partial | open OWNER INPUT | `DATA-PROFILE-GROUPS-PRESENT`, `MET-FAIR-05-AUC_GAP-AGE_BAND-25-34`, `MET-FAIR-05-AUC_GAP-AGE_BAND-35-44`, `MET-FAIR-05-AUC_GAP-AGE_BAND-45-54`, `MET-FAIR-05-AUC_GAP-AGE_BAND-55PLUS`, `MET-FAIR-05-AUC_GAP-AGE_BAND-LT25` … |
| SS-3.2d | 3.2(d)–(e) | Data adjustments and proxies documented, validated and recorded in the inventory; alternative data recorded | Gap | no evidence of type CODE or DATA |  |
| SS-3.3a | 3.3(a), 3.5(b)(iii) | Clear quality tests; outline of the monitoring pack | Evidenced |  | `MET-CAL-01-HL_PVALUE-DEV`, `MET-CAL-02-BRIER-DEV`, `MET-CAL-02-BSS-DEV`, `MET-CAL-04-JEFFREYS_PVALUE-G1-DEV`, `MET-CAL-04-JEFFREYS_PVALUE-G2-DEV`, `MET-CAL-04-JEFFREYS_PVALUE-G3-DEV` … |
| SS-3.3b1 | 3.3(b)(i) | Backward-looking tests across a range of conditions | Evidenced |  | `MET-BT-01-RELATIVE_GINI_DROP-HOLDOUT`, `MET-CAL-01-HL_PVALUE-HOLDOUT`, `MET-CAL-02-BRIER-HOLDOUT`, `MET-CAL-02-BSS-HOLDOUT`, `MET-CAL-04-JEFFREYS_PVALUE-G1-HOLDOUT`, `MET-CAL-04-JEFFREYS_PVALUE-G2-HOLDOUT` … |
| SS-3.3b2 | 3.3(b)(ii) | Forward-looking scenarios; sensitivity analysis to set operating boundaries | Gap | no evidence of type MET |  |
| SS-3.3b3 | 3.3(b)(iii) | Comparison with challenger models | Gap | no evidence of type MET |  |
| SS-3.3c | 3.3(c) | Material change: parallel outcomes analysis of before vs after against actual outcomes | Gap | no evidence of type PAR |  |
| SS-3.4 | 3.4(a)–(g) | Expert-judgement adjustments justified, recorded in the inventory and governed | Gap | no evidence of type CODE or MET or DOC |  |
| SS-3.5a | 3.5(a) | A third party could understand the model and replicate its estimates | Evidenced |  | `DOC-GEN-D9-DRIFT` |
| SS-3.5b | 3.5(b)(i)–(iv) | Documentation covers data, methodology, performance tests, limitations and expert judgement | Evidenced |  | `CODE-MODEL-STATEMENT`, `DOC-GEN-D4-METHOD-MODEL` |
| SS-3.6 | 3.6(a)–(b) | Tested systems with quality and change control; implementation test results documented | Gap | no evidence of type TEST or CODE |  |
| SS-4.1 | 4.1(a)–(e) | Objective validation, independent of developers and owners | Partial | sign-offs scripted (test fixture): the names are placeholders | `APPROVAL-G4-FINDINGS-CONFIRMED`, `APPROVAL-G4-FINDINGS-CRITICAL`, `APPROVAL-G4-FINDINGS-HIGH`, `APPROVAL-G4-FINDINGS-LOW`, `APPROVAL-G4-FINDINGS-MEDIUM`, `APPROVAL-G4-FINDINGS-OBSERVATION` … |
| SS-4.2a | 4.2(a)(i)–(iii) | Review all components and conceptual soundness; critically analyse development evidence and data | Evidenced |  | `MET-EXPL-01-IV-W_AGE-IN-YEARS-DEV`, `MET-EXPL-01-IV-W_CREDIT-AMOUNT-DEV`, `MET-EXPL-01-IV-W_CREDIT-HISTORY-DEV`, `MET-EXPL-01-IV-W_DURATION-IN-MONTH-DEV`, `MET-EXPL-01-IV-W_HOUSING-DEV`, `MET-EXPL-01-IV-W_INSTALLMENT-RATE-IN-PERCENTAGE-OF-DISPOSABLE-INCOME-DEV` … |
| SS-4.2a4 | 4.2(a)(iv) | Evaluate qualitative judgements | Out of factory scope | A judgement of the named human validator. The factory lists the adjustments and OWNER INPUT items and records the IV's disposition at G4. |  |
| SS-4.2a5 | 4.2(a)(v) | Additional testing; review the developer's sensitivity analysis | Evidenced |  | `MET-BT-01-RELATIVE_GINI_DROP-HOLDOUT`, `MET-CAL-01-HL_PVALUE-DEV`, `MET-CAL-01-HL_PVALUE-HOLDOUT`, `MET-CAL-02-BRIER-DEV`, `MET-CAL-02-BRIER-HOLDOUT`, `MET-CAL-02-BSS-DEV` … |
| SS-4.2b | 4.2(b) | Depth of review set by tier | Out of factory scope | Tier-based test profiles are not built (D-014): every model receives the same core suite, which is the Tier 1 depth for the metrics in scope. |  |
| SS-4.3 | 4.3(a)(i)–(iii) | Verify inputs; code that is accurate, controlled and auditable; reporting outputs | Gap | no evidence of type MET or PAR or FC or TEST |  |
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
| `APPROVAL-G4-FINDINGS-CONFIRMED` | APPROVAL | Findings confirmed or edited by the independent validator at G4 | 8 | findings.json |
| `APPROVAL-G4-FINDINGS-CRITICAL` | APPROVAL | Critical findings confirmed at G4 | 0 | findings.json |
| `APPROVAL-G4-FINDINGS-HIGH` | APPROVAL | High findings confirmed at G4 | 3 | findings.json |
| `APPROVAL-G4-FINDINGS-LOW` | APPROVAL | Low findings confirmed at G4 | 0 | findings.json |
| `APPROVAL-G4-FINDINGS-MEDIUM` | APPROVAL | Medium findings confirmed at G4 | 5 | findings.json |
| `APPROVAL-G4-FINDINGS-OBSERVATION` | APPROVAL | Observation findings confirmed at G4 | 0 | findings.json |
| `APPROVAL-G4-IV-1` | APPROVAL | G4 approve by Demo Validator (independent validator) | Demo Validator · approve | audit log |
| `CODE-EVENT-OPTION` | CODE | Event option in the modelling call (None = SAS default ordering) | none (default ordering) | code/scorecard_demo.R#L25 |
| `CODE-MODEL-STATEMENT` | CODE | Model statement | glm( creditability ~ ., family = binomial(), data = dt_woe_list$train) | code/scorecard_demo.R#L25 |
| `CODE-N-PREDICTORS` | CODE | Number of model inputs in the code | 1 | code/scorecard_demo.R#L25 |
| `CODE-PREDICTORS` | CODE | Model inputs used in the code | . | code/scorecard_demo.R#L25 |
| `DATA-PROFILE-EVENT-RATE` | DATA | Event rate of creditability (all rows) | nan% | model data |
| `DATA-PROFILE-EVENT-RATE-DEV` | DATA | Event rate in the DEV sample | nan% | model data |
| `DATA-PROFILE-EVENT-RATE-HOLDOUT` | DATA | Event rate in the HOLDOUT sample | nan% | model data |
| `DATA-PROFILE-GROUPS-PRESENT` | DATA | Protected or proxy attributes present in the data | age.in.years, personal.status.and.sex, foreign.worker | model data + manifest |
| `DATA-PROFILE-ROWS` | DATA | Rows in the model data | 1,000 | data/prepared/m9_germancredit.csv |
| `DATA-PROFILE-ROWS-DEV` | DATA | Rows in the DEV sample | 620 | model data |
| `DATA-PROFILE-ROWS-HOLDOUT` | DATA | Rows in the HOLDOUT sample | 380 | model data |
| `DATA-TIER` | DATA | Computed tier (materiality x complexity) | Tier 1 | mrf.schemas.compute_tier |
| `DOC-GEN-D10-OPEN-ITEMS-OWNER` | DOC | Regenerated documentation D10: Open items | Open items | model_doc.md#d10 |
| `DOC-GEN-D2-PURPOSE-USE` | DOC | Regenerated documentation D2: Purpose, scope and use | Purpose, scope and use | model_doc.md#d2 |
| `DOC-GEN-D3-DATA` | DOC | Regenerated documentation D3: Data | Data | model_doc.md#d3 |
| `DOC-GEN-D4-METHOD-MODEL` | DOC | Regenerated documentation D4: Methodology | Methodology | model_doc.md#d4 |
| `DOC-GEN-D8-LIMITATIONS-ASSUMPTIONS` | DOC | Regenerated documentation D8: Limitations and expert judgement | Limitations and expert judgement | model_doc.md#d8 |
| `DOC-GEN-D9-DRIFT` | DOC | Regenerated documentation D9: Documentation drift | Documentation drift | model_doc.md#d9 |
| `DOC-GENERATED-MODEL-DOC-A1` | DOC | Generated model documentation (draft) | — | <WORKDIR>/runs/<RUN>/evidence/DOC-GENERATED-MODEL-DOC-A1.md |
| `DOC-NUM-2-1` | DOC | Number stated in the legacy document (Data Preparation): …hat don't meet the thresholds for missing rate (&gt; 95% by default), information valu… | 95% | docs/scorecard_vignette.md#L35 |
| `DOC-NUM-2-2` | DOC | Number stated in the legacy document (Data Preparation): …ate (&gt; 95% by default), information value (IV) (&lt; 0.02 by default), or identical val… | 0.02 | docs/scorecard_vignette.md#L35 |
| `DOC-NUM-2-3` | DOC | Number stated in the legacy document (Data Preparation): …) (&lt; 0.02 by default), or identical value rate (&gt; 95% by default).… | 95% | docs/scorecard_vignette.md#L35 |
| `DOC-NUM-21-1` | DOC | Number stated in the legacy document (Create Scorecard): …function. Note that the default target points is 600, target odds is 1/19 and poin… | 600 | docs/scorecard_vignette.md#L127 |
| `DOC-NUM-21-2` | DOC | Number stated in the legacy document (Create Scorecard): …get odds is 1/19 and points to double the odds is 50. See `?scorecard` for more in… | 50 | docs/scorecard_vignette.md#L127 |
| `DOC-NUM-3-1` | DOC | Number stated in the legacy document (Split Data into Train / Test Sets): …&lt;- split_df(dt_f, y = "creditability", ratios = c(0.6, 0.4), seed = 30)… | 0.6 | docs/scorecard_vignette.md#L46 |
| `DOC-NUM-3-2` | DOC | Number stated in the legacy document (Split Data into Train / Test Sets): …lit_df(dt_f, y = "creditability", ratios = c(0.6, 0.4), seed = 30)… | 0.4 | docs/scorecard_vignette.md#L46 |
| `DOC-NUM-3-3` | DOC | Number stated in the legacy document (Split Data into Train / Test Sets): …y = "creditability", ratios = c(0.6, 0.4), seed = 30)… | 30 | docs/scorecard_vignette.md#L46 |
| `DOC-NUM-6-1` | DOC | Number stated in the legacy document (breaks_adj &lt;- woebin_adj(dt_f, y = "creditability", bins = bins)): …age.in.years = c(26, 35, 40),… | 26 | docs/scorecard_vignette.md#L69 |
| `DOC-NUM-6-2` | DOC | Number stated in the legacy document (breaks_adj &lt;- woebin_adj(dt_f, y = "creditability", bins = bins)): …age.in.years = c(26, 35, 40),… | 35 | docs/scorecard_vignette.md#L69 |
| `DOC-NUM-6-3` | DOC | Number stated in the legacy document (breaks_adj &lt;- woebin_adj(dt_f, y = "creditability", bins = bins)): …age.in.years = c(26, 35, 40),… | 40 | docs/scorecard_vignette.md#L69 |
| `DOC-SEC-1` | DOC | Legacy document: Traditional Credit Scoring Using Logistic Regression | ## Traditional Credit Scoring Using Logistic Regression  After installing scorecard via instructions in the [README](https://github.com/ShichenXie/scorecard#Installation) section, load the package into your environment.  ```r library(scorecard) ``` | docs/scorecard_vignette.md#L18-L25 |
| `DOC-SEC-10` | DOC | Legacy document: vif(m2, merge_coef = TRUE) # summary(m2) | # vif(m2, merge_coef = TRUE) # summary(m2) ```  If oversampling is a concern, the following code chunk could be uncommented and run to help adjust for this issue.  ```r | docs/scorecard_vignette.md#L95-L100 |
| `DOC-SEC-11` | DOC | Legacy document: Read documentation on handling oversampling (support.sas.com/kb/22/601.html) | # Read documentation on handling oversampling (support.sas.com/kb/22/601.html) | docs/scorecard_vignette.md#L101-L102 |
| `DOC-SEC-12` | DOC | Legacy document: library(data.table) | # library(data.table) | docs/scorecard_vignette.md#L103-L104 |
| `DOC-SEC-13` | DOC | Legacy document: p1 &lt;- 0.03 # bad probability in population | # p1 &lt;- 0.03 # bad probability in population | docs/scorecard_vignette.md#L105-L105 |
| `DOC-SEC-14` | DOC | Legacy document: r1 &lt;- 0.3 # bad probability in sample dataset | # r1 &lt;- 0.3 # bad probability in sample dataset | docs/scorecard_vignette.md#L106-L107 |
| `DOC-SEC-15` | DOC | Legacy document: dt_woe &lt;- copy(dt_woe_list$train)[, weight := ifelse(creditability == 1, p1/r1, (1-p1)/(1-r1) )][] | # dt_woe &lt;- copy(dt_woe_list$train)[, weight := ifelse(creditability == 1, p1/r1, (1-p1)/(1-r1) )][] | docs/scorecard_vignette.md#L108-L109 |
| `DOC-SEC-16` | DOC | Legacy document: fmla &lt;- as.formula(paste("creditability ~", paste(names(coef(m2))[-1], collapse = "+"))) | # fmla &lt;- as.formula(paste("creditability ~", paste(names(coef(m2))[-1], collapse = "+"))) | docs/scorecard_vignette.md#L110-L110 |
| `DOC-SEC-17` | DOC | Legacy document: m3 &lt;- glm(fmla, family = binomial(), data = dt_woe, weights = weight) | # m3 &lt;- glm(fmla, family = binomial(), data = dt_woe, weights = weight) ``` | docs/scorecard_vignette.md#L111-L113 |
| `DOC-SEC-18` | DOC | Legacy document: Evaluating Model Performance Using KS &amp; ROC | ### Evaluating Model Performance Using KS &amp; ROC  The `perf_eva` function provides model accuracy statistics (such as mse, rmse, logloss, r2, ks, auc, gini) and plots (such as ks, lift, gain, roc, lz, pr, f1, density).  ```r | docs/scorecard_vignette.md#L114-L118 |
| `DOC-SEC-19` | DOC | Legacy document: First, get probabalistic predictions | # First, get probabalistic predictions pred_list &lt;- lapply(dt_woe_list, function(x) predict(m2, x, type = 'response')) | docs/scorecard_vignette.md#L119-L120 |
| `DOC-SEC-2` | DOC | Legacy document: Data Preparation | ### Data Preparation  Let's use the *germancredit* dataset for the purposes of this demonstration.  ```r data("germancredit") str(germancredit) ```  The `var_filter` function drops column variables that don't meet the thresholds for missing rate (&gt; 95% by default), information value (IV) (&lt; 0.02 by default), or identical value rate (&gt; 95% by default).   ```r dt_f &lt;- var_filter(germancredit, y = "creditability") ``` | docs/scorecard_vignette.md#L26-L40 |
| `DOC-SEC-20` | DOC | Legacy document: Then evaluate model accuracy | # Then evaluate model accuracy   perf &lt;- perf_eva(pred = pred_list, label = label_list) ``` | docs/scorecard_vignette.md#L121-L124 |
| `DOC-SEC-21` | DOC | Legacy document: Create Scorecard | ### Create Scorecard  Once the model has been selected, scorecards can be created via the `scorecard` function. Note that the default target points is 600, target odds is 1/19 and points to double the odds is 50. See `?scorecard` for more information on the function and its arguments.  The scorecard can then be applied to the original data using the `scorecard_ply` function. Lastly, a chart encompassing Population Stability Index (PSI) statistics can be rendered via the `perf_psi` function.  ```r | docs/scorecard_vignette.md#L125-L131 |
| `DOC-SEC-22` | DOC | Legacy document: Build the card | # Build the card card &lt;- scorecard(bins_adj, m2) | docs/scorecard_vignette.md#L132-L133 |
| `DOC-SEC-23` | DOC | Legacy document: Obtain Credit Scores | # Obtain Credit Scores score_list &lt;- lapply(dt_list, function(x) scorecard_ply(x, card)) | docs/scorecard_vignette.md#L134-L135 |
| `DOC-SEC-24` | DOC | Legacy document: Analyze the PSI | # Analyze the PSI perf_psi(score = score_list, label = label_list) ``` | docs/scorecard_vignette.md#L136-L139 |
| `DOC-SEC-3` | DOC | Legacy document: Split Data into Train / Test Sets | ### Split Data into Train / Test Sets  When building scorecard models, a subset of the observations should be held out from the data used to train the model (similar to most other traditional modeling approaches), and instead be apportioned to the *test* set. We can perform this sampling to create the *train* and *test* datasets using the `split_df` function.  ```r dt_list &lt;- split_df(dt_f, y = "creditability", ratios = c(0.6, 0.4), seed = 30) label_list &lt;- lapply(dt_list, function(x) x$creditability) ``` | docs/scorecard_vignette.md#L41-L49 |
| `DOC-SEC-4` | DOC | Legacy document: Weight-of-Evidence (WoE) binning | ### Weight-of-Evidence (WoE) binning  Weight-of-Evidence binning is a technique for binning both continuous and categorical independent variables in a way that provides the most robust bifurcation of the data against the dependent variable. This technique can be easily executed across all independent variables using the `woebin` function.  ```r bins &lt;- woebin(dt_f, y = "creditability") | docs/scorecard_vignette.md#L50-L55 |
| `DOC-SEC-5` | DOC | Legacy document: woebin_plot(bins) | # woebin_plot(bins) ```  The user can also adjust bin breaks interactively by using the `woebin_adj` function.  ```r | docs/scorecard_vignette.md#L56-L61 |
| `DOC-SEC-6` | DOC | Legacy document: breaks_adj &lt;- woebin_adj(dt_f, y = "creditability", bins = bins) | # breaks_adj &lt;- woebin_adj(dt_f, y = "creditability", bins = bins) ```  Furthermore, the user can set the bin breaks manually via the `breaks_list = list()` argument in the `woebin` function. Note the use of *%,%* as a separator to create a single bin from two classes in a categorical independent variable.  ```r breaks_adj &lt;- list(   age.in.years = c(26, 35, 40),   other.debtors.or.guarantors = c("none", "co-applicant%,%guarantor") )  bins_adj &lt;- woebin(dt_f, y = "creditability", breaks_list = breaks_adj) ```  Once your WoE bins are established for all desired independent variables, apply the binning logic to the training and test datasets.  ```r dt_woe_list &lt;- lapply(dt_list, function(x) woebin_ply(x, bins_adj)) ``` | docs/scorecard_vignette.md#L62-L81 |
| `DOC-SEC-7` | DOC | Legacy document: Logistic Regression Example | ### Logistic Regression Example  Logistic regression can often be leveraged effectively to assist in building the scorecards.  ```r m1 &lt;- glm( creditability ~ ., family = binomial(), data = dt_woe_list$train) | docs/scorecard_vignette.md#L82-L88 |
| `DOC-SEC-8` | DOC | Legacy document: vif(m1, merge_coef = TRUE) # summary(m1) | # vif(m1, merge_coef = TRUE) # summary(m1) | docs/scorecard_vignette.md#L89-L90 |
| `DOC-SEC-9` | DOC | Legacy document: Select a formula-based model by AIC (or by LASSO for large dataset) | # Select a formula-based model by AIC (or by LASSO for large dataset) m_step &lt;- step(m1, direction = "both", trace = FALSE) m2 &lt;- eval(m_step$call) | docs/scorecard_vignette.md#L91-L94 |
| `MET-BT-01-RELATIVE_GINI_DROP-HOLDOUT` | MET | BT-01 Out-of-sample back-test: relative Gini drop (dev to holdout) (holdout) | 0.051 | mrf.metrics (BT-01.relative_gini_drop) |
| `MET-CAL-01-HL_PVALUE-DEV` | MET | CAL-01 Hosmer-Lemeshow test (information only) (dev) | 0.540 | mrf.metrics (CAL-01.hl_pvalue) |
| `MET-CAL-01-HL_PVALUE-HOLDOUT` | MET | CAL-01 Hosmer-Lemeshow test (information only) (holdout) | 0.018 | mrf.metrics (CAL-01.hl_pvalue) |
| `MET-CAL-02-BRIER-DEV` | MET | CAL-02 Brier score (dev) | 0.149 | mrf.metrics (unrated) |
| `MET-CAL-02-BRIER-HOLDOUT` | MET | CAL-02 Brier score (holdout) | 0.166 | mrf.metrics (unrated) |
| `MET-CAL-02-BSS-DEV` | MET | CAL-02 Brier skill score (dev) | 0.275 | mrf.metrics (CAL-02.bss) |
| `MET-CAL-02-BSS-HOLDOUT` | MET | CAL-02 Brier skill score (holdout) | 0.234 | mrf.metrics (CAL-02.bss) |
| `MET-CAL-04-JEFFREYS_PVALUE-G1-DEV` | MET | CAL-04 Jeffreys test: grade G1 (dev) · G1 | 1 | mrf.metrics (CAL-04.jeffreys_pvalue) |
| `MET-CAL-04-JEFFREYS_PVALUE-G1-HOLDOUT` | MET | CAL-04 Jeffreys test: grade G1 (holdout) · G1 | 0.452 | mrf.metrics (CAL-04.jeffreys_pvalue) |
| `MET-CAL-04-JEFFREYS_PVALUE-G2-DEV` | MET | CAL-04 Jeffreys test: grade G2 (dev) · G2 | 1 | mrf.metrics (CAL-04.jeffreys_pvalue) |
| `MET-CAL-04-JEFFREYS_PVALUE-G2-HOLDOUT` | MET | CAL-04 Jeffreys test: grade G2 (holdout) · G2 | 1 | mrf.metrics (CAL-04.jeffreys_pvalue) |
| `MET-CAL-04-JEFFREYS_PVALUE-G3-DEV` | MET | CAL-04 Jeffreys test: grade G3 (dev) · G3 | 1 | mrf.metrics (CAL-04.jeffreys_pvalue) |
| `MET-CAL-04-JEFFREYS_PVALUE-G3-HOLDOUT` | MET | CAL-04 Jeffreys test: grade G3 (holdout) · G3 | 0.008 | mrf.metrics (CAL-04.jeffreys_pvalue) |
| `MET-CAL-04-JEFFREYS_PVALUE-G4-DEV` | MET | CAL-04 Jeffreys test: grade G4 (dev) · G4 | 0.531 | mrf.metrics (CAL-04.jeffreys_pvalue) |
| `MET-CAL-04-JEFFREYS_PVALUE-G4-HOLDOUT` | MET | CAL-04 Jeffreys test: grade G4 (holdout) · G4 | 1 | mrf.metrics (CAL-04.jeffreys_pvalue) |
| `MET-CAL-04-JEFFREYS_PVALUE-G5-DEV` | MET | CAL-04 Jeffreys test: grade G5 (dev) · G5 | 0.901 | mrf.metrics (CAL-04.jeffreys_pvalue) |
| `MET-CAL-04-JEFFREYS_PVALUE-G5-HOLDOUT` | MET | CAL-04 Jeffreys test: grade G5 (holdout) · G5 | 1 | mrf.metrics (CAL-04.jeffreys_pvalue) |
| `MET-CAL-04-JEFFREYS_PVALUE-G6-DEV` | MET | CAL-04 Jeffreys test: grade G6 (dev) · G6 | 1 | mrf.metrics (CAL-04.jeffreys_pvalue) |
| `MET-CAL-04-JEFFREYS_PVALUE-G7-DEV` | MET | CAL-04 Jeffreys test: grade G7 (dev) · G7 | 1 | mrf.metrics (CAL-04.jeffreys_pvalue) |
| `MET-CAL-04-JEFFREYS_PVALUE-PORTFOLIO-DEV` | MET | CAL-04 Jeffreys test: portfolio (dev) · portfolio | 0.498 | mrf.metrics (CAL-04.jeffreys_pvalue) |
| `MET-CAL-04-JEFFREYS_PVALUE-PORTFOLIO-HOLDOUT` | MET | CAL-04 Jeffreys test: portfolio (holdout) · portfolio | 0.077 | mrf.metrics (CAL-04.jeffreys_pvalue) |
| `MET-CAL-04-RED_GRADES-DEV` | MET | CAL-04 Jeffreys test: section summary (dev) | 0.000 | mrf.metrics (CAL-04.section) |
| `MET-CAL-04-RED_GRADES-HOLDOUT` | MET | CAL-04 Jeffreys test: section summary (holdout) | 1 | mrf.metrics (CAL-04.section) |
| `MET-CAL-05-AE_RATIO-DEV` | MET | CAL-05 Calibration-in-the-large (A/E) (dev) | 1.000 | mrf.metrics (CAL-05.ae_ratio) |
| `MET-CAL-05-AE_RATIO-HOLDOUT` | MET | CAL-05 Calibration-in-the-large (A/E) (holdout) | 1.117 | mrf.metrics (CAL-05.ae_ratio) |
| `MET-CAL-05-SLOPE-DEV` | MET | CAL-05 Calibration slope (dev) | 1.000 | mrf.metrics (CAL-05.slope) |
| `MET-CAL-05-SLOPE-HOLDOUT` | MET | CAL-05 Calibration slope (holdout) | 0.933 | mrf.metrics (CAL-05.slope) |
| `MET-DISC-01-AUC-DEV` | MET | DISC-01 AUC (dev) | 0.823 | mrf.metrics (unrated) |
| `MET-DISC-01-AUC-HOLDOUT` | MET | DISC-01 AUC (holdout) | 0.807 | mrf.metrics (unrated) |
| `MET-DISC-01-GINI-DEV` | MET | DISC-01 Gini (dev) | 0.647 | mrf.metrics (DISC-01.gini.behavioural) |
| `MET-DISC-01-GINI-HOLDOUT` | MET | DISC-01 Gini (holdout) | 0.613 | mrf.metrics (DISC-01.gini.behavioural) |
| `MET-DISC-03-KS-DEV` | MET | DISC-03 KS statistic (dev) | 0.552 | mrf.metrics (DISC-03.ks) |
| `MET-DISC-03-KS-HOLDOUT` | MET | DISC-03 KS statistic (holdout) | 0.518 | mrf.metrics (DISC-03.ks) |
| `MET-EXPL-01-IV-W_AGE-IN-YEARS-DEV` | MET | EXPL-01 Information value: w_age.in.years (dev) · w_age.in.years | 0.161 | mrf.metrics (EXPL-01.iv) |
| `MET-EXPL-01-IV-W_CREDIT-AMOUNT-DEV` | MET | EXPL-01 Information value: w_credit.amount (dev) · w_credit.amount | 0.181 | mrf.metrics (EXPL-01.iv) |
| `MET-EXPL-01-IV-W_CREDIT-HISTORY-DEV` | MET | EXPL-01 Information value: w_credit.history (dev) · w_credit.history | 0.380 | mrf.metrics (EXPL-01.iv) |
| `MET-EXPL-01-IV-W_DURATION-IN-MONTH-DEV` | MET | EXPL-01 Information value: w_duration.in.month (dev) · w_duration.in.month | 0.353 | mrf.metrics (EXPL-01.iv) |
| `MET-EXPL-01-IV-W_HOUSING-DEV` | MET | EXPL-01 Information value: w_housing (dev) · w_housing | 0.138 | mrf.metrics (EXPL-01.iv) |
| `MET-EXPL-01-IV-W_INSTALLMENT-RATE-IN-PERCENTAGE-OF-DISPOSABLE-INCOME-DEV` | MET | EXPL-01 Information value: w_installment.rate.in.percentage.of.disposable.income (dev) · w_installment.rate.in.percentage.of.disposable.income | 0.015 | mrf.metrics (EXPL-01.iv) |
| `MET-EXPL-01-IV-W_OTHER-DEBTORS-OR-GUARANTORS-DEV` | MET | EXPL-01 Information value: w_other.debtors.or.guarantors (dev) · w_other.debtors.or.guarantors | 0.000 | mrf.metrics (EXPL-01.iv) |
| `MET-EXPL-01-IV-W_OTHER-INSTALLMENT-PLANS-DEV` | MET | EXPL-01 Information value: w_other.installment.plans (dev) · w_other.installment.plans | 0.067 | mrf.metrics (EXPL-01.iv) |
| `MET-EXPL-01-IV-W_PRESENT-EMPLOYMENT-SINCE-DEV` | MET | EXPL-01 Information value: w_present.employment.since (dev) · w_present.employment.since | 0.106 | mrf.metrics (EXPL-01.iv) |
| `MET-EXPL-01-IV-W_PROPERTY-DEV` | MET | EXPL-01 Information value: w_property (dev) · w_property | 0.105 | mrf.metrics (EXPL-01.iv) |
| `MET-EXPL-01-IV-W_PURPOSE-DEV` | MET | EXPL-01 Information value: w_purpose (dev) · w_purpose | 0.114 | mrf.metrics (EXPL-01.iv) |
| `MET-EXPL-01-IV-W_SAVINGS-ACCOUNT-AND-BONDS-DEV` | MET | EXPL-01 Information value: w_savings.account.and.bonds (dev) · w_savings.account.and.bonds | 0.170 | mrf.metrics (EXPL-01.iv) |
| `MET-EXPL-01-IV-W_STATUS-OF-EXISTING-CHECKING-ACCOUNT-DEV` | MET | EXPL-01 Information value: w_status.of.existing.checking.account (dev) · w_status.of.existing.checking.account | 0.593 | mrf.metrics (EXPL-01.iv) |
| `MET-FAIR-05-AUC_GAP-AGE_BAND-25-34` | MET | FAIR-05 AUC gap: AGE_BAND=25-34 · AGE_BAND=25-34 | 0.026 | mrf.metrics (FAIR-05.auc_gap) |
| `MET-FAIR-05-AUC_GAP-AGE_BAND-35-44` | MET | FAIR-05 AUC gap: AGE_BAND=35-44 · AGE_BAND=35-44 | -0.018 | mrf.metrics (FAIR-05.auc_gap) |
| `MET-FAIR-05-AUC_GAP-AGE_BAND-45-54` | MET | FAIR-05 AUC gap: AGE_BAND=45-54 · AGE_BAND=45-54 | -0.054 | mrf.metrics (FAIR-05.auc_gap) |
| `MET-FAIR-05-AUC_GAP-AGE_BAND-55PLUS` | MET | FAIR-05 AUC gap: AGE_BAND=55+ · AGE_BAND=55+ | — | mrf.metrics (FAIR-05.auc_gap) |
| `MET-FAIR-05-AUC_GAP-AGE_BAND-LT25` | MET | FAIR-05 AUC gap: AGE_BAND=&lt;25 · AGE_BAND=&lt;25 | 0.069 | mrf.metrics (FAIR-05.auc_gap) |
| `MET-FAIR-05-OE_RATIO-AGE_BAND-25-34` | MET | FAIR-05 Observed/expected defaults: AGE_BAND=25-34 · AGE_BAND=25-34 | 1.042 | mrf.metrics (FAIR-05.oe_ratio) |
| `MET-FAIR-05-OE_RATIO-AGE_BAND-35-44` | MET | FAIR-05 Observed/expected defaults: AGE_BAND=35-44 · AGE_BAND=35-44 | 1.162 | mrf.metrics (FAIR-05.oe_ratio) |
| `MET-FAIR-05-OE_RATIO-AGE_BAND-45-54` | MET | FAIR-05 Observed/expected defaults: AGE_BAND=45-54 · AGE_BAND=45-54 | 1.017 | mrf.metrics (FAIR-05.oe_ratio) |
| `MET-FAIR-05-OE_RATIO-AGE_BAND-55PLUS` | MET | FAIR-05 Observed/expected defaults: AGE_BAND=55+ · AGE_BAND=55+ | — | mrf.metrics (FAIR-05.oe_ratio) |
| `MET-FAIR-05-OE_RATIO-AGE_BAND-LT25` | MET | FAIR-05 Observed/expected defaults: AGE_BAND=&lt;25 · AGE_BAND=&lt;25 | 0.961 | mrf.metrics (FAIR-05.oe_ratio) |
| `MET-FAIR-07-DIRECT_USE-FOREIGN-WORKER` | MET | FAIR-07 Direct use as an input: foreign.worker · foreign.worker | 0.000 | mrf.metrics (FAIR-07.direct_use) |
| `MET-FAIR-07-DIRECT_USE-W_AGE-IN-YEARS` | MET | FAIR-07 Direct use as an input: w_age.in.years · w_age.in.years | 1 | mrf.metrics (FAIR-07.direct_use) |
| `MET-FAIR-07-UNCLASSIFIED-PERSONAL-STATUS-AND-SEX` | MET | FAIR-07 Direct use as an input: personal.status.and.sex (class 'sex_marital_status_combined' not in thresholds.yaml) · personal.status.and.sex | — | mrf.metrics (unrated) |
| `MET-FAIR-LDA-DELTA_APPROVAL_RATIO-W_AGE-IN-YEARS-HOLDOUT` | MET | FAIR-LDA Refit without w_age.in.years: change in approval-rate ratio by AGE_BAND (holdout) · w_age.in.years | 0.062 | mrf.metrics (unrated) |
| `MET-FAIR-LDA-DELTA_GINI-W_AGE-IN-YEARS-HOLDOUT` | MET | FAIR-LDA Refit without w_age.in.years: change in Gini (holdout) · w_age.in.years | 0.001 | mrf.metrics (unrated) |
| `MET-STAB-01-PSI-HOLDOUT` | MET | STAB-01 Population stability index (score) (holdout) | 0.025 | mrf.metrics (STAB-01.psi) |

## Appendix C · Reviewer approvals

| Gate | Role | Reviewer | Decision | Comment | Seconds |
|---|---|---|---|---|---|
| G1 | model_developer | Demo Developer | approve | Code facts confirmed against the source. | scripted |
| G1 | independent_validator | Demo Validator | approve | Tier and thresholds approved. | scripted |
| G2 | model_developer | Demo Developer | approve | Regenerated document accepted; drift goes to validation. | scripted |
| G3 | model_developer | Demo Developer | approve | No rebuild: the porter does not translate the scorecard package; noted. | scripted |
| G4 | independent_validator | Demo Validator | approve | Findings reviewed; opinion at the floor computed by code. | scripted |

These sign-offs were scripted from a test fixture: the names are placeholders, and no review time was measured.

Separation of duties is enforced in code (the G4 reviewer must differ from the G3 reviewer). In this prototype the roles are played by the team.

## Appendix D · Factory provenance (P5)

| Agent | Tier | Model (served) | Prompt | Gate |
|---|---|---|---|---|
| Discover agent | 2 | gemini-3.5-flash-lite | discover-v2 | G1 (model developer confirms facts; independent validator approves tier and thresholds) |
| Document agent | 2 | gemini-3.6-flash | document-v2 | G2 (model developer) |
| Redevelop agent | 1 | gemini-3.5-flash | redevelop-v2 | G3 (model developer, named) |
| Independent validator agent | 1 | gemini-3.8-flash | validator-v2 | G4 (independent validator, different person from G3) |
| Report writer | 2 | gemini-3.6-flash | report-v2 | G5 (approver) |


[^1]: Computed tier (materiality x complexity). Source: `mrf.schemas.compute_tier`. Evidence: `E-<RUN>-DATA-TIER`.
[^2]: Findings confirmed or edited by the independent validator at G4. Source: `findings.json`. Evidence: `E-<RUN>-APPROVAL-G4-FINDINGS-CONFIRMED`.
[^3]: Critical findings confirmed at G4. Source: `findings.json`. Evidence: `E-<RUN>-APPROVAL-G4-FINDINGS-CRITICAL`.
[^4]: High findings confirmed at G4. Source: `findings.json`. Evidence: `E-<RUN>-APPROVAL-G4-FINDINGS-HIGH`.
[^5]: Medium findings confirmed at G4. Source: `findings.json`. Evidence: `E-<RUN>-APPROVAL-G4-FINDINGS-MEDIUM`.
[^6]: Low findings confirmed at G4. Source: `findings.json`. Evidence: `E-<RUN>-APPROVAL-G4-FINDINGS-LOW`.
[^7]: Observation findings confirmed at G4. Source: `findings.json`. Evidence: `E-<RUN>-APPROVAL-G4-FINDINGS-OBSERVATION`.
[^8]: CAL-04 Jeffreys test: grade G3 (holdout). Source: `mrf.metrics (CAL-04.jeffreys_pvalue)`. Evidence: `E-<RUN>-MET-CAL-04-JEFFREYS_PVALUE-G3-HOLDOUT`.
[^9]: CAL-05 Calibration-in-the-large (A/E) (holdout). Source: `mrf.metrics (CAL-05.ae_ratio)`. Evidence: `E-<RUN>-MET-CAL-05-AE_RATIO-HOLDOUT`.
[^10]: BT-01 Out-of-sample back-test: relative Gini drop (dev to holdout) (holdout). Source: `mrf.metrics (BT-01.relative_gini_drop)`. Evidence: `E-<RUN>-MET-BT-01-RELATIVE_GINI_DROP-HOLDOUT`.
[^11]: EXPL-01 Information value: w\_other.debtors.or.guarantors (dev). Source: `mrf.metrics (EXPL-01.iv)`. Evidence: `E-<RUN>-MET-EXPL-01-IV-W_OTHER-DEBTORS-OR-GUARANTORS-DEV`.
[^12]: FAIR-05 AUC gap: AGE\_BAND=&lt;25. Source: `mrf.metrics (FAIR-05.auc_gap)`. Evidence: `E-<RUN>-MET-FAIR-05-AUC_GAP-AGE_BAND-LT25`.
[^13]: FAIR-07 Direct use as an input: w\_age.in.years. Source: `mrf.metrics (FAIR-07.direct_use)`. Evidence: `E-<RUN>-MET-FAIR-07-DIRECT_USE-W_AGE-IN-YEARS`.
[^14]: Rows in the DEV sample. Source: `model data`. Evidence: `E-<RUN>-DATA-PROFILE-ROWS-DEV`.
[^15]: Rows in the HOLDOUT sample. Source: `model data`. Evidence: `E-<RUN>-DATA-PROFILE-ROWS-HOLDOUT`.
[^16]: DISC-01 Gini (dev). Source: `mrf.metrics (DISC-01.gini.behavioural)`. Evidence: `E-<RUN>-MET-DISC-01-GINI-DEV`.
[^17]: DISC-01 Gini (holdout). Source: `mrf.metrics (DISC-01.gini.behavioural)`. Evidence: `E-<RUN>-MET-DISC-01-GINI-HOLDOUT`.
[^18]: DISC-01 AUC (dev). Source: `mrf.metrics (unrated)`. Evidence: `E-<RUN>-MET-DISC-01-AUC-DEV`.
[^19]: DISC-01 AUC (holdout). Source: `mrf.metrics (unrated)`. Evidence: `E-<RUN>-MET-DISC-01-AUC-HOLDOUT`.
[^20]: DISC-03 KS statistic (dev). Source: `mrf.metrics (DISC-03.ks)`. Evidence: `E-<RUN>-MET-DISC-03-KS-DEV`.
[^21]: DISC-03 KS statistic (holdout). Source: `mrf.metrics (DISC-03.ks)`. Evidence: `E-<RUN>-MET-DISC-03-KS-HOLDOUT`.
[^22]: STAB-01 Population stability index (score) (holdout). Source: `mrf.metrics (STAB-01.psi)`. Evidence: `E-<RUN>-MET-STAB-01-PSI-HOLDOUT`.
[^23]: CAL-05 Calibration-in-the-large (A/E) (dev). Source: `mrf.metrics (CAL-05.ae_ratio)`. Evidence: `E-<RUN>-MET-CAL-05-AE_RATIO-DEV`.
[^24]: CAL-01 Hosmer-Lemeshow test (information only) (holdout). Source: `mrf.metrics (CAL-01.hl_pvalue)`. Evidence: `E-<RUN>-MET-CAL-01-HL_PVALUE-HOLDOUT`.
[^25]: CAL-02 Brier score (holdout). Source: `mrf.metrics (unrated)`. Evidence: `E-<RUN>-MET-CAL-02-BRIER-HOLDOUT`.
[^26]: CAL-02 Brier skill score (holdout). Source: `mrf.metrics (CAL-02.bss)`. Evidence: `E-<RUN>-MET-CAL-02-BSS-HOLDOUT`.
[^27]: CAL-04 Jeffreys test: section summary (holdout). Source: `mrf.metrics (CAL-04.section)`. Evidence: `E-<RUN>-MET-CAL-04-RED_GRADES-HOLDOUT`.
[^28]: FAIR-05 Observed/expected defaults: AGE\_BAND=35-44. Source: `mrf.metrics (FAIR-05.oe_ratio)`. Evidence: `E-<RUN>-MET-FAIR-05-OE_RATIO-AGE_BAND-35-44`.
[^29]: FAIR-LDA Refit without w\_age.in.years: change in approval-rate ratio by AGE\_BAND (holdout) · w\_age.in.years. Source: `mrf.metrics (unrated)`. Evidence: `E-<RUN>-MET-FAIR-LDA-DELTA_APPROVAL_RATIO-W_AGE-IN-YEARS-HOLDOUT`.
[^30]: FAIR-LDA Refit without w\_age.in.years: change in Gini (holdout) · w\_age.in.years. Source: `mrf.metrics (unrated)`. Evidence: `E-<RUN>-MET-FAIR-LDA-DELTA_GINI-W_AGE-IN-YEARS-HOLDOUT`.
[^31]: Rows in the model data. Source: `data/prepared/m9_germancredit.csv`. Evidence: `E-<RUN>-DATA-PROFILE-ROWS`.
[^32]: CAL-05 Calibration slope (holdout). Source: `mrf.metrics (CAL-05.slope)`. Evidence: `E-<RUN>-MET-CAL-05-SLOPE-HOLDOUT`.
[^33]: CAL-05 Calibration slope (dev). Source: `mrf.metrics (CAL-05.slope)`. Evidence: `E-<RUN>-MET-CAL-05-SLOPE-DEV`.
[^34]: Legacy document: Data Preparation. Locator: `docs/scorecard_vignette.md#L26-L40`. Evidence: `E-<RUN>-DOC-SEC-2`.
[^35]: Number stated in the legacy document (Data Preparation): …ate (&gt; 95% by default), information value (IV) (&lt; 0.02 by default), or identical val…. Locator: `docs/scorecard_vignette.md#L35`. Evidence: `E-<RUN>-DOC-NUM-2-2`.
[^36]: EXPL-01 Information value: w\_status.of.existing.checking.account (dev). Source: `mrf.metrics (EXPL-01.iv)`. Evidence: `E-<RUN>-MET-EXPL-01-IV-W_STATUS-OF-EXISTING-CHECKING-ACCOUNT-DEV`.
[^37]: EXPL-01 Information value: w\_installment.rate.in.percentage.of.disposable.income (dev). Source: `mrf.metrics (EXPL-01.iv)`. Evidence: `E-<RUN>-MET-EXPL-01-IV-W_INSTALLMENT-RATE-IN-PERCENTAGE-OF-DISPOSABLE-INCOME-DEV`.
[^38]: Model inputs used in the code. Locator: `code/scorecard_demo.R#L25`. Evidence: `E-<RUN>-CODE-PREDICTORS`.
[^39]: Legacy document: Read documentation on handling oversampling (support.sas.com/kb/22/601.html). Locator: `docs/scorecard_vignette.md#L101-L102`. Evidence: `E-<RUN>-DOC-SEC-11`.
[^40]: Legacy document: p1 &lt;- 0.03 # bad probability in population. Locator: `docs/scorecard_vignette.md#L105-L105`. Evidence: `E-<RUN>-DOC-SEC-13`.
[^41]: Legacy document: r1 &lt;- 0.3 # bad probability in sample dataset. Locator: `docs/scorecard_vignette.md#L106-L107`. Evidence: `E-<RUN>-DOC-SEC-14`.
[^42]: Legacy document: dt\_woe &lt;- copy(dt\_woe\_list$train)\[, weight := ifelse(creditability == 1, p1/r1, (1-p1)/(1-r1) )\]\[\]. Locator: `docs/scorecard_vignette.md#L108-L109`. Evidence: `E-<RUN>-DOC-SEC-15`.
[^43]: Legacy document: fmla &lt;- as.formula(paste("creditability ~", paste(names(coef(m2))\[-1\], collapse = "+"))). Locator: `docs/scorecard_vignette.md#L110-L110`. Evidence: `E-<RUN>-DOC-SEC-16`.
[^44]: Legacy document: m3 &lt;- glm(fmla, family = binomial(), data = dt\_woe, weights = weight). Locator: `docs/scorecard_vignette.md#L111-L113`. Evidence: `E-<RUN>-DOC-SEC-17`.
[^45]: Model statement. Locator: `code/scorecard_demo.R#L25`. Evidence: `E-<RUN>-CODE-MODEL-STATEMENT`.
[^46]: Event option in the modelling call (None = SAS default ordering). Locator: `code/scorecard_demo.R#L25`. Evidence: `E-<RUN>-CODE-EVENT-OPTION`.
[^47]: Number stated in the legacy document (breaks\_adj &lt;- woebin\_adj(dt\_f, y = "creditability", bins = bins)): …age.in.years = c(26, 35, 40),…. Locator: `docs/scorecard_vignette.md#L69`. Evidence: `E-<RUN>-DOC-NUM-6-1`.
[^48]: Number stated in the legacy document (breaks\_adj &lt;- woebin\_adj(dt\_f, y = "creditability", bins = bins)): …age.in.years = c(26, 35, 40),…. Locator: `docs/scorecard_vignette.md#L69`. Evidence: `E-<RUN>-DOC-NUM-6-2`.
[^49]: Number stated in the legacy document (breaks\_adj &lt;- woebin\_adj(dt\_f, y = "creditability", bins = bins)): …age.in.years = c(26, 35, 40),…. Locator: `docs/scorecard_vignette.md#L69`. Evidence: `E-<RUN>-DOC-NUM-6-3`.
[^50]: Legacy document: breaks\_adj &lt;- woebin\_adj(dt\_f, y = "creditability", bins = bins). Locator: `docs/scorecard_vignette.md#L62-L81`. Evidence: `E-<RUN>-DOC-SEC-6`.