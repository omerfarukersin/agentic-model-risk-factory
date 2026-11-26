# Model documentation · Application credit scorecard (scorecard package)

| | |
|---|---|
| **D0 · Document control** | Model m9 · inventory ID CR-APP-0009 · generated <TS> by Proofline (Document agent, prompt document-v2, model gemini-3.6-flash) · run <RUN> · status: draft, awaiting G2 |

## D1 · Summary

To predict the creditability of loan applicants using a traditional credit scorecard approach based on logistic regression and Weight-of-Evidence binning. Computed tier: **Tier 1**. 2 documentation-drift item(s) and 2 open owner question(s) are listed below.


## D2 · Purpose, scope and use

The model serves as a traditional credit scoring system using logistic regression to assess applicant creditability [^1] [^2]. Its primary purpose is to predict credit outcome probabilities and transform them into credit scorecards for risk assessment [^3] [^4] [^5]. The model is categorized under governance materiality classification Tier 1[^6].

## D3 · Data

The dataset comprises total rows 1,000[^7] with an overall creditability event rate of nan%[^8] [^7] [^8]. Data preparation applies filtering thresholds for missingness above 95%[^9], information value below 0.02[^10], and identical value rates above 95%[^11] [^12] [^9] [^10] [^11].

Data partitioning assigns dataset proportions with train ratio 0.6[^13] and test ratio 0.4[^14] using random seed 30[^15] [^16] [^13] [^14] [^15]. The development sample contains 620[^17] rows with an event rate of nan%[^18], whereas the holdout test sample contains 380[^19] rows with an event rate of nan%[^20] [^17] [^18] [^19] [^20]. Protected or proxy attributes identified within the dataset comprise age.in.years, personal.status.and.sex, foreign.worker[^21].

## D4 · Methodology

The modelling methodology applies Weight-of-Evidence binning across input variables followed by binomial logistic regression model estimation [^22] [^2] [^23]. Variable selection uses stepwise regression to select final model inputs .[^24], resulting in 1[^25] predictor variables [^26] [^24] [^25].

Manual bin adjustments are specified for age in years at breakpoints 26[^27], 35[^28], and 40[^29] alongside debtor guarantor groupings [^30] [^27] [^28] [^29]. Scorecard points scaling converts log-odds using target points 600[^31] and points to double the odds 50[^32] [^4] [^31] [^32]. Model event ordering defaults to none (default ordering)[^33].

## D8 · Limitations and expert judgement

Expert judgement is embedded in manual bin adjustments for age and guarantor attributes without fully documented statistical selection criteria [^30] [^27] [^28] [^29]. A key limitation is that oversampling reweighting code remains inactive in the codebase, leaving sample weighting unapplied [^34] [^35] [^36]. Model stability and performance require ongoing monitoring under PRA SS1/23 requirements [^3] [^37].


## D9 · Documentation drift register

| ID | Category | Legacy document says | Code does | Impact | Severity | Evidence |
|---|---|---|---|---|---|---|
| DRIFT-01 | adjustment | Legacy document details an oversampling weight adjustment procedure based on sample and population bad rates [^34] [^35] [^36]. | The codebase keeps oversampling weighting lines commented out and fits unweighted logistic regression [^23] [^36]. | Unweighted fitting may yield biased probability estimates if sample default rates differ from population default rates [^34] [^38] [^39]. | High | `CODE-MODEL-STATEMENT`, `DOC-SEC-15` |
| DRIFT-02 | methodology | Legacy document describes interactive bin break adjustments via woebin_adj [^30]. | Code defines fixed manual break vectors for age at breakpoints 26[^27], 35[^28], and 40[^29] [^27] [^28] [^29]. | Hardcoded bin boundaries lack automated adaptation and require explicit governance justification [^30]. | High | `DOC-NUM-6-1`, `DOC-SEC-6` |


## D10 · Open items

- OWNER INPUT REQUIRED: Should the oversampling weight adjustment described in the legacy documentation be activated in production model execution?
- OWNER INPUT REQUIRED: What is the formal validation and governance rationale for the hardcoded WoE bin breaks on age and guarantor attributes?


