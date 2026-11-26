# M9 · Application credit scorecard (scorecard R package)

**Code Proofline has never seen.** This model was written by others: the R code of the vignette "Developing a Credit
Scorecard" by Shichen Xie and Michael Thomas, shipped with the `scorecard` R package (version 0.4.6, CRAN). It has
no planted defects and no answer key, so whatever Proofline finds in it is not scored against expected findings.

## Contents

| Path | What it is |
|---|---|
| `code/scorecard_demo.R` | The vignette's R chunks, in order and unchanged; the prose is in `docs/` |
| `docs/scorecard_vignette.md` | The vignette itself (`demo.Rmd`), as the model's documentation |
| `LICENSE` | The package's MIT licence (copyright 2019 Shichen Xie) |
| `baseline/` | What the code computed in one run, exported by `scripts/baselines/m9_export.R` |

## Licences and sources

- **Code and vignette:** `scorecard` R package, MIT licence, copyright 2019 Shichen Xie;
  https://github.com/ShichenXie/scorecard. Reproduced unchanged, with its licence file.
- **Data:** `germancredit`, bundled with the package: the Statlog German Credit data, UCI Machine Learning
  Repository dataset 144 (Hofmann, H., 1994), https://doi.org/10.24432/C5NC77, CC BY 4.0. The prepared file
  `data/prepared/m9_germancredit.csv` adds a row number (`app_id`) and the train/test split the code made (`split`:
  DEV for train, HOLDOUT for test). No personal data.

## How the baseline was produced

The code writes no files, so `scripts/baselines/m9_export.R` runs it as published and saves what it computed:
the scored rows (WoE values, `pd` from the selected model `m2`, `score` from the card), the coefficients and the
bins. The code sets no cut-off, so there are no approve or decline decisions. Run from the repository root on
15 Nov 2026 with R 4.6.1 and scorecard 0.4.6:

```bash
Rscript scripts/baselines/m9_export.R legacy_models/m9_scorecard_r data/prepared/m9_germancredit.csv
cd legacy_models/m9_scorecard_r/baseline && shasum -a 256 *.csv logs/* > SHA256SUMS
```
