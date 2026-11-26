# Sample outputs (I-57)

Two runs, generated on 15 Nov 2026 in replay mode with the scripted demo sign-offs (labelled "scripted" in each
report), so a reader can see the deliverables without running the code. Reproduce them with:

```bash
uv run mrf run --model m1 --mode replay --approvals tests/fixtures/approvals/m1_demo.yaml --run-id R-M1-PACK
uv run mrf run --model m2 --mode replay --approvals tests/fixtures/approvals/m2_demo.yaml --run-id R-M2-PACK
```

| Run | Model | Opinion | Validation report | Model document |
|---|---|---|---|---|
| `R-M1-PACK` | M1, credit card PD scorecard (SAS) | Fit with conditions | [PDF](R-M1-PACK/report.pdf) · [Markdown](R-M1-PACK/report.md) · [HTML](R-M1-PACK/report.html) | [Markdown](R-M1-PACK/model_doc.md) · [HTML](R-M1-PACK/model_doc.html) |
| `R-M2-PACK` | M2, loan application scorecard (R) | Not fit | [PDF](R-M2-PACK/report.pdf) · [Markdown](R-M2-PACK/report.md) · [HTML](R-M2-PACK/report.html) | [Markdown](R-M2-PACK/model_doc.md) · [HTML](R-M2-PACK/model_doc.html) |

Each folder also holds the evidence behind the report: `metrics.json` (every test result), `parity.json`,
`coverage.json` (SS1/23), `drift.json`, `findings.json` and `opinion.json`. Aggregates only, never data rows.
`tests/test_docs_consistency.py` checks the README's headline numbers against `R-M1-PACK`.
