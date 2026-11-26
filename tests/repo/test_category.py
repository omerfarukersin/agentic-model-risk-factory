"""Model types map to a short, fixed category."""

import pytest

from mrf.repo.category import CATEGORIES, category


@pytest.mark.parametrize(
    ("model_type", "expected"),
    [
        ("Logistic regression scorecard (WoE)", "Scorecard"),
        ("Logistic regression", "Regression"),
        ("Two-stage regression (cure and severity)", "Regression"),
        ("Gradient boosting classifier", "Machine learning"),
        ("HistGradientBoostingClassifier", "Machine learning"),
        ("Survival model (Cox)", "Survival"),
        ("Markov transition matrix", "Markov"),
        ("logistic_regression", "Regression"),
        ("Expert judgement rules", "Other"),
        (None, None),
        ("", None),
    ],
)
def test_category(model_type: str | None, expected: str | None) -> None:
    assert category(model_type) == expected
    assert expected is None or expected in CATEGORIES
