"""Internal cross-validation of the historical CNN on verified development data."""

import argparse
import hashlib
import json
import math
import platform
from importlib.metadata import version
from pathlib import Path
import random
from collections import defaultdict

import numpy as np
from PIL import Image
from scipy.optimize import minimize_scalar
from scipy.special import expit
import torch
from torch.utils.data import DataLoader, Dataset

from .cohort import patient_folds, validate
from .metrics import metrics, patient_intervals
from .model import SimpleCNN, pil_to_tensor


class Cells(Dataset):
    def __init__(self, root, rows, members):
        self.root = root
        self.rows = [r for r in rows if r["patient_id"] in members]

    def __len__(self):
        return len(self.rows)

    def __getitem__(self, i):
        row = self.rows[i]
        with Image.open(self.root / row["filename"]) as image:
            return (
                pil_to_tensor(image.convert("RGB")),
                int(row["cell_label"]),
                row["patient_id"],
            )


@torch.no_grad()
def predict(model, loader):
    model.eval()
    groups, labels, logits = [], [], []
    for image, label, ids in loader:
        logits.extend(model(image).tolist())
        labels.extend(label.tolist())
        groups.extend(ids)
    return groups, np.asarray(labels), np.asarray(logits)


def run(root, config, output):
    rows, outcomes, provenance, fingerprint = validate(root)
    settings = json.loads(config.read_text())
    seed = settings["seed"]
    folds = list(patient_folds(outcomes, settings["folds"], seed))
    if (
        min(settings["epochs"], settings["batch_size"], settings["bootstrap_draws"]) < 1
        or not 0 < settings["learning_rate"] < 1
    ):
        raise ValueError("Invalid experiment configuration")
    output.mkdir(parents=True, exist_ok=False)
    torch.use_deterministic_algorithms(True)
    torch.set_num_threads(1)
    cell_labels, cell_scores, patient_labels, patient_scores, audit = [], [], [], [], []
    for fold, (train, cal, assess) in enumerate(folds):
        random.seed(seed + fold)
        np.random.seed(seed + fold)
        torch.manual_seed(seed + fold)

        def loader(members, shuffle=False):
            return DataLoader(
                Cells(root, rows, members),
                batch_size=settings["batch_size"],
                shuffle=shuffle,
            )

        model = SimpleCNN()
        opt = torch.optim.Adam(model.parameters(), lr=settings["learning_rate"])
        loss = torch.nn.BCEWithLogitsLoss()
        model.train()
        for _ in range(settings["epochs"]):
            for images, labels, _ in loader(train, True):
                opt.zero_grad()
                loss(model(images), labels.float()).backward()
                opt.step()
        _, y, z = predict(model, loader(cal))
        if len(np.unique(y)) != 2:
            raise ValueError("Calibration cells require both classes")

        def nll(log_temp):
            scaled = z / math.exp(log_temp)
            return float(np.mean(np.logaddexp(0, scaled) - y * scaled))

        fit = minimize_scalar(nll, bounds=(-3, 3), method="bounded")
        if not fit.success:
            raise ValueError("Temperature fit failed")
        temperature = math.exp(fit.x)
        ids, truth, raw = predict(model, loader(assess))
        p = expit(raw / temperature)
        grouped = defaultdict(list)
        for group, score in zip(ids, p):
            grouped[group].append(score)
        cell_labels.extend(truth.tolist())
        cell_scores.extend(p.tolist())
        patient_labels.extend(outcomes[g] for g in grouped)
        patient_scores.extend(float(np.mean(vals)) for vals in grouped.values())
        checkpoint = output / f"fold-{fold + 1}.pt"
        torch.save(model.state_dict(), checkpoint)
        partitions = {
            name: sorted(ids_)
            for name, ids_ in zip(
                ("train", "calibration", "assessment"), (train, cal, assess)
            )
        }
        audit.append(
            dict(
                fold=fold + 1,
                temperature=temperature,
                partitions=partitions,
                weights_sha256=hashlib.sha256(checkpoint.read_bytes()).hexdigest(),
                before_calibration=metrics(truth, expit(raw)),
                after_calibration=metrics(truth, p),
            )
        )
    versions = {
        p: version(p) for p in ("torch", "scikit-learn", "scipy", "numpy", "Pillow")
    }
    report = dict(
        purpose=provenance["purpose"],
        dataset=provenance,
        input_sha256=fingerprint,
        assessment="Internal out-of-fold development evaluation",
        environment=versions,
        python=platform.python_version(),
        config=settings,
        folds=audit,
        cells=metrics(cell_labels, cell_scores),
        patients=metrics(patient_labels, patient_scores),
        patient_ci95=patient_intervals(
            patient_labels, patient_scores, seed, settings["bootstrap_draws"]
        ),
    )
    (output / "report.json").write_text(json.dumps(report, allow_nan=False, indent=2))
    (output / "MODEL_CARD.md").write_text(
        f"# Research run\n\n{provenance['dataset']} ({provenance['version']}). Purpose: {provenance['purpose']}. "
        f"{len(outcomes)} groups. Three-layer CNN on 64×64 RGB images. "
        "Threshold 0.5. Temperature fitted to calibration cells. Patient score is the mean of calibrated "
        "cell scores and has no demonstrated clinical interpretation. No external or clinical validation. "
        "See report.json for provenance, metrics, uncertainty and partitions. Keep outputs in the approved environment.\n"
    )
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cohort", type=Path)
    parser.add_argument("config", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    run(args.cohort, args.config, args.output)
