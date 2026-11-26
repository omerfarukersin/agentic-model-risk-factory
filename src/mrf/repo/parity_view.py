"""The parity panel's content for one review (S2b): read from the files Redevelop wrote, nothing recomputed.

Before G3 only the first pass exists (``parity_first_pass.json`` and ``parity_state.json``); after G3, ``parity.json``
adds the approved fix, Run A, the held-out split and the edge cases. The same view serves the G3 gate and the
Model page's Tests tab, for SAS and R alike.
"""

from __future__ import annotations

import math
from typing import Any

from mrf.ui import read_json

LEVELS = ("L0", "L1", "L2", "L3", "L4")
LABEL = {"sas": "SAS → Python", "r": "R → Python"}


def _num(x: Any) -> str | None:
    if not isinstance(x, int | float) or not math.isfinite(x):
        return None
    return "0" if x == 0 else f"{x:.2e}" if abs(x) < 1e-3 else f"{x:,.4g}"


def _cells(levels: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    out = {}
    for lv in levels:
        out[lv["level"]] = {
            "passed": bool(lv.get("passed")),
            "metric": str(lv.get("metric", "")).replace("_", " "),
            "n_mismatch": lv.get("n_mismatch"),
            "n_compared": lv.get("n_compared"),
            "max_abs_diff": _num(lv.get("max_abs_diff")),
            "tolerance": _num(lv.get("tolerance_abs")),
            "evidence_id": lv.get("evidence_id"),
        }
    return out


def _case(c: dict[str, Any]) -> dict[str, Any]:
    return {
        "transformation": c["transformation"],
        "case": c["case"],
        "legacy": _num(c.get("legacy")),
        "port": _num(c.get("port")),
        "match": bool(c.get("match")),
        "verified": c.get("verified", True),
        "cause": c.get("cause"),
    }


def fix_hunks(diff: str | None) -> str | None:
    """The diff's hunks that change code: the header lines naming the variant are left out."""
    if not diff:
        return None
    hunks: list[list[str]] = []
    for line in diff.splitlines():
        if line.startswith("@@"):
            hunks.append([line])
        elif hunks and not line.startswith(("+++", "---")):
            hunks[-1].append(line)
    label = ("Variant:", "VARIANT =")
    keep = [h for h in hunks if any(x[:1] in "+-" and not x[1:].lstrip().startswith(label) for x in h[1:])]
    return "\n".join(line for h in keep for line in h) or None


def parity_view(run_id: str) -> dict[str, Any] | None:
    """Rows of L0–L4 cells (first port, approved fix, frozen coefficients, held-out), the diagnosis, the fix as a
    diff, the edge cases, the legacy rerun and the G3 sign-off; None when the review has no rebuild."""
    state = read_json(run_id, "parity_state.json") or {}
    final = read_json(run_id, "parity.json")
    source = final or read_json(run_id, "parity_first_pass.json")
    if not source or "B" not in (source.get("runs") or {}):
        return None
    its = source["runs"]["B"]["iterations"]
    rows = [{"key": "first", "label": "First port", "cells": _cells(its[0]["levels"])}]
    if final:
        if len(its) > 1:
            rows.append({"key": "fix", "label": "Approved fix", "cells": _cells(its[-1]["levels"])})
        if "A" in final["runs"]:
            rows.append(
                {
                    "key": "run_a",
                    "label": "Frozen coefficients",
                    "cells": _cells(final["runs"]["A"]["levels"]),
                }
            )
    checks = (final or {}).get("checks") or {}
    ho = checks.get("held_out") or {}
    if ho.get("levels"):
        rows.append(
            {
                "key": "held_out",
                "label": f"Held-out split (seed {ho.get('seed')})",
                "cells": _cells(ho["levels"]),
            }
        )
    match = ((its[0].get("diagnosis") or {}).get("matches") or [None])[0]
    reversed_ = its[0].get("decisions_reversed") or {}
    ec = checks.get("edge_cases") or {}
    approval = its[-1].get("approval") if final and len(its) > 1 else None
    language = (source.get("legacy_program") or {}).get("language") or state.get("language") or "sas"
    ev = {e.get("slug"): e.get("id") for e in source.get("evidence") or []}
    return {
        "run_id": run_id,
        "label": LABEL.get(language, f"{language.upper()} → Python"),
        "status": (final or {}).get("status", {}).get("overall")
        or ("FAIL" if its[0]["status"] == "FAIL" else "PASS"),
        "levels": list(LEVELS),
        "rows": rows,
        "rerun": (
            {
                **{k: source["legacy_rerun"].get(k) for k in ("status", "isolation")},
                "max_abs_p_diff": _num(source["legacy_rerun"].get("max_abs_p_diff")),
                "evidence_id": ev.get("LEGACY-RERUN"),
            }
            if source.get("legacy_rerun")
            else None
        ),  # fmt: skip
        "diagnosis": (
            {
                "gotcha": match["gotcha_id"],
                "confidence": match["confidence"],
                "explanation": match["explanation"],
                "agent": None if state.get("diagnosis_problems") else state.get("diagnosis_plain_md"),
                "reversed": reversed_.get("n_reversed"),
                "compared": reversed_.get("n_compared"),
                "evidence_id": ev.get("B-IT1-REVERSED"),
            }
            if match
            else None
        ),
        "diff": fix_hunks(state.get("port_diff")),
        "edge": (
            {k: ec.get(k) for k in ("status", "engine", "n_match", "n_cases", "n_not_verified")}
            | {"cases": [_case(c) for c in ec.get("cases") or []], "evidence_id": ev.get("EDGE-MATCH")}
            if ec.get("cases")
            else None
        ),
        "sign_off": (
            {
                "reviewer": approval.get("reviewer"),
                "comment": approval.get("comment"),
                "scripted": approval.get("scripted"),
            }
            if approval
            else None
        ),
    }
