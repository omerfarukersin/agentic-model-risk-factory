"""One short, fixed category per model, from the free-text model type."""

from __future__ import annotations

CATEGORIES = ("Scorecard", "Regression", "Machine learning", "Survival", "Markov", "Other")

# First match wins, so the scorecard rule runs before the regression rule.
_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("Scorecard", ("scorecard", "woe", "weight of evidence")),
    ("Survival", ("survival", "cox", "hazard")),
    ("Markov", ("markov", "transition")),
    ("Machine learning", ("boost", "forest", "tree", "neural", "xgb", "lightgbm", "catboost", "classifier")),
    ("Regression", ("regression",)),
)


def category(model_type: str | None) -> str | None:
    """The category for a model type; None when the type is unknown."""
    if not model_type:
        return None
    t = model_type.lower().replace("_", " ")
    return next((name for name, words in _RULES if any(w in t for w in words)), "Other")
