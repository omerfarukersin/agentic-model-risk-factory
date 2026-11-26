"""data/prepare_m1.py - UCI 350 (Taiwan) -> data/prepared/m1_taiwan_prepared.csv. Seed 42. Row-level split frozen here."""

import sys

import numpy as np
import pandas as pd

SEED, N_OOT, HOLDOUT_SHARE = 42, 6000, 0.25
W_UTIL, W_AGE, W_DLQ, GAMMA = 0.5, 0.5, 0.5, 0.6  # SYNTHETIC covariate shift for the OOT sample
src, out = sys.argv[1], sys.argv[2]
names = {
    "X1": "LIMIT_BAL",
    "X2": "SEX",
    "X3": "EDUCATION",
    "X4": "MARRIAGE",
    "X5": "AGE",
    "X6": "PAY_0",
    "X7": "PAY_2",
    "X8": "PAY_3",
    "X9": "PAY_4",
    "X10": "PAY_5",
    "X11": "PAY_6",
    **{f"X{12 + i}": f"BILL_AMT{i + 1}" for i in range(6)},
    **{f"X{18 + i}": f"PAY_AMT{i + 1}" for i in range(6)},
    "Y": "BAD_FLAG",
}
df = pd.read_csv(src).rename(columns=names)
assert df.shape == (30000, 25) and df.ID.is_unique
pay = ["PAY_0", "PAY_2", "PAY_3", "PAY_4", "PAY_5", "PAY_6"]
z = lambda v: (v - v.mean()) / v.std()  # noqa: E731
util = (df.BILL_AMT1 / df.LIMIT_BAL).clip(-0.2, 1.5)
n_dlq = (df[pay] >= 1).sum(axis=1).astype(float)
s = W_UTIL * z(util) - W_AGE * z(df.AGE.astype(float)) + W_DLQ * z(n_dlq)
w = np.exp(GAMMA * s.values)
w /= w.sum()
rng = np.random.default_rng(SEED)
split = np.full(len(df), "DEV", dtype=object)
split[rng.choice(len(df), size=N_OOT, replace=False, p=w)] = "OOT"
rest, y = np.where(split != "OOT")[0], df.BAD_FLAG.values
for cls in (0, 1):  # stratified in-time holdout
    r = rng.permutation(rest[y[rest] == cls])
    split[r[: int(round(len(r) * HOLDOUT_SHARE))]] = "HOLDOUT"
df["SPLIT"] = split
rng2 = np.random.default_rng(SEED + 1)
dev_m = pd.period_range("2004-07", "2005-06", freq="M").astype(str)
oot_m = pd.period_range("2005-07", "2005-09", freq="M").astype(str)
df["OBS_MONTH"] = np.where(
    df.SPLIT == "OOT", rng2.choice(oot_m, len(df)), rng2.choice(dev_m, len(df))
)  # SYNTHETIC
df.to_csv(out, index=False)
