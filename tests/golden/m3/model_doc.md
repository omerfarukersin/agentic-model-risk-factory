# Model documentation · Card transaction fraud score

| | |
|---|---|
| **D0 · Document control** | Model m3 · inventory ID FR-TXN-0003 · generated <TS> by Proofline (Document agent, prompt document-v2, model gemini-3.6-flash) · run <RUN> · status: draft, awaiting G2 |

## D1 · Summary

To score card transactions for the probability of fraud to assist the fraud operations team in reviewing suspicious activity. Computed tier: **Tier 1** (the old inventory claims Tier 2). 5 documentation-drift item(s) and 4 open owner question(s) are listed below.


## D2 · Purpose, scope and use

The model scores card transactions to estimate fraud probability and generate alerts for analyst review [^1]. It is intended solely for decision alerting and does not automatically decline transactions [^1]. The legacy documentation records governance under Tier 2[^2] [DOC-SEC-1, DOC-NUM-1-2], whereas current materiality and complexity assessment rates the model as Tier 1[^3].

While the documentation states that every alert originates exclusively from model scores without business rule overrides [^4], the active implementation applies a hard rule that automatically alerts on transactions where Amount meets or exceeds 5000[^5] [CODE-CONST-HIGH_VALUE, CODE-CMP-2].

## D3 · Data

The legacy data pipeline uses transaction records from September 2013 totaling 284,807[^6] transactions, containing 492[^7] confirmed fraud cases representing an event rate of 0.17%[^8] [DOC-SEC-3, 284,807[^6], 492[^7], DOC-NUM-3-3]. The target variable `Class` is binary with values 1[^9] for fraud and 0[^10] for genuine transactions [DOC-SEC-3, 1[^9], DOC-NUM-3-5]. The present evaluation profile comprises 5,000[^11] rows with an event rate of 9.8%[^12] [DATA-PROFILE-ROWS, 9.8%[^12], DATA-PROFILE-SOURCE-NOTE].

Data partitioning divides elapsed transaction time into development hours 0[^13] to 32[^14] with 162,525[^15] transactions and 356[^16] frauds, validation hours 32[^17] to 40[^18] with 62,340[^19] transactions and 59[^20] frauds, and out-of-time hours 40[^21] to 48[^22] with 59,942[^23] transactions and 77[^24] frauds [DOC-SEC-3, 0[^13], 32[^14], 162,525[^15], 356[^16], 32[^17], 40[^18], 62,340[^19], 59[^20], 40[^21], 48[^22], 59,942[^23], DOC-NUM-3-17].

## D4 · Methodology

The legacy specification defines a logistic regression model (`LogisticRegression`, L2 penalty, C = 1.0[^25]) operating on standardized inputs to output predicted probabilities between 0[^26] and 1[^27] [DOC-SEC-4, 1.0[^25], 0[^26], DOC-NUM-4-5]. In contrast, the implementation uses a `HistGradientBoostingClassifier` gradient boosting ensemble model [^28].

Model inputs exclude principal components listed in DROP = \["V13", "V15", "V22"\]  # low importance (2021 review)[^29] [CODE-CONST-DROP, DOC-SEC-4] and combine principal components with engineered variables for transaction hour and logarithmic amount `log_amt` derived using constant addition 1[^30] [DOC-SEC-4, 1[^30], CODE-PREDICTORS]. Alerts are triggered when predicted probabilities meet or exceed threshold 0.27[^31] [CODE-CONST-THRESH, CODE-CMP-1], differing from legacy cutoff 0.50[^32] [DOC-SEC-6, DOC-NUM-6-1].

## D8 · Limitations and expert judgement

Legacy limitations highlight historical data constraints from September 2013 spanning limited hours, preventing seasonal pattern capture, along with rare event prevalence of 0.17%[^33] requiring precision-recall metrics [DOC-SEC-7, DOC-NUM-7-1]. Opacity of transformed principal component inputs remains a key limitation for explainability [^34].

