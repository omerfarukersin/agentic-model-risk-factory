"""Run M1's legacy SAS program on SAS OnDemand for Academics (ODA) with saspy, and download its six outputs.

Run it in your own Terminal, from the project folder:

    uv run --no-project --with saspy python scripts/sas_oda_run.py

To run the same program on another input file (S2's edge cases: `scripts/edge_cases.py write m1 <file>`), add
`--data <file> --out <folder>`; the program is uploaded unchanged and reads the file under its usual name.

What it needs first:
- Java (installed on the lead's Mac) and outbound access to port 8591 (test: nc -z -G 6 odaws01-euw1.oda.sas.com 8591);
- either nothing (saspy then asks for your ODA login and password, the password hidden), or ~/.authinfo with one line:
  oda user <your ODA login> password <your password>   (then: chmod 600 ~/.authinfo).

What it does (the same as the manual steps in legacy_models/m1_cc_pd_sas/README.md):
1. connects to the Europe 1 servers; 2. creates ~/m1/{code,data,out} in your ODA home; 3. uploads the prepared data
and the two SAS programs unchanged; 4. runs m1_pd_scorecard.sas; 5. downloads the six outputs to ~/Desktop/sas_m1_out;
6. prints the four log checks and the observation counts. It prints no data rows. The freeze is a separate step.
"""

from __future__ import annotations

import argparse
import re
import sys
import tempfile
from pathlib import Path

import saspy

ROOT = Path(__file__).resolve().parents[1]
LOCAL_OUT = Path.home() / "Desktop" / "sas_m1_out"
UPLOADS = {
    "data/m1_taiwan_prepared.csv": ROOT / "data/prepared/m1_taiwan_prepared.csv",
    "code/m1_pd_scorecard.sas": ROOT / "legacy_models/m1_cc_pd_sas/code/m1_pd_scorecard.sas",
    "code/m1_woe_bins.sas": ROOT / "legacy_models/m1_cc_pd_sas/code/m1_woe_bins.sas",
}
OUTPUTS = [
    "coefficients.csv",
    "scored.csv",
    "score_bands.csv",
    "ifrs9_pd_feed.csv",
    "m1_run.log",
    "m1_results.html",
]
CONFIG = """SAS_config_names = ["oda"]
oda = {{
    "java": "/usr/bin/java",
    "iomhost": ["odaws01-euw1.oda.sas.com", "odaws02-euw1.oda.sas.com"],
    "iomport": 8591,{authkey}
    "encoding": "utf-8",
}}
"""


def authinfo_has_oda() -> bool:
    """True when ~/.authinfo has a line starting with the key "oda" (a byte-order mark at the start is tolerated)."""
    path = Path.home() / ".authinfo"
    if not path.exists():
        return False
    lines = path.read_text(encoding="utf-8-sig", errors="replace").splitlines()
    return any(line.strip().split(" ", 1)[0] == "oda" for line in lines)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, default=UPLOADS["data/m1_taiwan_prepared.csv"])
    ap.add_argument("--out", type=Path, default=LOCAL_OUT)
    args = ap.parse_args()
    uploads = {**UPLOADS, "data/m1_taiwan_prepared.csv": args.data.resolve()}
    local_out = args.out.expanduser()
    n_rows = sum(1 for _ in args.data.open()) - 1
    use_file = authinfo_has_oda()
    if not use_file:
        print(
            "No usable 'oda' line in ~/.authinfo, so saspy will ask for your SAS login and then your password"
        )
        print("(the password stays hidden while you type it).")
    with tempfile.TemporaryDirectory() as tmp:
        cfg = Path(tmp) / "sascfg_personal.py"
        cfg.write_text(CONFIG.format(authkey='\n    "authkey": "oda",' if use_file else ""))
        sas = saspy.SASsession(cfgfile=str(cfg), cfgname="oda")
    try:
        sas.submit("data _null_; call symputx('home', sysget('HOME')); run;")
        home = sas.symget("home")
        print("Connected. ODA home:", home)
        sas.submit(
            "data _null_;"
            f" rc = dcreate('m1', '{home}');"
            f" rc = dcreate('code', '{home}/m1'); rc = dcreate('data', '{home}/m1'); rc = dcreate('out', '{home}/m1');"
            " run;"
        )
        for remote, local in uploads.items():
            result = sas.upload(str(local), f"{home}/m1/{remote}", overwrite=True)
            print(f"uploaded {local.name}: {'ok' if result.get('Success') else 'FAILED'}")
            if not result.get("Success"):
                print(result.get("LOG", "")[-1500:])
                return 1
        print("Running m1_pd_scorecard.sas (under a minute) ...")
        run = sas.submit(f'%include "{home}/m1/code/m1_pd_scorecard.sas";')
        local_out.mkdir(parents=True, exist_ok=True)
        # saspy keeps most of the log for itself (PROC PRINTTO catches only part of it), so save the session log too
        (local_out / "m1_session.log").write_text(run.get("LOG", ""))
        for name in OUTPUTS:
            result = sas.download(str(local_out / name), f"{home}/m1/out/{name}", overwrite=True)
            print(f"downloaded {name}: {'ok' if result.get('Success') else 'MISSING'}")
        if not (local_out / "m1_run.log").exists():
            print("No m1_run.log came back. The session log ends with:")
            print(run.get("LOG", "")[-2500:])
            return 1
    finally:
        sas.endsas()

    log = (local_out / "m1_run.log").read_text(errors="replace")
    html = (
        (local_out / "m1_results.html").read_text(errors="replace")
        if (local_out / "m1_results.html").exists()
        else ""
    )
    checks = {
        "no ERROR lines": not re.search(r"^ERROR", log, re.MULTILINE),
        "SYSVLONG recorded": "SYSVLONG=" in log,
        "convergence (GCONV=1E-8) satisfied": "GCONV=1E-8) satisfied" in log,
        "no %SYSGET warning": not re.search(r"WARNING.*SYSGET", log),
        f"{n_rows} observations read": bool(re.search(rf"Number of Observations Read\D{{0,200}}{n_rows}", html)),
        "18000 observations used": bool(re.search(r"Number of Observations Used\D{0,200}18000", html)),
    }
    for name, ok in checks.items():
        print(f"{'PASS' if ok else 'CHECK'}  {name}")
    print(
        f"\nThe six files are in {local_out}. Record who ran it in the run's RUNINFO.yaml."
    )
    return 0 if all(checks.values()) else 2


if __name__ == "__main__":
    sys.exit(main())
