"""Evaluate next-observed blood counts on a fixed public longitudinal release."""

import argparse
import hashlib
import json
import platform
from importlib.metadata import version
from pathlib import Path

import numpy as np
import pandas as pd
from catboost import CatBoostRegressor
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits

SOURCE = "https://doi.org/10.5281/zenodo.15674541"
SHA256 = "3f20282943ecaa7ce1936209ec9ad2273a0946da9b492dffc7f79b93f45ceef4"
COUNTS = ("hb", "wbc", "plt")
UNITS = {"hb": "g/L", "wbc": "×10⁹/L", "plt": "×10⁹/L"}
SEED = 2048


def read_release(path):
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != SHA256:
            raise ValueError("Input differs from the pinned Zenodo workbook")
    cols = {"PatientNum": "person", "Timestamp": "collected",
            "HB": "hb", "LEUKO": "wbc", "PLT": "plt"}
    frame = pd.read_excel(path, engine="openpyxl", usecols=list(cols)).rename(columns=cols)
    frame["hb"] = pd.to_numeric(frame["hb"], errors="raise") * 10  # g/dL to g/L
    return frame


def daily_observations(frame):
    """Keep each day's earliest draw, marking ambiguous or unusable readings missing."""
    frame = frame.copy()
    frame["collected"] = pd.to_datetime(frame["collected"], errors="raise")
    if frame[["person", "collected"]].isna().any().any():
        raise ValueError("Missing participant or collection time")
    frame["day"] = frame["collected"].dt.normalize()
    frame.sort_values(["person", "collected"], inplace=True)
    # A tie for earliest draw cannot be resolved by the sample ID or the outcome.
    first_time = frame.groupby(["person", "day"])["collected"].transform("min")
    daily = frame.loc[frame["collected"].eq(first_time)].copy()
    tied = daily.duplicated(["person", "day"], keep=False)
    daily.loc[tied, list(COUNTS)] = np.nan
    daily.drop_duplicates(["person", "day"], inplace=True)
    values = daily[list(COUNTS)].apply(pd.to_numeric, errors="raise")
    daily[list(COUNTS)] = values.where(np.isfinite(values) & (values >= 0))
    return daily


def make_examples(frame):
    """One three-date window per person for the original two-panel study."""
    daily = daily_observations(frame)
    grouped = daily.groupby("person", sort=False)
    previous = grouped[list(COUNTS)].shift(1).add_prefix("prior_")
    following = grouped[list(COUNTS)].shift(-1).add_prefix("target_")
    prior_gap = (daily["day"] - grouped["day"].shift(1)).dt.days
    next_gap = (grouped["day"].shift(-1) - daily["day"]).dt.days
    features = daily[["person", *COUNTS]].join(previous).join(following)
    features["prior_gap"] = prior_gap
    eligible = features.loc[prior_gap.between(1, 90) & next_gap.between(1, 7)].dropna()
    return eligible.drop_duplicates("person").set_index("person").sort_index()


def split_people(examples):
    if not examples.index.is_unique or len(examples) < 20:
        raise ValueError("Expected at least 20 distinct participants")
    order = np.random.default_rng(SEED).permutation(len(examples))
    train, validation, test = np.split(order, [len(order) * 6 // 10, len(order) * 8 // 10])
    return tuple(examples.iloc[indices] for indices in (train, validation, test))


def model_specs():
    return {
        "Ridge": lambda: make_pipeline(StandardScaler(), Ridge(alpha=1.0)),
        "Histogram gradient boosting": lambda: HistGradientBoostingRegressor(
            loss="absolute_error", max_iter=110, max_leaf_nodes=15, early_stopping=False,
            learning_rate=0.08, l2_regularization=1.0, random_state=SEED),
        "CatBoost": lambda: CatBoostRegressor(
            loss_function="MAE", iterations=180, depth=5, learning_rate=0.08,
            random_seed=SEED, thread_count=2, allow_writing_files=False, verbose=False),
    }


def paired_interval(baseline_errors, chosen_errors):
    differences = baseline_errors - chosen_errors
    rng = np.random.default_rng(SEED)
    means = [rng.choice(differences, len(differences), replace=True).mean() for _ in range(1000)]
    return [float(limit) for limit in np.quantile(means, [0.025, 0.975])]


def compare_target(key, train, validation, test):
    target = "target_" + key
    carry = "Previous measurement carried forward"
    scores = {carry: float((validation[key] - validation[target]).abs().mean())}
    fits = {}
    inputs = {
        "latest panel": list(COUNTS),
        "two panels": [*COUNTS, *("prior_" + field for field in COUNTS), "prior_gap"],
    }
    for family, factory in model_specs().items():
        for feature_set, columns in inputs.items():
            name = f"{family} · {feature_set}"
            model = factory()
            model.fit(train[columns], train[target])
            scores[name] = float(np.abs(validation[target] - model.predict(validation[columns])).mean())
            fits[name] = (model, columns)

    # Freeze the choice using validation only. The test set is opened after selection.
    winner = min(scores, key=scores.get)
    predictions = test[key].to_numpy()
    if winner in fits:
        model, columns = fits[winner]
        predictions = model.predict(test[columns])
    actual = test[target].to_numpy()
    baseline_errors = np.abs(test[key].to_numpy() - actual)
    errors = np.abs(predictions - actual)
    return {
        "unit": UNITS[key], "selected_on_validation": winner, "validation_mae": scores,
        "test_mae": float(errors.mean()), "carry_forward_test_mae": float(baseline_errors.mean()),
        "test_mae_reduction": float((baseline_errors - errors).mean()),
        "paired_95pct_interval": paired_interval(baseline_errors, errors),
    }


def run(workbook):
    raw = read_release(workbook)
    examples = make_examples(raw)
    train, validation, test = split_people(examples)
    with threadpool_limits(limits=2):
        results = {key: compare_target(key, train, validation, test) for key in COUNTS}
    return {
        "source": SOURCE, "source_sha256": SHA256, "seed": SEED,
        "task": "First draw on the next observed calendar date within seven days",
        "panels": len(raw), "source_people": int(raw["person"].nunique()),
        "participants": {"training": len(train), "validation": len(validation), "test": len(test)},
        "results": results, "python": platform.python_version(),
        "packages": {p: version(p) for p in ("catboost", "scikit-learn", "numpy", "pandas", "openpyxl")},
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workbook", type=Path)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    report = run(args.workbook)
    with args.report.open("x", encoding="utf-8") as output:
        json.dump(report, output, ensure_ascii=False, allow_nan=False, indent=2)
        output.write("\n")
