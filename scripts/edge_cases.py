"""S2 edge cases on real SAS: write the input file, then freeze SAS's output as evidence.

    uv run python scripts/edge_cases.py write m1 ~/Desktop/m1_edge_input.csv
    uv run --no-project --with saspy python scripts/sas_oda_run.py --data ~/Desktop/m1_edge_input.csv --out ~/Desktop/sas_m1_edge_out
    uv run python scripts/edge_cases.py freeze m1 ~/Desktop/sas_m1_edge_out --run-by "<name>"

The input is the model data plus the EDGE rows that `mrf.parity.robustness` builds (they never enter the fit). The
freeze keeps SAS's scored rows for the EDGE IDs only, with the run log, the SHA-256 of the exact input file and
SHA256SUMS, in docs/evidence/sas_oda_<model>_edge/. The edge-case check then compares against SAS instead of the R
emulation, as long as the input it builds still has that SHA-256.
"""

from __future__ import annotations

import hashlib
import shutil
import sys
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd
import yaml

from mrf import config
from mrf.parity import robustness, runs
from mrf.schemas import LegacyModelManifest


def _inputs(model_key: str) -> runs.ParityInputs:
    for d in config.LEGACY_DIR.iterdir():
        mf = d / "model.yaml"
        if mf.exists() and LegacyModelManifest.model_validate(yaml.safe_load(mf.read_text())).id == model_key:
            return runs.load_inputs(d)
    raise SystemExit(f"no model {model_key} in {config.LEGACY_DIR}")


def write(model_key: str, out: Path) -> None:
    full, cases, skipped = robustness.edge_input(_inputs(model_key))
    data = robustness.edge_input_bytes(full)
    out.write_bytes(data)
    print(f"{out}: {len(full)} rows ({len(cases)} edge cases, {len(skipped)} skipped)")
    print("sha256", hashlib.sha256(data).hexdigest())


def freeze(model_key: str, sas_out: Path, run_by: str) -> None:
    inputs = _inputs(model_key)
    full, cases, _ = robustness.edge_input(inputs)
    sha = hashlib.sha256(robustness.edge_input_bytes(full)).hexdigest()
    scored = pd.read_csv(sas_out / "scored.csv", dtype=str, keep_default_na=False)
    id_col = next(c for c in scored.columns if c.upper() == inputs.baseline.columns.id.upper())
    ids = {str(c["id"]) for c in cases}
    edge = scored[scored[id_col].str.strip().isin(ids)]
    if len(edge) != len(ids):
        raise SystemExit(
            f"SAS scored {len(edge)} of the {len(ids)} edge rows: was it run on this input file?"
        )
    folder = robustness.sas_edge_evidence(model_key)
    (folder / "logs").mkdir(parents=True, exist_ok=True)
    edge.to_csv(folder / "scored_edge.csv", index=False)
    full[full.iloc[:, 0].astype(str).isin(ids)].to_csv(folder / "edge_rows.csv", index=False)
    for log in ("m1_run.log", "m1_results.html"):
        if (sas_out / log).exists():
            shutil.copyfile(sas_out / log, folder / "logs" / log)
    info = {
        "model_id": model_key,
        "purpose": "S2 edge cases: real SAS output for the EDGE rows, so the check does not rest on the R emulation",
        "engine": "SAS 9.4 on SAS OnDemand for Academics (Europe 1)",
        "how": "scripts/sas_oda_run.py --data <edge input>; program uploaded unchanged; EDGE rows kept by scripts/edge_cases.py",
        "run_by": run_by,
        "frozen_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "input": {"rows": len(full), "edge_rows": len(ids), "sha256": sha},
    }
    (folder / "RUNINFO.yaml").write_text(yaml.safe_dump(info, sort_keys=False, allow_unicode=True))
    files = sorted(p for p in folder.rglob("*") if p.is_file() and p.name != "SHA256SUMS")
    (folder / "SHA256SUMS").write_text(
        "".join(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(folder)}\n" for p in files)
    )
    print(f"frozen {len(edge)} SAS edge rows in {folder}")


if __name__ == "__main__":
    cmd, key, *rest = sys.argv[1:]
    if cmd == "write":
        write(key, Path(rest[0]).expanduser())
    elif cmd == "freeze":
        run_by = rest[rest.index("--run-by") + 1] if "--run-by" in rest else "unknown"
        freeze(key, Path(rest[0]).expanduser(), run_by)
    else:
        raise SystemExit(__doc__)
