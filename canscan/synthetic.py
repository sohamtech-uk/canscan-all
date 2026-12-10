"""Generate independent random textures for testing the software only."""

import argparse
import csv
import json
from pathlib import Path
import numpy as np
from PIL import Image


def generate(root):
    root.mkdir(parents=True, exist_ok=False)
    rng = np.random.default_rng(631)
    meta = dict(
        dataset="Generated random textures",
        version="1",
        purpose="synthetic",
        permission_reference="Generated locally",
        patient_mapping_source="Fictional group generator",
        outcome_source="Assigned fixture labels",
    )
    (root / "provenance.json").write_text(json.dumps(meta, indent=2))
    with (root / "manifest.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["filename", "patient_id", "cell_label", "patient_outcome"])
        for i in range(24):
            for j in range(2):
                name = f"texture-{i}-{j}.png"
                Image.fromarray(rng.integers(0, 256, (64, 64, 3), dtype=np.uint8)).save(
                    root / name
                )
                writer.writerow([name, f"fiction-{i}", i % 2, i % 2])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    generate(parser.parse_args().directory)
