import csv
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest
from PIL import Image

from canscan.cohort import patient_folds, validate
from canscan.metrics import metrics
from canscan.synthetic import generate


class ResearchTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "data"
        generate(self.root)

    def test_partition_all_groups_and_determinism(self):
        _, labels, _, _ = validate(self.root)
        folds = list(patient_folds(labels, 3, 42))
        self.assertEqual(folds, list(patient_folds(labels, 3, 42)))
        visited = set()
        for train, cal, assess in folds:
            self.assertFalse(
                train & cal or train & assess or cal & assess or assess & visited
            )
            self.assertEqual(train | cal | assess, set(labels))
            visited.update(assess)
        self.assertEqual(visited, set(labels))

    def test_too_few_groups(self):
        with self.assertRaises(ValueError):
            list(patient_folds({"a": 0, "b": 1}, 3, 42))

    def test_exact_duplicate(self):
        shutil.copy(self.root / "texture-1-0.png", self.root / "texture-2-0.png")
        with self.assertRaisesRegex(ValueError, "Exact"):
            validate(self.root)

    def test_near_duplicate(self):
        with Image.open(self.root / "texture-1-0.png") as im:
            im.putpixel((0, 0), (10, 20, 30))
            im.save(self.root / "texture-2-0.png")
        with self.assertRaisesRegex(ValueError, "near-duplicate"):
            validate(self.root)

    def test_external_data_blocked(self):
        path = self.root / "provenance.json"
        doc = json.loads(path.read_text())
        doc["purpose"] = "held-out-test"
        path.write_text(json.dumps(doc))
        with self.assertRaisesRegex(ValueError, "sealed"):
            validate(self.root)

    def test_conflicting_group_outcome(self):
        path = self.root / "manifest.csv"
        with path.open() as f:
            rows = list(csv.DictReader(f))
        rows[1]["patient_outcome"] = "1"
        with path.open("w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=rows[0])
            writer.writeheader()
            writer.writerows(rows)
        with self.assertRaisesRegex(ValueError, "Conflicting"):
            validate(self.root)

    def test_absent_classes_and_misclassified_singleton(self):
        self.assertIsNone(metrics([], [])["brier"])
        r = metrics([1], [0.1])
        self.assertEqual(r["fn"], 1)
        self.assertIsNone(r["specificity"])
        self.assertEqual(metrics([0], [0.9])["fp"], 1)
        self.assertIsNone(r["roc_auc"])
        self.assertIsNone(metrics([0], [0.1])["precision"])

    def test_invalid_scores(self):
        with self.assertRaises(ValueError):
            metrics([0], [float("nan")])
