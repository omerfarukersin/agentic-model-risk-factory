# Real SAS output for M1, checked against our R emulation

M1's legacy program (`legacy_models/m1_cc_pd_sas/code/m1_pd_scorecard.sas`) was run unchanged on **SAS OnDemand for
Academics** (SAS 9.4, Europe 1) on 7 Nov 2026, on the committed sample of record. This folder holds what SAS wrote,
byte for byte, and the comparison with the R emulation (`scripts/baselines/m1_twin.R`) that is M1's baseline of
record.

| Compared on 30,000 accounts | Largest difference | Tolerance approved at G1 |
|---|---|---|
| Weight-of-evidence values | 0 | 0 |
| 13 coefficients | 8.9e-07 | 1e-06 |
| Probability of default (PD) | 4.6e-07 | 1e-06 |
| PD after the adjustment | 5.3e-07 | 1e-06 |
| Scores, bands, decisions and overrides | **0 mismatches** | identical |

So the R emulation reproduces real SAS output within every parity tolerance, with identical scores and decisions,
and the Python rebuild, which matches the emulation to about 1e-14, therefore matches SAS within the same
tolerances. `tests/data/test_sas_oda_evidence.py` re-checks the checksums and this comparison on every push.

**Why the R emulation stays the baseline of record.** A trial swap passed the baseline's integrity checks and the
parity tests. SAS writes the columns of `scored.csv` in a different order, and one evidence string in M1's hidden
answer key quotes the old order. Only the blind scorer may edit that key, and a frozen baseline changes only with a
decision (D-061).

**What the files are:**
- `coefficients.csv`, `scored.csv`, `score_bands.csv`, `ifrs9_pd_feed.csv`: the program's own exports.
- `logs/m1_results.html`: the listing. PROC LOGISTIC reports "Convergence criterion (GCONV=1E-8) satisfied", 30,000
  observations read and 18,000 used, and models P(BAD_DEV=0): SAS's default event order, which is the planted
  parity trap.
- `logs/m1_run.log`: the part of the log that the program's PROC PRINTTO captured. The run used saspy, which kept
  the rest of the session log, so the SAS version comes from the PROC EXPORT header ("VERSION: 9.4").
- `RUNINFO.yaml`, `SHA256SUMS`, `triangulation.json`: the run record, the checksums and the comparison.

To re-check: `cd docs/evidence/sas_oda_m1 && shasum -a 256 -c SHA256SUMS`, then
`uv run pytest tests/data/test_sas_oda_evidence.py`.

M1 outputs in this folder were generated using SAS software (SAS OnDemand for Academics). Contains data from Yeh, I.
(2009), *Default of Credit Card Clients*, UCI Machine Learning Repository, CC BY 4.0.
