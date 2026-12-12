"""ML anomaly detection for vendor invoice amounts."""

import math
from dataclasses import dataclass

import numpy as np
from sklearn.ensemble import IsolationForest


@dataclass
class AnomalyResult:
    """Normalized anomaly score in [0.0, 1.0] and diagnostic metadata."""

    score: float
    method: str
    history_count: int
    mean_amount: float | None
    std_amount: float | None


def detect_amount_anomaly(amount: float, history_amounts: list[float]) -> AnomalyResult:
    """Score an invoice amount against a vendor's historical invoice amounts.

    Uses scikit-learn IsolationForest when history has >= 10 invoices,
    falling back to z-score when history has < 10 invoices.
    """
    n = len(history_amounts)
    if n == 0:
        return AnomalyResult(
            score=0.15,
            method="cold_start",
            history_count=0,
            mean_amount=None,
            std_amount=None,
        )

    arr = np.array(history_amounts, dtype=float)
    mean_val = float(np.mean(arr))
    std_val = float(np.std(arr))

    if n >= 10 and std_val > 0:
        model = IsolationForest(contamination=0.1, random_state=42)
        model.fit(arr.reshape(-1, 1))
        # decision_function > 0 is inlier, < 0 is outlier. Map smoothly to [0, 1].
        raw_decision = float(model.decision_function(np.array([[amount]], dtype=float))[0])
        # Sigmoid inversion so negative decision_function -> score near 1.0
        score = 1.0 / (1.0 + math.exp(raw_decision * 6.0))
        return AnomalyResult(
            score=round(min(max(score, 0.0), 1.0), 4),
            method="isolation_forest",
            history_count=n,
            mean_amount=round(mean_val, 2),
            std_amount=round(std_val, 2),
        )

    # Z-score fallback for < 10 historical invoices
    if n < 2:
        ratio = abs(amount - mean_val) / max(mean_val, 1.0)
        score = min(1.0, ratio * 0.5)
    elif std_val < 1e-6:
        score = 0.0 if abs(amount - mean_val) < 1e-2 else 0.9
    else:
        z_score = abs(amount - mean_val) / std_val
        score = min(1.0, z_score / 4.0)

    return AnomalyResult(
        score=round(min(max(score, 0.0), 1.0), 4),
        method="z_score",
        history_count=n,
        mean_amount=round(mean_val, 2),
        std_amount=round(std_val, 2),
    )