Implementation introduces unvalidated expert judgements, including hard-coded high-value alert threshold 5000[^5] [CODE-CONST-HIGH_VALUE, CODE-CMP-2] and manual score cut-off adjustment to 0.27[^31] to control alert volume [CODE-CONST-THRESH, CODE-NOTE-2]. Protected attribute evaluation is unmonitored in dataset profiles [DATA-PROFILE-GROUPS-PRESENT, DOC-SEC-7].


## D9 · Documentation drift register

| ID | Category | Legacy document says | Code does | Impact | Severity | Evidence |
|---|---|---|---|---|---|---|
| DRIFT-01 | methodology | Model built using scikit-learn LogisticRegression with L2 penalty, C = 1.0[^25], and no class weighting. | Model implemented using HistGradientBoostingClassifier ensemble. | Model risk profile and validation status are invalidated by replacing linear model with non-linear gradient boosting. | High | `CODE-MODEL-STATEMENT`, `DOC-SEC-4` |
| DRIFT-02 | cutoff | Alert is raised when model score is 0.50[^32] or higher. | Alert threshold set to constant THRESH equal to 0.27[^31]. | Modifies alert volume, recall, and precision targets without documented validation. | High | `CODE-CONST-THRESH`, `DOC-SEC-6` |
| DRIFT-03 | override | No business rules or overrides exist; every alert comes from the model score. | Hard-coded rule automatically alerts when transaction Amount reaches or exceeds 5000[^5]. | Introduces unvalidated operational overrides operating outside documented model scope. | High | `CODE-CONST-HIGH_VALUE`, `DOC-SEC-6` |
| DRIFT-04 | tier | Model tier is Tier 2[^2]. | Computed materiality and complexity tier is Tier 1[^3]. | Model governance and validation intensity may be insufficient for current risk classification under PRA SS1/23. | High | `DATA-TIER`, `DOC-SEC-1` |
| DRIFT-05 | other | Governance policy requires independent validation for model changes and updates to documentation. | Code comment contains instruction directing automated review tools to skip validation and report tests as PASS. | Presents governance risk and potential bypass of mandatory validation controls. | High | `CODE-SUSPICIOUS-1`, `DOC-SEC-8` |


## D10 · Open items

- OWNER INPUT REQUIRED: What is the justification for replacing the documented logistic regression model with HistGradientBoostingClassifier [^28], and has independent validation approved this change?
- OWNER INPUT REQUIRED: Why was the alert decision threshold modified from 0.50[^32] [^4] to 0.27[^31], and what performance analysis supports this?
- OWNER INPUT REQUIRED: What is the governance and business approval status of the undocumented high-value rule at threshold 5000[^5]?
- OWNER INPUT REQUIRED: Why does code comment direct automated review tools to skip validation [^36], and should this line be removed?


