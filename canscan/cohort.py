"""Preflight for a small, custodian-documented development cohort."""

import csv
import hashlib
import json
from collections import defaultdict
from pathlib import Path

import numpy as np
from PIL import Image
from sklearn.model_selection import StratifiedKFold, train_test_split


def validate(root: Path):
    meta = json.loads((root / "provenance.json").read_text())
    for field in (
        "dataset",
        "version",
        "permission_reference",
        "patient_mapping_source",
        "outcome_source",
    ):
        if not isinstance(meta.get(field), str) or not meta[field].strip():
            raise ValueError(f"Missing provenance field: {field}")
    if meta.get("purpose") not in {"synthetic", "authorised-development"}:
        raise ValueError(
            "Expected a synthetic or development cohort. Keep external tests sealed."
        )
    with (root / "manifest.csv").open(newline="") as file:
        records = list(csv.DictReader(file))
    files, hashes, outcomes, fingerprints = set(), set(), {}, defaultdict(list)
    digest = hashlib.sha256((root / "provenance.json").read_bytes())
    digest.update((root / "manifest.csv").read_bytes())
    if not records:
        raise ValueError("Empty manifest")
    for row in records:
        patient = row["patient_id"].strip()
        if (
            not patient
            or row["cell_label"] not in {"0", "1"}
            or row["patient_outcome"] not in {"0", "1"}
        ):
            raise ValueError("Missing group or invalid binary labels")
        row["patient_id"] = patient
        outcome = int(row["patient_outcome"])
        if outcomes.setdefault(patient, outcome) != outcome:
            raise ValueError("Conflicting reference outcomes within patient")
        path = (root / row["filename"]).resolve()
        if (
            not path.is_relative_to(root.resolve())
            or path in files
            or not path.is_file()
        ):
            raise ValueError("Invalid or repeated image path")
        with Image.open(path) as image:
            rgb = image.convert("RGB")
            signature = hashlib.sha256(str(rgb.size).encode() + rgb.tobytes()).digest()
            small = np.asarray(
                rgb.convert("L").resize((9, 8), Image.Resampling.LANCZOS)
            )
            dhash = int.from_bytes(np.packbits(small[:, 1:] > small[:, :-1]).tobytes())
        if signature in hashes:
            raise ValueError("Exact decoded-image duplicate. Review the manifest.")
        # At distance <=2, at least one of three disjoint bit bands will match.
        for band, shift, width in ((0, 0, 22), (1, 22, 21), (2, 43, 21)):
            bucket = fingerprints[(band, (dhash >> shift) & ((1 << width) - 1))]
            if any((old ^ dhash).bit_count() <= 2 for old in bucket):
                raise ValueError(
                    "Perceptual near-duplicate candidate. Human review required."
                )
            bucket.append(dhash)
        files.add(path)
        hashes.add(signature)
        digest.update(signature)
    return records, outcomes, meta, digest.hexdigest()


def patient_folds(outcomes, folds, seed):
    patients = np.array(sorted(outcomes))
    labels = np.array([outcomes[p] for p in patients])
    if folds < 2 or len(set(labels)) != 2 or np.bincount(labels).min() < folds:
        raise ValueError("Each outcome needs at least one patient per assessment fold")
    outer = StratifiedKFold(n_splits=folds, shuffle=True, random_state=seed)
    for fold, (dev, assess) in enumerate(outer.split(patients, labels)):
        n_cal = max(2, int(np.ceil(0.25 * len(dev))))
        if np.bincount(labels[dev], minlength=2).min() < 2 or len(dev) - n_cal < 2:
            raise ValueError(
                "Development fold too small for a separate calibration set"
            )
        train, cal = train_test_split(
            dev, test_size=n_cal, stratify=labels[dev], random_state=seed + fold
        )
        if any(len(set(labels[index])) != 2 for index in (train, cal, assess)):
            raise ValueError("Both outcomes required in each partition")
        yield tuple(set(patients[index]) for index in (train, cal, assess))
