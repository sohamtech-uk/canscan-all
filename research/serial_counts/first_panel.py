"""Compare forecasts from one observed blood panel on a separate group of people."""

import argparse
import hashlib
import json
import math
import platform
from importlib.metadata import version
from pathlib import Path

import numpy as np
from threadpoolctl import threadpool_limits

from benchmark import (COUNTS, SHA256, SOURCE, UNITS, daily_observations, make_examples,
                       model_specs, paired_interval, read_release)

SEED = 20261210
CHECKPOINT_REVISION = "4dcd344ece2c00be9e831fdd35bed57b5ad83e19"
CHECKPOINT_SHA256 = "0db9cb538f114e79026bf08f45f41ad8dd7ad2de2aaca9a5ca8cd3bd9748ae7a"
CARRY = "Carry forward"
CAT_CHANGE = "CatBoost on change"
FOUNDATION = "TabICLv2 on change"
BLEND = "CatBoost and TabICLv2 average"
ESTABLISHED = (CARRY, "Ridge", "Histogram gradient boosting", "CatBoost")
ALL_MODELS = (*ESTABLISHED, CAT_CHANGE, FOUNDATION, BLEND)
BANDS = ("Lower third", "Middle third", "Upper third")
COVERAGE = 0.90


def first_panels(raw):
    old_people = make_examples(raw).index
    daily = daily_observations(raw.loc[~raw["person"].isin(old_people)])
    groups = daily.groupby("person", sort=False)
    next_day = groups["day"].shift(-1)
    targets = groups[list(COUNTS)].shift(-1).add_prefix("target_")
    eligible = groups.cumcount().eq(0) & (next_day - daily["day"]).dt.days.between(1, 7)
    pairs = daily[["person", *COUNTS]].join(targets).loc[eligible].dropna()
    return pairs.set_index("person").sort_index(), len(old_people)


def partition(examples):
    if not examples.index.is_unique or len(examples) < 100:
        raise ValueError("A four-way split needs at least 100 distinct people")
    examples = examples.sort_index()
    positions = np.random.default_rng(SEED).permutation(len(examples))
    boundaries = len(positions) * np.array([50, 65, 80]) // 100
    return tuple(examples.iloc[pos] for pos in np.split(positions, boundaries))


def fit_candidates(x, y, column, checkpoint):
    from tabicl import TabICLRegressor

    factories = model_specs()
    models = {name: factory().fit(x, y) for name, factory in factories.items()}
    change = y - x[:, column]
    models[CAT_CHANGE] = factories["CatBoost"]().fit(x, change)
    foundation = TabICLRegressor(
        model_path=checkpoint, allow_auto_download=False, device="cpu",
        n_estimators=4, batch_size=1, kv_cache=True, n_jobs=4, random_state=SEED,
        use_amp=False, use_fa3=False,
    )
    models[FOUNDATION] = foundation.fit(x, change)
    return models


def predict_candidates(x, column, models, names):
    needed = set(names)
    if BLEND in needed:
        needed.update((CAT_CHANGE, FOUNDATION))
    current = x[:, column]
    predicted = {CARRY: current}
    for name in ESTABLISHED[1:]:
        if name in needed:
            predicted[name] = models[name].predict(x)
    if CAT_CHANGE in needed:
        predicted[CAT_CHANGE] = current + models[CAT_CHANGE].predict(x)
    if FOUNDATION in needed:
        # Bounded inference batches use only each person's panel and the fixed training context.
        medians = [models[FOUNDATION].predict(x[start:start + 256], output_type="median")
                   for start in range(0, len(x), 256)]
        predicted[FOUNDATION] = current + np.concatenate(medians)
    if BLEND in needed:
        predicted[BLEND] = (predicted[CAT_CHANGE] + predicted[FOUNDATION]) / 2
    for name in names:
        if not np.isfinite(predicted[name]).all():
            raise ValueError(f"Non-finite prediction from {name}")
    return {name: np.maximum(0, predicted[name]) for name in names}


def select_models(validation_mae):
    # Declaration order breaks exact ties in favour of the simpler earlier method.
    return (min(ALL_MODELS, key=validation_mae.__getitem__),
            min(ESTABLISHED, key=validation_mae.__getitem__))


def conformal_radius(errors):
    errors = np.asarray(errors, dtype=float)
    rank = math.ceil((len(errors) + 1) * COVERAGE)
    if rank > len(errors) or not np.isfinite(errors).all() or (errors < 0).any():
        raise ValueError("Insufficient or invalid calibration errors for a finite 90% interval")
    return float(np.partition(errors, rank - 1)[rank - 1])


