"""Seeded synthetic data for the metric toolkit tests. No real or personal data."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
import pytest

from mrf.config import SEED

FAST_BOOT = 200  # enough resamples for unit tests; production uses the approved 1,000


@dataclass(frozen=True)
class Portfolio:
    X: pd.DataFrame
    y: np.ndarray
    pd: np.ndarray  # true (well-calibrated) PD
    group: np.ndarray


def make_portfolio(n: int = 4000, seed: int = SEED, intercept: float = -1.4) -> Portfolio:
    """A logistic data-generating process: PD is the true default probability, so it is calibrated."""
    rng = np.random.default_rng(seed)
    x1 = rng.normal(size=n)
    x2 = rng.normal(size=n)
    group = rng.choice(np.array(["A", "B"]), size=n)
    lin = intercept + 1.0 * x1 - 0.6 * x2
    p = 1.0 / (1.0 + np.exp(-lin))
    y = (rng.random(n) < p).astype(int)
    X = pd.DataFrame({"x1": x1, "x2": x2, "x3": rng.normal(size=n)})
    return Portfolio(X=X, y=y, pd=p, group=group)


@pytest.fixture(scope="session")
def portfolio() -> Portfolio:
    return make_portfolio()


@pytest.fixture(scope="session")
def fast_boot() -> int:
    return FAST_BOOT
