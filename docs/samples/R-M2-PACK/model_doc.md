# Model documentation · Private loan application scorecard

| | |
|---|---|
| **D0 · Document control** | Model m2 · inventory ID CR-APP-0002 · generated 2026-11-15 22:53 UTC by Proofline (Document agent, prompt document-v2, model gemini-3.5-flash-lite) · run R-M2-PACK · status: draft, awaiting G2 |

## D1 · Summary

Rank new applications for unsecured private loans by their risk of not being repaid as agreed using a logistic regression scorecard. Computed tier: **Tier 1** (the old inventory claims Tier 2). 3 documentation-drift item(s) and 3 open owner question(s) are listed below.


## D2 · Purpose, scope and use

The scorecard ranks new applications for unsecured private loans by their risk of not being repaid as agreed, as stated in the legacy document [^1]. Underwriting uses the score to accept or decline each application at the point of application [^1].

The scorecard does not set prices or credit limits, and manual referrals are handled by underwriting outside the model [^1].

## D3 · Data

The model data contains 1,000[^2] rows with an event rate of 30.0%[^3] [^2] [^3]. The development sample contains 700[^4] rows with an event rate of 30.0%[^5] [^4] [^5].

The holdout sample contains 300[^6] rows with an event rate of 30.0%[^7] [^6] [^7]. Protected or proxy attributes present in the data include age [^8] [^9].

## D4 · Methodology

The scorecard uses 10[^10] model inputs in the code [^10] and applies logistic regression [^11].

The scaling constants in the code are set to PTS0 equals 600[^12], ODDS0 equals PTS0 &lt;- 600; ODDS0 &lt;- 1/19; PDO &lt;- 50     # scaling (bad:good odds)[^13], and PDO equals 50[^14] [^12] [^13] [^14]. The decision threshold cut-off in the code is set to CUTOFF equals 450[^15].

## D8 · Limitations and expert judgement

The sample is small, comprising 1,000[^16] applications, so the weight of evidence of small classes is uncertain [^16].

Applicant age is used, which is a protected characteristic under the Equality Act 3[^17] [^9].


## D9 · Documentation drift register

| ID | Category | Legacy document says | Code does | Impact | Severity | Evidence |
|---|---|---|---|---|---|---|
| DRIFT-01 | tier | Model tier is stated as 2[^18] in the legacy document | Computed tier is evaluated as Tier 1[^19] | Discrepancy in governance tier classification between documentation and system metadata. | High | `DATA-TIER`, `DOC-NUM-1-2` |
| DRIFT-02 | cutoff | Decision rule specifies acceptance if score is 500[^20] or higher | Code applies threshold CUTOFF equals 450[^15] | Different score thresholds are used for accepting or declining applications between documentation and code implementation. | High | `CODE-CONST-CUTOFF`, `DOC-NUM-11-1` |
| DRIFT-03 | other | Scaling odds are defined with good:bad odds of 50[^21]:1[^22] | Code defines ODDS0 as PTS0 &lt;- 600; ODDS0 &lt;- 1/19; PDO &lt;- 50 # scaling (bad:good odds)[^13] | Inconsistent odds ratio baseline used in score scaling formulas. | Low | `CODE-CONST-ODDS0`, `DOC-NUM-9-2` |


## D10 · Open items

- OWNER INPUT REQUIRED: Confirm whether the model tier should be updated in the documentation to match current computed tier status.
- OWNER INPUT REQUIRED: Reconcile the discrepancy between the legacy decision rule cut-off score and the cut-off implemented in the scoring code.
- OWNER INPUT REQUIRED: Verify the intended baseline odds parameters used in score scaling against the deployed configuration.


