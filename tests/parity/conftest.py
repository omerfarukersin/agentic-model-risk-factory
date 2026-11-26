"""Fixtures for the parity tests: a synthetic M1-shaped dataset (seed 42) and a "legacy" baseline.

The legacy baseline is built here by an implementation that shares no code with the porter or the
engine (R-twin-style WoE chains and a hand-written Fisher scoring fit). Like SAS PROC LOGISTIC with
no DESCENDING or EVENT= option, it models P(BAD_DEV = 0), the lowest ordered response.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from mrf.parity.runs import ParityInputs, inputs_from_files, run_a, run_b
from mrf.schemas import Gate, GateDecision, GateDecisionKind, Role

SAS_DIR = Path(__file__).parent / "sas"
SEED = 42
N_ROWS = 3000
FACTOR, OFFSET, CUTOFF, PMA_F = 28.8539, 487.1229, 520.0, 1.15
#: Spec 02 §2.2 bins (edges, WoE), typed independently of tests/parity/sas/m1_woe_bins.sas.
BINS: dict[str, tuple[list[float], list[float]]] = {
    "DLQ_CUR": ([1, 2, 3], [0.4855, -0.5889, -2.0936, -2.3241]),
    "DLQ_MAX5": ([1, 3], [0.4678, -0.9901, -1.7896]),
    "DLQ_CNT6": ([1, 2, 4], [0.6834, -0.4844, -1.0857, -1.9165]),
    "REV_CNT6": ([1, 4, 6], [-0.2037, -0.4021, -0.2960, 0.8384]),
    "NOUSE_CNT6": ([1, 4], [-0.0432, 0.0917, 0.1937]),
    "PIF_CNT6": ([1, 4], [-0.1271, 0.1900, 0.3164]),
    "UTIL_M1": ([0.05, 0.30, 0.60, 0.90], [0.0784, 0.4421, -0.0353, -0.2725, -0.2664]),
    "PAYR_M1": ([0, 0.04, 0.10, 0.50, 1], [-0.0949, -0.5857, 0.0441, 0.0535, 0.2702, 0.4655]),
    "LIMIT_BAL": ([50000, 100000, 200000, 360000], [-0.6945, -0.2207, 0.0985, 0.3269, 0.5370]),
    "PAYAMT_AVG3": ([1000, 3000, 10000], [-0.4702, -0.1844, 0.3657, 0.7789]),
    "AGE": ([25, 30, 35, 45, 55], [-0.1666, 0.0756, 0.1855, 0.0048, -0.1506, -0.3676]),
    "BAL_GRW3": ([-0.10, 0.10, 0.30], [-0.2343, -0.0224, 0.3404, 0.0215]),
}
MODVARS = ["DLQ_CUR", "DLQ_MAX5", "DLQ_CNT6", "REV_CNT6", "NOUSE_CNT6", "PIF_CNT6", "UTIL_M1", "PAYR_M1",
           "LIMIT_BAL", "PAYAMT_AVG3", "AGE", "BAL_GRW3"]  # fmt: skip
PAY = ["PAY_0", "PAY_2", "PAY_3", "PAY_4", "PAY_5", "PAY_6"]
SAS_LOG_NOTE = (
    "NOTE: PROC LOGISTIC is modeling the probability that BAD_DEV=0. One way to change this to model "
    "the probability that BAD_DEV=1 is to specify the response variable option EVENT='1'."
)


def make_raw(n: int = N_ROWS, seed: int = SEED) -> pd.DataFrame:
    """Synthetic rows in the column order of data/prepared/m1_taiwan_prepared.csv."""
    rng = np.random.default_rng(seed)
    risk = rng.normal(size=n)
    limits = np.array([10_000, 20_000, 30_000, 50_000, 80_000, 100_000, 150_000, 200_000, 260_000,
                       360_000, 420_000, 500_000, 600_000])  # fmt: skip
    limit = rng.choice(limits, size=n).astype(float)
    age = rng.integers(21, 70, size=n).astype(float)
    p_dlq = 1 / (1 + np.exp(-(risk - 1.2)))
    pay = np.empty((n, 6))
    for j in range(6):
        late = rng.random(n) < p_dlq
        pay[:, j] = np.where(
            late, rng.integers(1, 5, size=n), rng.choice([-2, -1, 0], size=n, p=[0.2, 0.3, 0.5])
        )
    bills = np.round(limit[:, None] * rng.uniform(-0.05, 1.15, size=(n, 6)))
    bills[rng.random((n, 6)) < 0.08] = 0.0
    pays = np.round(rng.exponential(2500.0, size=(n, 6)) * (rng.random((n, 6)) > 0.2))
    logit = -1.4 + 0.9 * risk + 0.4 * (pay[:, 0] >= 1) - 0.3 * (limit > 200_000)
    bad = (rng.random(n) < 1 / (1 + np.exp(-logit))).astype(float)
    split = rng.choice(["DEV", "HOLDOUT", "OOT"], size=n, p=[0.6, 0.2, 0.2])
    months = rng.choice(["2004-07", "2004-12", "2005-03", "2005-08"], size=n)
    frame = {"ID": np.arange(1, n + 1), "LIMIT_BAL": limit, "SEX": rng.integers(1, 3, n),
             "EDUCATION": rng.integers(1, 5, n), "MARRIAGE": rng.integers(1, 4, n), "AGE": age}  # fmt: skip
    for j, c in enumerate(PAY):
        frame[c] = pay[:, j]
    for j in range(6):
        frame[f"BILL_AMT{j + 1}"] = bills[:, j]
    for j in range(6):
        frame[f"PAY_AMT{j + 1}"] = pays[:, j]
    frame.update({"BAD_FLAG": bad, "SPLIT": split, "OBS_MONTH": months})
    return pd.DataFrame(frame)


def woe_lt(x: np.ndarray, edges: list[float], woes: list[float]) -> np.ndarray:
    """R-twin style SAS chain IF x < e1 ... ELSE (no missing values in the synthetic data)."""
    w = np.full(len(x), woes[-1], dtype=float)
    for k in reversed(range(len(edges))):
        w[x < edges[k]] = woes[k]
    return w


def fisher_scoring(X: np.ndarray, y: np.ndarray, tol: float = 1e-12, maxiter: int = 50):
    beta = np.zeros(X.shape[1])
    for _ in range(maxiter):
        p = 1 / (1 + np.exp(-(X @ beta)))
        hess = (X * (p * (1 - p))[:, None]).T @ X
        step = np.linalg.solve(hess, X.T @ (y - p))
        beta = beta + step
        if np.max(np.abs(step)) < tol:
            break
    p = 1 / (1 + np.exp(-(X @ beta)))
    hess = (X * (p * (1 - p))[:, None]).T @ X
    return beta, np.sqrt(np.diag(np.linalg.inv(hess)))


def legacy_outputs(raw: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """What the legacy SAS program would export: scored rows and ParameterEstimates."""
    P = raw[PAY].to_numpy(float)
    b = {k: raw[f"BILL_AMT{k}"].to_numpy(float) for k in range(1, 7)}
    a = {k: raw[f"PAY_AMT{k}"].to_numpy(float) for k in range(1, 7)}
    limit = raw["LIMIT_BAL"].to_numpy(float)
    char = {
        "DLQ_CUR": np.maximum(P[:, 0], 0),
        "DLQ_MAX5": np.maximum(P[:, 1:].max(axis=1), 0),
        "DLQ_CNT6": (P >= 1).sum(axis=1).astype(float),
        "REV_CNT6": (P == 0).sum(axis=1).astype(float),
        "NOUSE_CNT6": (P == -2).sum(axis=1).astype(float),
        "PIF_CNT6": (P == -1).sum(axis=1).astype(float),
        "UTIL_M1": b[1] / limit,
        "PAYR_M1": np.where(b[2] > 0, a[1] / np.where(b[2] > 0, b[2], 1.0), -1.0),
        "LIMIT_BAL": limit,
        "PAYAMT_AVG3": (a[1] + a[2] + a[3]) / 3,
        "AGE": raw["AGE"].to_numpy(float),
        "BAL_GRW3": (b[1] - b[4]) / limit,
    }
    W = {f"W_{v}": woe_lt(char[v], *BINS[v]) for v in MODVARS}
    X = np.column_stack([np.ones(len(raw))] + [W[f"W_{v}"] for v in MODVARS])
    dev = raw["SPLIT"].to_numpy() == "DEV"
    y_event = 1.0 - raw["BAD_FLAG"].to_numpy(float)  # SAS default: the lowest ordered value (0) is the event
    beta, se = fisher_scoring(X[dev], y_event[dev])
    xb = X @ beta
    phat = 1 / (1 + np.exp(-xb))
    pd_ = 1 / (1 + np.exp(xb))
    pd_adj = np.minimum(pd_ * PMA_F, 0.9999)
    u = OFFSET + FACTOR * np.log((1 - pd_adj) / pd_adj)
    score = np.sign(u) * np.floor(np.abs(u) + 0.5)
    band = np.select([score >= 560, score >= 540, score >= 520, score >= 500, score >= 480],
                     ["A", "B", "C", "D", "E"], "F")  # fmt: skip
    decision = np.where(score >= CUTOFF, "APPROVE", "DECLINE").astype(object)
    ovr = np.full(len(raw), "", dtype=object)
    p01 = (char["UTIL_M1"] >= 1) & (decision == "APPROVE")
    decision[p01], ovr[p01] = "DECLINE", "P01"
    v01 = (limit >= 500_000) & (decision == "DECLINE") & (char["DLQ_CUR"] < 2) & (score >= CUTOFF - 15)
    decision[v01], ovr[v01] = "APPROVE", "V01"
    scored = pd.DataFrame({"ID": raw["ID"], "SPLIT": raw["SPLIT"], "OBS_MONTH": raw["OBS_MONTH"],
                           "BAD_FLAG": raw["BAD_FLAG"], **W, "XB": xb, "PHAT": phat, "PD": pd_,
                           "PD_ADJ": pd_adj, "SCORE": score, "BAND": band, "DECISION": decision,
                           "OVR_CODE": ovr})  # fmt: skip
    terms = ["Intercept"] + [f"W_{v}" for v in MODVARS]
    coefs = pd.DataFrame({"Variable": terms, "DF": 1, "Estimate": beta, "StdErr": se,
                          "WaldChiSq": (beta / se) ** 2, "ProbChiSq": 0.0})  # fmt: skip
    return scored, coefs


def write_baseline(directory: Path, scored: pd.DataFrame, coefs: pd.DataFrame, *, log: str | None) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    scored.to_csv(directory / "scored.csv", index=False, float_format="%.17g")
    coefs.to_csv(directory / "coefficients.csv", index=False, float_format="%.17g")
    names = ["coefficients.csv", "scored.csv"]
    if log is not None:
        (directory / "logs").mkdir(exist_ok=True)
        (directory / "logs" / "m1_run.log").write_text(log, encoding="utf-8")
        names.append("logs/m1_run.log")
    lines = [f"{hashlib.sha256((directory / n).read_bytes()).hexdigest()}  {n}" for n in names]
    (directory / "SHA256SUMS").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return directory


@pytest.fixture(scope="session")
def m1_sources() -> tuple[Path, Path]:
    return SAS_DIR / "m1_pd_scorecard.sas", SAS_DIR / "m1_woe_bins.sas"


@pytest.fixture(scope="session")
def synthetic_raw() -> pd.DataFrame:
    return make_raw()


@pytest.fixture(scope="session")
def synthetic_case(tmp_path_factory: pytest.TempPathFactory, synthetic_raw: pd.DataFrame, m1_sources):
    """Input CSV, legacy baseline directory and ParityInputs for the synthetic M1-shaped model."""
    root = tmp_path_factory.mktemp("synthetic_m1")
    data_path = root / "m1_synthetic_prepared.csv"
    synthetic_raw.to_csv(data_path, index=False)
    scored, coefs = legacy_outputs(synthetic_raw)
    log = "\n".join(["NOTE: The data set WORK.BASE has 3000 observations.", SAS_LOG_NOTE,
                     "NOTE: Convergence criterion (GCONV=1E-8) satisfied."])  # fmt: skip
    base = write_baseline(root / "baseline", scored, coefs, log=log)
    main, bins = m1_sources
    inputs = inputs_from_files(
        sas_main=main, sas_includes=[bins], data_path=data_path, baseline_dir=base, require_checksums=True
    )
    return {"root": root, "data_path": data_path, "baseline_dir": base, "scored": scored, "coefs": coefs,
            "inputs": inputs}  # fmt: skip


@pytest.fixture(scope="session")
def synthetic_inputs(synthetic_case) -> ParityInputs:
    return synthetic_case["inputs"]


@pytest.fixture(scope="session")
def fixture_approval() -> GateDecision:
    """A replayed Gate 3 approval. Only test fixtures may replay approvals (docs/RULES.md rule 4)."""
    return GateDecision(
        gate=Gate.G3,
        role=Role.MD,
        reviewer="Fixture Reviewer (test replay)",
        decision=GateDecisionKind.APPROVE,
        comment="test fixture: approve the G1 fix",
    )


@pytest.fixture(scope="session")
def outcome_a(synthetic_inputs):
    return run_a(synthetic_inputs, run_id="T0042")


@pytest.fixture(scope="session")
def outcome_b_literal(synthetic_inputs):
    return run_b(synthetic_inputs, run_id="T0042", iteration=1)


@pytest.fixture(scope="session")
def outcome_b_corrected(synthetic_inputs, fixture_approval):
    return run_b(
        synthetic_inputs, variant="corrected", approval=fixture_approval, iteration=2, run_id="T0042"
    )