def calibrate_intervals(train_values, cal_values, cal_errors):
    # Band boundaries depend only on the first panel of people assigned to training.
    limits = np.quantile(train_values, [1/3, 2/3])
    cal_band = np.searchsorted(limits, cal_values, side="right")
    radii = [conformal_radius(cal_errors[cal_band == i]) for i in range(len(BANDS))]
    return limits, radii


def interval_assessment(calibration, test_values, test_pred, test_y):
    limits, radii = calibration
    test_band = np.searchsorted(limits, test_values, side="right")
    widths = np.empty(len(test_y))
    covered = np.empty(len(test_y), dtype=bool)
    bands = []
    for i, label in enumerate(BANDS):
        selected = test_band == i
        if not selected.any():
            bands.append({"band": label, "people": 0, "coverage": None, "mean_width": None})
            continue
        radius = radii[i]
        center = test_pred[selected]
        widths[selected] = center + radius - np.maximum(0, center - radius)
        covered[selected] = np.abs(test_y[selected] - center) <= radius
        bands.append({"band": label, "people": int(selected.sum()),
                      "coverage": float(covered[selected].mean()),
                      "mean_width": float(widths[selected].mean())})
    return {"target_coverage": COVERAGE, "coverage": float(covered.mean()),
            "mean_width": float(widths.mean()), "bands": bands}


def assess_target(key, splits, checkpoint):
    column = COUNTS.index(key)
    x_train, x_val, x_cal, x_test = (part[list(COUNTS)].to_numpy(dtype=float) for part in splits)
    target = "target_" + key
    y_train = splits[0][target].to_numpy()
    models = fit_candidates(x_train, y_train, column, checkpoint)
    val_pred = predict_candidates(x_val, column, models, ALL_MODELS)
    y_val = splits[1][target].to_numpy()
    val_mae = {name: float(np.abs(values - y_val).mean()) for name, values in val_pred.items()}
    winner, reference = select_models(val_mae)
    cal_pred = predict_candidates(x_cal, column, models, (winner,))[winner]
    cal_errors = np.abs(splits[2][target].to_numpy() - cal_pred)
    calibration = calibrate_intervals(x_train[:, column], x_cal[:, column], cal_errors)
    predictions = predict_candidates(x_test, column, models, dict.fromkeys((CARRY, reference, winner)))
    y_test = splits[3][target].to_numpy()
    errors = {name: np.abs(values - y_test) for name, values in predictions.items()}
    intervals = interval_assessment(calibration, x_test[:, column], predictions[winner], y_test)
    comparisons = {}
    for name in dict.fromkeys((CARRY, reference)):
        comparisons[name] = {"mae": float(errors[name].mean()),
                             "mae_reduction": float((errors[name] - errors[winner]).mean()),
                             "paired_95pct_interval": paired_interval(errors[name], errors[winner])}
    return {"selected": winner, "established_reference": reference, "unit": UNITS[key],
            "validation_mae": val_mae, "test_mae": float(errors[winner].mean()),
            "comparisons": comparisons, "intervals": intervals}


def run(workbook, checkpoint):
    with checkpoint.open("rb") as model_file:
        if hashlib.file_digest(model_file, "sha256").hexdigest() != CHECKPOINT_SHA256:
            raise ValueError("Checkpoint differs from the published TabICLv2 regression release")
    examples, excluded = first_panels(read_release(workbook))
    splits = partition(examples)
    with threadpool_limits(limits=4):
        results = {}
        for key in COUNTS:
            results[key] = assess_target(key, splits, checkpoint)
    return {
        "source": SOURCE, "source_sha256": SHA256, "checkpoint_revision": CHECKPOINT_REVISION,
        "checkpoint_sha256": CHECKPOINT_SHA256, "seed": SEED, "previous_study_people_excluded": excluded,
        "participants": dict(zip(("training", "validation", "calibration", "test"), map(len, splits))),
        "results": results, "python": platform.python_version(),
        "packages": {p: version(p) for p in ("tabicl", "torch", "catboost", "scikit-learn", "numpy",
                                               "pandas", "openpyxl", "threadpoolctl")},
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workbook", type=Path)
    parser.add_argument("checkpoint", type=Path)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    if args.report.exists():
        parser.error("Choose a new filename for the aggregate report")
    report = run(args.workbook, args.checkpoint)
    with args.report.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, ensure_ascii=False, allow_nan=False, indent=2)
        stream.write("\n")
