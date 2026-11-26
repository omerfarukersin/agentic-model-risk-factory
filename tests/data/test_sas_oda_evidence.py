"""Real SAS output for M1 (D-061): the committed SAS OnDemand export matches the R-twin baseline of record.

The R emulation stays M1's baseline of record; this folder is the independent check that it reproduces real SAS
output within every parity tolerance, with identical scores and decisions. Runs in CI: every file is committed.
"""

from __future__ import annotations

import hashlib
import html
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = ROOT / "docs" / "evidence" / "sas_oda_m1"
sys.path.insert(0, str(ROOT / "scripts"))

import baseline  # noqa: E402  (scripts/baseline.py: the same comparison the freeze uses)

TOLERANCE = 1e-6  # L1 coefficients and L2 probabilities, as approved at G1 (parity.yaml, C10)


def test_the_sas_files_match_their_checksums() -> None:
    for line in (EVIDENCE / "SHA256SUMS").read_text().splitlines():
        digest, name = line.split(maxsplit=1)
        assert hashlib.sha256((EVIDENCE / name).read_bytes()).hexdigest() == digest, name


def test_the_r_twin_reproduces_real_sas_output_within_tolerance() -> None:
    manifest, mdir = baseline.load_manifest("m1")
    result = baseline.compare_baselines(EVIDENCE, baseline.baseline_dir(manifest, mdir), manifest)
    assert result["rows_matched"] == 30000 and result["coef_terms_matched"] == 13
    assert result["woe_max_abs_diff"] == 0
    assert result["coef_max_abs_diff"] <= TOLERANCE
    assert result["PD_max_abs_diff"] <= TOLERANCE and result["PD_ADJ_max_abs_diff"] <= TOLERANCE
    for key in ("SCORE_mismatches", "BAND_mismatches", "DECISION_mismatches", "OVR_CODE_mismatches"):
        assert result[key] == 0, key
    recorded = json.loads((EVIDENCE / "triangulation.json").read_text())
    assert {
        k: v for k, v in recorded.items() if k != "compared"
    } == result  # the committed summary is current


def test_the_listing_shows_convergence_and_the_sample_sizes() -> None:
    raw = (EVIDENCE / "logs" / "m1_results.html").read_text(errors="replace")
    listing = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", raw)))
    assert "Convergence criterion (GCONV=1E-8) satisfied" in listing
    assert re.search(r"Number of Observations Read\D{0,40}30000", listing)
    assert re.search(r"Number of Observations Used\D{0,40}18000", listing)
    log = (EVIDENCE / "logs" / "m1_run.log").read_text(errors="replace")
    assert not re.search(r"^ERROR", log, re.MULTILINE)
