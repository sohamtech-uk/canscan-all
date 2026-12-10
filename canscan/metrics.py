import numpy as np
from sklearn.metrics import average_precision_score, roc_auc_score


def metrics(labels, scores):
    y, p = np.array(labels), np.asarray(scores, dtype=float)
    if y.ndim != 1 or y.shape != p.shape or not np.isin(y, [0, 1]).all():
        raise ValueError("Expected matched binary outcomes and probabilities")
    if not np.isfinite(p).all() or np.any((p < 0) | (p > 1)):
        raise ValueError("Invalid probabilities")
    positive = p >= 0.5
    tn, fp, fn, tp = [
        int(mask.sum())
        for mask in (
            (y == 0) & ~positive,
            (y == 0) & positive,
            (y == 1) & ~positive,
            (y == 1) & positive,
        )
    ]

    def ratio(a, b):
        return a / b if b else None

    both = len(np.unique(y)) == 2
    return dict(
        n=len(y),
        tn=tn,
        fp=fp,
        fn=fn,
        tp=tp,
        sensitivity=ratio(tp, tp + fn),
        recall=ratio(tp, tp + fn),
        specificity=ratio(tn, tn + fp),
        precision=ratio(tp, tp + fp),
        npv=ratio(tn, tn + fn),
        roc_auc=float(roc_auc_score(y, p)) if both else None,
        pr_auc_average_precision=float(average_precision_score(y, p)) if both else None,
        brier=float(np.mean((p - y) ** 2)) if len(y) else None,
    )


def patient_intervals(labels, scores, seed, draws=500):
    """Percentile intervals over independently grouped, out-of-fold patient scores."""
    rng = np.random.default_rng(seed)
    groups = [np.flatnonzero(np.asarray(labels) == cls) for cls in (0, 1)]
    values = {
        key: []
        for key in (
            "sensitivity",
            "specificity",
            "precision",
            "roc_auc",
            "pr_auc_average_precision",
            "brier",
        )
    }
    for _ in range(draws):
        idx = np.concatenate(
            [rng.choice(g, len(g), replace=True) for g in groups if len(g)]
        )
        result = metrics(np.asarray(labels)[idx], np.asarray(scores)[idx])
        for key, items in values.items():
            if result[key] is not None:
                items.append(result[key])
    return {
        k: {
            "interval": np.quantile(v, [0.025, 0.975]).tolist() if v else None,
            "defined_draws": len(v),
        }
        for k, v in values.items()
    }