[^1]: Legacy document: 1. Purpose and use. Locator: `docs/legacy_model_doc.md#L13-L18`. Evidence: `E-R-M2-PACK-DOC-SEC-2`.
[^2]: Rows in the model data. Source: `data/prepared/m2_south_german_prepared.csv`. Evidence: `E-R-M2-PACK-DATA-PROFILE-ROWS`.
[^3]: Event rate of bad (all rows). Source: `model data`. Evidence: `E-R-M2-PACK-DATA-PROFILE-EVENT-RATE`.
[^4]: Rows in the DEV sample. Source: `model data`. Evidence: `E-R-M2-PACK-DATA-PROFILE-ROWS-DEV`.
[^5]: Event rate in the DEV sample. Source: `model data`. Evidence: `E-R-M2-PACK-DATA-PROFILE-EVENT-RATE-DEV`.
[^6]: Rows in the HOLDOUT sample. Source: `model data`. Evidence: `E-R-M2-PACK-DATA-PROFILE-ROWS-HOLDOUT`.
[^7]: Event rate in the HOLDOUT sample. Source: `model data`. Evidence: `E-R-M2-PACK-DATA-PROFILE-EVENT-RATE-HOLDOUT`.
[^8]: Protected or proxy attributes present in the data. Source: `model data + manifest`. Evidence: `E-R-M2-PACK-DATA-PROFILE-GROUPS-PRESENT`.
[^9]: Legacy document: 6. Limitations. Locator: `docs/legacy_model_doc.md#L97-L103`. Evidence: `E-R-M2-PACK-DOC-SEC-12`.
[^10]: Number of model inputs in the code. Locator: `code/m2_app_scorecard.R#L34`. Evidence: `E-R-M2-PACK-CODE-N-PREDICTORS`.
[^11]: Model statement. Locator: `code/m2_app_scorecard.R#L34`. Evidence: `E-R-M2-PACK-CODE-MODEL-STATEMENT`.
[^12]: Constant PTS0 in the code: PTS0 &lt;- 600; ODDS0 &lt;- 1/19; PDO &lt;- 50     # scaling (bad:good odds). Locator: `code/m2_app_scorecard.R#L8`. Evidence: `E-R-M2-PACK-CODE-CONST-PTS0`.
[^13]: Constant ODDS0 in the code: PTS0 &lt;- 600; ODDS0 &lt;- 1/19; PDO &lt;- 50     # scaling (bad:good odds). Locator: `code/m2_app_scorecard.R#L8`. Evidence: `E-R-M2-PACK-CODE-CONST-ODDS0`.
[^14]: Constant PDO in the code: PTS0 &lt;- 600; ODDS0 &lt;- 1/19; PDO &lt;- 50     # scaling (bad:good odds). Locator: `code/m2_app_scorecard.R#L8`. Evidence: `E-R-M2-PACK-CODE-CONST-PDO`.
[^15]: Constant CUTOFF in the code: CUTOFF &lt;- 450. Locator: `code/m2_app_scorecard.R#L9`. Evidence: `E-R-M2-PACK-CODE-CONST-CUTOFF`.
[^16]: Number stated in the legacy document (6. Limitations): …- The sample is small (1,000 applications), so the WoE of…. Locator: `docs/legacy_model_doc.md#L99`. Evidence: `E-R-M2-PACK-DOC-NUM-12-1`.
[^17]: Number stated in the legacy document (6. Limitations): …ource on which it is reasonable to rely (Schedule 3, paragraph 20A); the supporti…. Locator: `docs/legacy_model_doc.md#L102`. Evidence: `E-R-M2-PACK-DOC-NUM-12-2`.
[^18]: Number stated in the legacy document (Application Scorecard (Private Loans) – Technical Note): …\| Model tier \| 2 \|…. Locator: `docs/legacy_model_doc.md#L9`. Evidence: `E-R-M2-PACK-DOC-NUM-1-2`.
[^19]: Computed tier (materiality x complexity). Source: `mrf.schemas.compute_tier`. Evidence: `E-R-M2-PACK-DATA-TIER`.
[^20]: Number stated in the legacy document (5. Implementation and decision rules): …\*\*Decision rule.\*\* Accept if the score is 500 or higher; otherwise decline.…. Locator: `docs/legacy_model_doc.md#L91`. Evidence: `E-R-M2-PACK-DOC-NUM-11-1`.
[^21]: Number stated in the legacy document (3.5 Score scaling): …standard scaling: 600 points at good:bad odds of 50:1, and 20 points to double th…. Locator: `docs/legacy_model_doc.md#L70`. Evidence: `E-R-M2-PACK-DOC-NUM-9-2`.
[^22]: Number stated in the legacy document (3.5 Score scaling): …andard scaling: 600 points at good:bad odds of 50:1, and 20 points to double the…. Locator: `docs/legacy_model_doc.md#L70`. Evidence: `E-R-M2-PACK-DOC-NUM-9-3`.