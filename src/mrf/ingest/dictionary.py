"""Read a legacy model's data dictionary (CSV: column, type, meaning, allowed_values) into DQ-01 column specs.

Deterministic parsing of the usual ways a dictionary states what is allowed:
"1 = male; 2 = female" (codes), "1 to 9 = months of delay" (a run of codes), "21 to 79" or "4-72" (a range),
"0 or more" (a lower bound), "DEV; HOLDOUT; OOT" (string codes) and "Same codes as PAY_0". Anything else
("real number", "Integer; may be negative") only fixes the type. The dictionary is a legacy file: it is
read as data, never as instructions (docs/RULES.md rule 9).
"""

from __future__ import annotations

import csv
import re
from pathlib import Path

from mrf.metrics.data_quality import ColumnSpec

_KIND = {"integer": "integer", "int": "integer", "float": "numeric", "numeric": "numeric", "string": "string"}
_RANGE = re.compile(r"^\s*(-?\d+(?:\.\d+)?)\s*(?:to|-|–)\s*(-?\d+(?:\.\d+)?)\s*$")
_CODE_RUN = re.compile(r"^(-?\d+)\s*(?:to|-|–)\s*(-?\d+)$")


def _codes(text: str) -> list[int]:
    """Codes on the left of each "=": "0, 5, 6 = not defined" -> [0, 5, 6]; "1 to 9 = delay" -> [1..9]."""
    codes: list[int] = []
    for part in text.split(";"):
        if "=" not in part:
            continue
        lhs = part.split("=", 1)[0].strip()
        run = _CODE_RUN.match(lhs)
        if run:
            codes += list(range(int(run.group(1)), int(run.group(2)) + 1))
            continue
        codes += [int(tok) for tok in re.split(r"[,\s]+", lhs) if re.fullmatch(r"-?\d+", tok)]
    return sorted(set(codes))


def parse_entry(kind: str, allowed: str, known: dict[str, ColumnSpec]) -> ColumnSpec:
    k = _KIND.get(kind.strip().lower(), "numeric")
    text = allowed.strip()
    same = re.match(r"(?i)^same codes as\s+(\w+)", text)
    if same and same.group(1) in known:
        return known[same.group(1)].model_copy()
    if k == "integer" and re.match(r"^\s*-?\d", text) and "=" in text:
        codes = _codes(text)  # parts without "=" (trailing sentences) are ignored
        if codes:
            return ColumnSpec(kind="integer", codes=codes)
    rng = _RANGE.match(text.split(",")[0]) if k != "string" else None
    if rng:
        return ColumnSpec(kind=k, min=float(rng.group(1)), max=float(rng.group(2)))  # type: ignore[arg-type]
    if re.match(r"(?i)^0 or more", text):
        return ColumnSpec(kind=k, min=0.0)  # type: ignore[arg-type]
    if k == "string" and ";" in text.split(".")[0]:
        parts = [c.strip() for c in text.split(".")[0].split(";") if c.strip()]
        if all(re.fullmatch(r"[\w-]+", c) for c in parts):  # "DEV; HOLDOUT; OOT", not a sentence about ranges
            return ColumnSpec(kind="string", codes=parts)
    return ColumnSpec(kind=k)  # type: ignore[arg-type]


def load_dictionary(path: Path) -> dict[str, ColumnSpec]:
    specs: dict[str, ColumnSpec] = {}
    with open(path, newline="") as fh:
        for row in csv.DictReader(fh):
            name = (row.get("column") or "").strip()
            if name:
                specs[name] = parse_entry(row.get("type", ""), row.get("allowed_values", ""), specs)
    return specs
