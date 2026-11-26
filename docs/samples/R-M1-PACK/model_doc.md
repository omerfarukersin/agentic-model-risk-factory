# Model documentation · Credit card behavioural PD scorecard

| | |
|---|---|
| **D0 · Document control** | Model m1 · inventory ID CR-PD-0001 · generated 2026-11-15 22:52 UTC by Proofline (Document agent, prompt document-v2, model gemini-3.6-flash) · run R-M1-PACK · status: draft, awaiting G2 |

## D1 · Summary

OWNER INPUT REQUIRED: purpose (the draft failed the evidence check) Computed tier: **Tier 1** (the old inventory claims Tier 3). 7 documentation-drift item(s) and 6 open owner question(s) are listed below.


## D2 · Purpose, scope and use

The model ranks existing credit card accounts by default risk to support credit line management decisions [^1]. Eligibility for credit limit increases is evaluated based on monthly account scores [^1].

Although the legacy document states that the model is out of scope for provisioning [^1], the scoring code exports an output file for IFRS 9 processing [^2].

Account approval decisioning is governed by a score cut-off threshold evaluated in monthly execution [^3] [^4].

## D3 · Data

The model dataset consists of monthly account snapshots split into development, holdout, and out-of-time partitions [^5]. The development sample contains 18,000[^6] accounts, the holdout contains 6,000[^7] accounts, and the out-of-time sample contains 6,000[^8] accounts, totaling 30,000[^9] accounts [^5] [^9].

The target bad event rate is 20.5%[^10] in development, 20.5%[^11] in holdout, 28.6%[^12] in out-of-time, and 22.1%[^13] across all rows combined [^5] [^13].

Data profiling confirms protected attribute fields exist in the portfolio data [^14]. Model modifications incorporated age into the fitted variable set [^15] [^16].

## D4 · Methodology

The methodology employs logistic regression on weight-of-evidence transformed inputs using SAS PROC LOGISTIC [^17] [^18]. The production code includes 12[^19] predictor variables specified in macro variable MODVARS [^20] [^15].

Model log-odds are transformed into scaling scores using offset 487.1229[^21] and factor 28.8539[^22] [^21] [^22] [^23].

Estimated default probabilities are adjusted via post-model overlay multiplier 1.15[^24] prior to score scaling [^24] [^25]. Decision logic assigns approval status against cut-off 520[^4] alongside override rules P01 and V01 [^4] [^26] [^27].

## D8 · Limitations and expert judgement

The target definition depends on a performance window and non-standard repayment status codes -2[^28] and 0[^29] established through operational interpretation [^5] [^30].

A post-model overlay factor of 1.15[^24] remains active in code despite a noted expiration target date of 31DEC2021 [^24] [^25].

Direct inclusion of age as a model predictor variable introduces model risk around protected characteristics [^30] [^15].


## D9 · Documentation drift register

| ID | Category | Legacy document says | Code does | Impact | Severity | Evidence |
|---|---|---|---|---|---|---|
| DRIFT-01 | variables | The scorecard uses 10[^33] characteristics. | The code uses 12[^19] variables in MODVARS, including W_AGE and W_BAL_GRW3. | Model risk profile and scoring inputs differ from approved specification. | Medium | `CODE-PREDICTORS`, `DOC-SEC-5` |
| DRIFT-02 | cutoff | Approval decision rule cut-off is set to 540[^34]. | The code sets macro constant CUTOFF to 520[^4]. | Alters approval volume and risk acceptance profile. | High | `CODE-CONST-CUTOFF`, `DOC-SEC-7` |
| DRIFT-03 | adjustment | No post-model adjustments or overlays are applied to estimated PD. | The code applies a multiplier PMA_F of 1.15[^24] to calculated PD. | Systematically increases estimated default probabilities. | High | `CODE-ADJ-1`, `DOC-SEC-7` |
| DRIFT-04 | override | No decision overrides are applied. | The code executes decision overrides P01 and V01 based on utilisation, credit limit, arrears, and score criteria. | Bypasses primary scorecard decisioning for specific account segments. | High | `CODE-OVR-1`, `DOC-SEC-7` |
| DRIFT-05 | use | Model is not used for IFRS 9 impairment provisioning and has no downstream consumers. | The code exports an account-level output dataset ifrs9_pd_feed.csv for Finance. | Model outputs are consumed downstream for unapproved accounting use. | Medium | `CODE-NOTE-2`, `DOC-SEC-3` |
| DRIFT-06 | limitation | Age is excluded from the scorecard and used only to monitor outcomes. | Variable W_AGE is included in MODVARS and fitted in the regression model. | Protected characteristic directly influences account risk scoring. | Medium | `CODE-PREDICTORS`, `DOC-SEC-8` |
| DRIFT-07 | tier | Model is classified as Tier 3 based on limited materiality. | Computed model tier is Tier 1[^32]. | Model governance and review frequency may be insufficient for its tier classification. | High | `DATA-TIER`, `DOC-SEC-1` |