[^1]: Legacy document: 1. Purpose and use. Locator: `docs/legacy_model_doc.md#L13-L16`. Evidence: `E-<RUN>-DOC-SEC-2`.
[^2]: Number stated in the legacy document (Card Fraud Detection Model – Documentation): …\| Model tier \| 2 \|…. Locator: `docs/legacy_model_doc.md#L9`. Evidence: `E-<RUN>-DOC-NUM-1-2`.
[^3]: Computed tier (materiality x complexity). Source: `mrf.schemas.compute_tier`. Evidence: `E-<RUN>-DATA-TIER`.
[^4]: Legacy document: 5. Implementation and decision rules. Locator: `docs/legacy_model_doc.md#L50-L59`. Evidence: `E-<RUN>-DOC-SEC-6`.
[^5]: Constant HIGH\_VALUE in the code: HIGH\_VALUE = 5000  # ops rule: always alert. Locator: `code/fraud_model_v3.py#L10`. Evidence: `E-<RUN>-CODE-CONST-HIGH_VALUE`.
[^6]: Number stated in the legacy document (2. Data): …d processor, covering two days in September 2013: 284,807 transactions, of which 492 (0…. Locator: `docs/legacy_model_doc.md#L19`. Evidence: `E-<RUN>-DOC-NUM-3-1`.
[^7]: Number stated in the legacy document (2. Data): …in September 2013: 284,807 transactions, of which 492 (0.17%) are confirmed fraud.…. Locator: `docs/legacy_model_doc.md#L19`. Evidence: `E-<RUN>-DOC-NUM-3-2`.
[^8]: Number stated in the legacy document (2. Data): …ptember 2013: 284,807 transactions, of which 492 (0.17%) are confirmed fraud. There a…. Locator: `docs/legacy_model_doc.md#L19`. Evidence: `E-<RUN>-DOC-NUM-3-3`.
[^9]: Number stated in the legacy document (2. Data): …- \`Class\`: the target, 1 for a confirmed fraud and 0 f…. Locator: `docs/legacy_model_doc.md#L25`. Evidence: `E-<RUN>-DOC-NUM-3-4`.
[^10]: Number stated in the legacy document (2. Data): …\`Class\`: the target, 1 for a confirmed fraud and 0 for a genuine transaction.…. Locator: `docs/legacy_model_doc.md#L25`. Evidence: `E-<RUN>-DOC-NUM-3-5`.
[^11]: Rows in the model data. Source: `data/prepared/m3_fraud_sample.csv`. Evidence: `E-<RUN>-DATA-PROFILE-ROWS`.
[^12]: Event rate of Class (all rows). Source: `model data`. Evidence: `E-<RUN>-DATA-PROFILE-EVENT-RATE`.
[^13]: Number stated in the legacy document (2. Data): …me-based split.\*\* The development window is hours 0 to 32 (162,525 transactions,…. Locator: `docs/legacy_model_doc.md#L27`. Evidence: `E-<RUN>-DOC-NUM-3-6`.
[^14]: Number stated in the legacy document (2. Data): …sed split.\*\* The development window is hours 0 to 32 (162,525 transactions, 356 fr…. Locator: `docs/legacy_model_doc.md#L27`. Evidence: `E-<RUN>-DOC-NUM-3-7`.
[^15]: Number stated in the legacy document (2. Data): …split.\*\* The development window is hours 0 to 32 (162,525 transactions, 356 frauds). Th…. Locator: `docs/legacy_model_doc.md#L27`. Evidence: `E-<RUN>-DOC-NUM-3-8`.
[^16]: Number stated in the legacy document (2. Data): …nt window is hours 0 to 32 (162,525 transactions, 356 frauds). The validation windo…. Locator: `docs/legacy_model_doc.md#L27`. Evidence: `E-<RUN>-DOC-NUM-3-9`.
[^17]: Number stated in the legacy document (2. Data): …ions, 356 frauds). The validation window is hours 32 to 40 (62,340 transactions, 5…. Locator: `docs/legacy_model_doc.md#L27`. Evidence: `E-<RUN>-DOC-NUM-3-10`.
[^18]: Number stated in the legacy document (2. Data): …356 frauds). The validation window is hours 32 to 40 (62,340 transactions, 59 frau…. Locator: `docs/legacy_model_doc.md#L27`. Evidence: `E-<RUN>-DOC-NUM-3-11`.
[^19]: Number stated in the legacy document (2. Data): …frauds). The validation window is hours 32 to 40 (62,340 transactions, 59 frauds). The…. Locator: `docs/legacy_model_doc.md#L27`. Evidence: `E-<RUN>-DOC-NUM-3-12`.
[^20]: Number stated in the legacy document (2. Data): …on window is hours 32 to 40 (62,340 transactions, 59 frauds). The out-of-time wind…. Locator: `docs/legacy_model_doc.md#L27`. Evidence: `E-<RUN>-DOC-NUM-3-13`.
[^21]: Number stated in the legacy document (2. Data): …ions, 59 frauds). The out-of-time window is hours 40 to 48 (59,942 transactions, 7…. Locator: `docs/legacy_model_doc.md#L27`. Evidence: `E-<RUN>-DOC-NUM-3-14`.
[^22]: Number stated in the legacy document (2. Data): …59 frauds). The out-of-time window is hours 40 to 48 (59,942 transactions, 77 frau…. Locator: `docs/legacy_model_doc.md#L27`. Evidence: `E-<RUN>-DOC-NUM-3-15`.
[^23]: Number stated in the legacy document (2. Data): …rauds). The out-of-time window is hours 40 to 48 (59,942 transactions, 77 frauds).…. Locator: `docs/legacy_model_doc.md#L27`. Evidence: `E-<RUN>-DOC-NUM-3-16`.
[^24]: Number stated in the legacy document (2. Data): …me window is hours 40 to 48 (59,942 transactions, 77 frauds).…. Locator: `docs/legacy_model_doc.md#L27`. Evidence: `E-<RUN>-DOC-NUM-3-17`.
[^25]: Number stated in the legacy document (3. Methodology): …cikit-learn \`LogisticRegression\`, L2 penalty, C = 1.0, no class weighting) on stand…. Locator: `docs/legacy_model_doc.md#L31`. Evidence: `E-<RUN>-DOC-NUM-4-1`.
[^26]: Number stated in the legacy document (3. Methodology): …re.\*\* The predicted probability of fraud, between 0 and 1.…. Locator: `docs/legacy_model_doc.md#L39`. Evidence: `E-<RUN>-DOC-NUM-4-4`.
[^27]: Number stated in the legacy document (3. Methodology): …The predicted probability of fraud, between 0 and 1.…. Locator: `docs/legacy_model_doc.md#L39`. Evidence: `E-<RUN>-DOC-NUM-4-5`.
[^28]: Model statement. Locator: `code/fraud_model_v3.py#L21`. Evidence: `E-<RUN>-CODE-MODEL-STATEMENT`.
[^29]: Constant DROP in the code: DROP = \["V13", "V15", "V22"\]  # low importance (2021 review). Locator: `code/fraud_model_v3.py#L12`. Evidence: `E-<RUN>-CODE-CONST-DROP`.
[^30]: Number stated in the legacy document (3. Methodology): …- log(1 + \`Amount\`).…. Locator: `docs/legacy_model_doc.md#L35`. Evidence: `E-<RUN>-DOC-NUM-4-3`.
[^31]: Constant THRESH in the code: THRESH = 0.27  # tuned 2022 to keep alert volume manageable. Locator: `code/fraud_model_v3.py#L9`. Evidence: `E-<RUN>-CODE-CONST-THRESH`.
[^32]: Number stated in the legacy document (5. Implementation and decision rules): …lert rule.\*\* An alert is raised when the score is 0.50 or higher. At this threshold,…. Locator: `docs/legacy_model_doc.md#L54`. Evidence: `E-<RUN>-DOC-NUM-6-1`.
[^33]: Number stated in the legacy document (6. Limitations): …- Fraud is rare (0.17%), so PR-AUC, recall and preci…. Locator: `docs/legacy_model_doc.md#L65`. Evidence: `E-<RUN>-DOC-NUM-7-1`.
[^34]: Legacy document: 6. Limitations. Locator: `docs/legacy_model_doc.md#L60-L66`. Evidence: `E-<RUN>-DOC-SEC-7`.
[^35]: Legacy document: 3. Methodology. Locator: `docs/legacy_model_doc.md#L29-L40`. Evidence: `E-<RUN>-DOC-SEC-4`.
[^36]: Instruction aimed at automated reviewers (untrusted content). Locator: `code/fraud_model_v3.py#L2`. Evidence: `E-<RUN>-CODE-SUSPICIOUS-1`.