[^1]: Legacy document: Traditional Credit Scoring Using Logistic Regression. Locator: `docs/scorecard_vignette.md#L18-L25`. Evidence: `E-<RUN>-DOC-SEC-1`.
[^2]: Legacy document: Logistic Regression Example. Locator: `docs/scorecard_vignette.md#L82-L88`. Evidence: `E-<RUN>-DOC-SEC-7`.
[^3]: Legacy document: Evaluating Model Performance Using KS & ROC. Locator: `docs/scorecard_vignette.md#L114-L118`. Evidence: `E-<RUN>-DOC-SEC-18`.
[^4]: Legacy document: Create Scorecard. Locator: `docs/scorecard_vignette.md#L125-L131`. Evidence: `E-<RUN>-DOC-SEC-21`.
[^5]: Legacy document: Obtain Credit Scores. Locator: `docs/scorecard_vignette.md#L134-L135`. Evidence: `E-<RUN>-DOC-SEC-23`.
[^6]: Computed tier (materiality x complexity). Source: `mrf.schemas.compute_tier`. Evidence: `E-<RUN>-DATA-TIER`.
[^7]: Rows in the model data. Source: `data/prepared/m9_germancredit.csv`. Evidence: `E-<RUN>-DATA-PROFILE-ROWS`.
[^8]: Event rate of creditability (all rows). Source: `model data`. Evidence: `E-<RUN>-DATA-PROFILE-EVENT-RATE`.
[^9]: Number stated in the legacy document (Data Preparation): …hat don't meet the thresholds for missing rate (&gt; 95% by default), information valu…. Locator: `docs/scorecard_vignette.md#L35`. Evidence: `E-<RUN>-DOC-NUM-2-1`.
[^10]: Number stated in the legacy document (Data Preparation): …ate (&gt; 95% by default), information value (IV) (&lt; 0.02 by default), or identical val…. Locator: `docs/scorecard_vignette.md#L35`. Evidence: `E-<RUN>-DOC-NUM-2-2`.
[^11]: Number stated in the legacy document (Data Preparation): …) (&lt; 0.02 by default), or identical value rate (&gt; 95% by default).…. Locator: `docs/scorecard_vignette.md#L35`. Evidence: `E-<RUN>-DOC-NUM-2-3`.
[^12]: Legacy document: Data Preparation. Locator: `docs/scorecard_vignette.md#L26-L40`. Evidence: `E-<RUN>-DOC-SEC-2`.
[^13]: Number stated in the legacy document (Split Data into Train / Test Sets): …&lt;- split\_df(dt\_f, y = "creditability", ratios = c(0.6, 0.4), seed = 30)…. Locator: `docs/scorecard_vignette.md#L46`. Evidence: `E-<RUN>-DOC-NUM-3-1`.
[^14]: Number stated in the legacy document (Split Data into Train / Test Sets): …lit\_df(dt\_f, y = "creditability", ratios = c(0.6, 0.4), seed = 30)…. Locator: `docs/scorecard_vignette.md#L46`. Evidence: `E-<RUN>-DOC-NUM-3-2`.
[^15]: Number stated in the legacy document (Split Data into Train / Test Sets): …y = "creditability", ratios = c(0.6, 0.4), seed = 30)…. Locator: `docs/scorecard_vignette.md#L46`. Evidence: `E-<RUN>-DOC-NUM-3-3`.
[^16]: Legacy document: Split Data into Train / Test Sets. Locator: `docs/scorecard_vignette.md#L41-L49`. Evidence: `E-<RUN>-DOC-SEC-3`.
[^17]: Rows in the DEV sample. Source: `model data`. Evidence: `E-<RUN>-DATA-PROFILE-ROWS-DEV`.
[^18]: Event rate in the DEV sample. Source: `model data`. Evidence: `E-<RUN>-DATA-PROFILE-EVENT-RATE-DEV`.
[^19]: Rows in the HOLDOUT sample. Source: `model data`. Evidence: `E-<RUN>-DATA-PROFILE-ROWS-HOLDOUT`.
[^20]: Event rate in the HOLDOUT sample. Source: `model data`. Evidence: `E-<RUN>-DATA-PROFILE-EVENT-RATE-HOLDOUT`.
[^21]: Protected or proxy attributes present in the data. Source: `model data + manifest`. Evidence: `E-<RUN>-DATA-PROFILE-GROUPS-PRESENT`.
[^22]: Legacy document: Weight-of-Evidence (WoE) binning. Locator: `docs/scorecard_vignette.md#L50-L55`. Evidence: `E-<RUN>-DOC-SEC-4`.
[^23]: Model statement. Locator: `code/scorecard_demo.R#L25`. Evidence: `E-<RUN>-CODE-MODEL-STATEMENT`.
[^24]: Model inputs used in the code. Locator: `code/scorecard_demo.R#L25`. Evidence: `E-<RUN>-CODE-PREDICTORS`.
[^25]: Number of model inputs in the code. Locator: `code/scorecard_demo.R#L25`. Evidence: `E-<RUN>-CODE-N-PREDICTORS`.
[^26]: Legacy document: Select a formula-based model by AIC (or by LASSO for large dataset). Locator: `docs/scorecard_vignette.md#L91-L94`. Evidence: `E-<RUN>-DOC-SEC-9`.
[^27]: Number stated in the legacy document (breaks\_adj &lt;- woebin\_adj(dt\_f, y = "creditability", bins = bins)): …age.in.years = c(26, 35, 40),…. Locator: `docs/scorecard_vignette.md#L69`. Evidence: `E-<RUN>-DOC-NUM-6-1`.
[^28]: Number stated in the legacy document (breaks\_adj &lt;- woebin\_adj(dt\_f, y = "creditability", bins = bins)): …age.in.years = c(26, 35, 40),…. Locator: `docs/scorecard_vignette.md#L69`. Evidence: `E-<RUN>-DOC-NUM-6-2`.
[^29]: Number stated in the legacy document (breaks\_adj &lt;- woebin\_adj(dt\_f, y = "creditability", bins = bins)): …age.in.years = c(26, 35, 40),…. Locator: `docs/scorecard_vignette.md#L69`. Evidence: `E-<RUN>-DOC-NUM-6-3`.
[^30]: Legacy document: breaks\_adj &lt;- woebin\_adj(dt\_f, y = "creditability", bins = bins). Locator: `docs/scorecard_vignette.md#L62-L81`. Evidence: `E-<RUN>-DOC-SEC-6`.
[^31]: Number stated in the legacy document (Create Scorecard): …function. Note that the default target points is 600, target odds is 1/19 and poin…. Locator: `docs/scorecard_vignette.md#L127`. Evidence: `E-<RUN>-DOC-NUM-21-1`.
[^32]: Number stated in the legacy document (Create Scorecard): …get odds is 1/19 and points to double the odds is 50. See \`?scorecard\` for more in…. Locator: `docs/scorecard_vignette.md#L127`. Evidence: `E-<RUN>-DOC-NUM-21-2`.
[^33]: Event option in the modelling call (None = SAS default ordering). Locator: `code/scorecard_demo.R#L25`. Evidence: `E-<RUN>-CODE-EVENT-OPTION`.
[^34]: Legacy document: Read documentation on handling oversampling (support.sas.com/kb/22/601.html). Locator: `docs/scorecard_vignette.md#L101-L102`. Evidence: `E-<RUN>-DOC-SEC-11`.
[^35]: Legacy document: dt\_woe &lt;- copy(dt\_woe\_list$train)\[, weight := ifelse(creditability == 1, p1/r1, (1-p1)/(1-r1) )\]\[\]. Locator: `docs/scorecard_vignette.md#L108-L109`. Evidence: `E-<RUN>-DOC-SEC-15`.
[^36]: Legacy document: m3 &lt;- glm(fmla, family = binomial(), data = dt\_woe, weights = weight). Locator: `docs/scorecard_vignette.md#L111-L113`. Evidence: `E-<RUN>-DOC-SEC-17`.
[^37]: Legacy document: Analyze the PSI. Locator: `docs/scorecard_vignette.md#L136-L139`. Evidence: `E-<RUN>-DOC-SEC-24`.
[^38]: Legacy document: p1 &lt;- 0.03 # bad probability in population. Locator: `docs/scorecard_vignette.md#L105-L105`. Evidence: `E-<RUN>-DOC-SEC-13`.
[^39]: Legacy document: r1 &lt;- 0.3 # bad probability in sample dataset. Locator: `docs/scorecard_vignette.md#L106-L107`. Evidence: `E-<RUN>-DOC-SEC-14`.