## D10 · Open items

- OWNER INPUT REQUIRED: Has the addition of variables W_AGE and W_BAL_GRW3 been formally validated and approved by the model committee?
- OWNER INPUT REQUIRED: Should the expired COVID post-model adjustment multiplier PMA_F be removed from production code?
- OWNER INPUT REQUIRED: Was the reduction of the decision cut-off score from the documented threshold to the code threshold approved?
- OWNER INPUT REQUIRED: Are the automated override rules P01 and V01 documented in strategy guidelines and approved?
- OWNER INPUT REQUIRED: Has the downstream IFRS 9 accounting feed output been validated for financial reporting compliance?
- OWNER INPUT REQUIRED: Will the governance classification be updated from Tier 3 to Tier 1?


[^1]: Legacy document: 1. Purpose and use. Locator: `docs/legacy_model_doc.md#L30-L39`. Evidence: `E-R-M1-PACK-DOC-SEC-3`.
[^2]: Maintenance note in a comment. Locator: `code/m1_woe_bins.sas#L1`. Evidence: `E-R-M1-PACK-CODE-NOTE-2`.
[^3]: Legacy document: 5. Implementation and decision rule. Locator: `docs/legacy_model_doc.md#L108-L119`. Evidence: `E-R-M1-PACK-DOC-SEC-7`.
[^4]: Constant CUTOFF in the code: %let CUTOFF = 520;. Locator: `code/m1_pd_scorecard.sas#L10`. Evidence: `E-R-M1-PACK-CODE-CONST-CUTOFF`.
[^5]: Legacy document: 2. Data and target. Locator: `docs/legacy_model_doc.md#L40-L60`. Evidence: `E-R-M1-PACK-DOC-SEC-4`.
[^6]: Rows in the DEV sample. Source: `model data`. Evidence: `E-R-M1-PACK-DATA-PROFILE-ROWS-DEV`.
[^7]: Rows in the HOLDOUT sample. Source: `model data`. Evidence: `E-R-M1-PACK-DATA-PROFILE-ROWS-HOLDOUT`.
[^8]: Rows in the OOT sample. Source: `model data`. Evidence: `E-R-M1-PACK-DATA-PROFILE-ROWS-OOT`.
[^9]: Rows in the model data. Source: `data/prepared/m1_taiwan_prepared.csv`. Evidence: `E-R-M1-PACK-DATA-PROFILE-ROWS`.
[^10]: Event rate in the DEV sample. Source: `model data`. Evidence: `E-R-M1-PACK-DATA-PROFILE-EVENT-RATE-DEV`.
[^11]: Event rate in the HOLDOUT sample. Source: `model data`. Evidence: `E-R-M1-PACK-DATA-PROFILE-EVENT-RATE-HOLDOUT`.
[^12]: Event rate in the OOT sample. Source: `model data`. Evidence: `E-R-M1-PACK-DATA-PROFILE-EVENT-RATE-OOT`.
[^13]: Event rate of BAD\_FLAG (all rows). Source: `model data`. Evidence: `E-R-M1-PACK-DATA-PROFILE-EVENT-RATE`.
[^14]: Protected or proxy attributes present in the data. Source: `model data + manifest`. Evidence: `E-R-M1-PACK-DATA-PROFILE-GROUPS-PRESENT`.
[^15]: Model inputs used in the code. Locator: `code/m1_pd_scorecard.sas#L43`. Evidence: `E-R-M1-PACK-CODE-PREDICTORS`.
[^16]: Maintenance note in a comment. Locator: `code/m1_pd_scorecard.sas#L11`. Evidence: `E-R-M1-PACK-CODE-NOTE-1`.
[^17]: Legacy document: 3. Methodology. Locator: `docs/legacy_model_doc.md#L61-L96`. Evidence: `E-R-M1-PACK-DOC-SEC-5`.
[^18]: Model statement. Locator: `code/m1_pd_scorecard.sas#L43`. Evidence: `E-R-M1-PACK-CODE-MODEL-STATEMENT`.
[^19]: Number of model inputs in the code. Locator: `code/m1_pd_scorecard.sas#L43`. Evidence: `E-R-M1-PACK-CODE-N-PREDICTORS`.
[^20]: Constant MODVARS in the code: %let MODVARS = W\_DLQ\_CUR W\_DLQ\_MAX5 W\_DLQ\_CNT6 W\_REV\_CNT6 W\_NOUSE\_CNT6 W\_PIF\_CNT6 W\_UTIL\_M1 W\_PAYR\_M1 W\_LIMIT\_BAL W\_PAYA. Locator: `code/m1_pd_scorecard.sas#L12-L13`. Evidence: `E-R-M1-PACK-CODE-CONST-MODVARS`.
[^21]: Constant OFFSET in the code: %let OFFSET = 487.1229;. Locator: `code/m1_pd_scorecard.sas#L9`. Evidence: `E-R-M1-PACK-CODE-CONST-OFFSET`.
[^22]: Constant FACTOR in the code: %let FACTOR = 28.8539;. Locator: `code/m1_pd_scorecard.sas#L8`. Evidence: `E-R-M1-PACK-CODE-CONST-FACTOR`.
[^23]: Scoring formula. Locator: `code/m1_pd_scorecard.sas#L51`. Evidence: `E-R-M1-PACK-CODE-FORMULA-1`.
[^24]: Constant PMA\_F in the code: %let PMA\_F = 1.15;. Locator: `code/m1_pd_scorecard.sas#L11`. Evidence: `E-R-M1-PACK-CODE-CONST-PMA_F`.
[^25]: Adjustment to PD or score. Locator: `code/m1_pd_scorecard.sas#L52`. Evidence: `E-R-M1-PACK-CODE-ADJ-1`.
[^26]: Override rule. Locator: `code/m1_pd_scorecard.sas#L61`. Evidence: `E-R-M1-PACK-CODE-OVR-1`.
[^27]: Override rule. Locator: `code/m1_pd_scorecard.sas#L63`. Evidence: `E-R-M1-PACK-CODE-OVR-2`.
[^28]: Number stated in the legacy document (6. Limitations): …6.3 Repayment status codes -2 and 0 rely on the 2018 interp…. Locator: `docs/legacy_model_doc.md#L126`. Evidence: `E-R-M1-PACK-DOC-NUM-8-1`.
[^29]: Number stated in the legacy document (6. Limitations): …6.3 Repayment status codes -2 and 0 rely on the 2018 interpretati…. Locator: `docs/legacy_model_doc.md#L126`. Evidence: `E-R-M1-PACK-DOC-NUM-8-2`.
[^30]: Legacy document: 6. Limitations. Locator: `docs/legacy_model_doc.md#L120-L131`. Evidence: `E-R-M1-PACK-DOC-SEC-8`.
[^31]: Legacy document: 7. Governance. Locator: `docs/legacy_model_doc.md#L132-L143`. Evidence: `E-R-M1-PACK-DOC-SEC-9`.
[^32]: Computed tier (materiality x complexity). Source: `mrf.schemas.compute_tier`. Evidence: `E-R-M1-PACK-DATA-TIER`.
[^33]: Number stated in the legacy document (3. Methodology): …3.3 \*\*Final characteristics.\*\* The scorecard uses 10 characteristics. Bins are rig…. Locator: `docs/legacy_model_doc.md#L67`. Evidence: `E-R-M1-PACK-DOC-NUM-5-1`.
[^34]: Number stated in the legacy document (5. Implementation and decision rule): …mit increase (decision APPROVE) when its score is 540 or above, that is, bands A an…. Locator: `docs/legacy_model_doc.md#L114`. Evidence: `E-R-M1-PACK-DOC-NUM-7-1`.
[^35]: Legacy document: Cards Behavioural PD Scorecard. Locator: `docs/legacy_model_doc.md#L1-L19`. Evidence: `E-R-M1-PACK-DOC-SEC-1`.