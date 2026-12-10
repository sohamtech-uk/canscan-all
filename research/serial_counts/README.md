# Repeat blood counts from one hospital

Two studies estimate the next recorded haemoglobin, white blood cell and platelet counts. One starts at the first observed panel. The other uses two earlier panels. They use mutually exclusive groups of people from the same hospital. [One-panel results](../../personal-journal/dist/first-panel.html) · [Two-panel results](../../personal-journal/dist/research.html).

## Data and eligibility

The source is the public, pseudonymised Klinikum Lippe Detmold release by Barış Gün Sürmeli, René Staritzbichler, Clemens Friedrich Ringel, Saleem Al-Dakkak, Helene Dörksen and Thorsten Kaiser. [Version 1, 7 July 2025, DOI and CC BY 4.0 licence](https://doi.org/10.5281/zenodo.15674541). The authors excluded certain samples, including single-sample participants and recent documented transfusions. The workbook reports shifted specimen collection times. Age, neutrophils, leukaemia outcomes and clinician review or referral times are unavailable.

We verified the publisher's MD5 and pinned SHA-256 for the 45,864,858-byte workbook. The program reads only the participant key, collection time and the three analytes. Source Hb is converted from g/dL to g/L. The other two numeric values are expressed in ×10⁹/L, equivalent to the supplied ×10³/µL.

Both studies use the first collected specimen on each observed calendar date. A tie for the earliest timestamp, a missing count, a negative count or a non-finite count disqualifies windows containing that day. Only the measurements available at the index panel enter the predictors. The next date, actual gap, participant key and ward are withheld. Repeat testing is selected by care processes. The experiment cannot determine who should have another test.

## Two-panel study

Take the first eligible three-date sequence per person, with the earlier and current measurements 1–90 days apart and the next measurement within 1–7 calendar days.

A fixed seeded split reserves whole people for training (23,776), validation (7,925) and final assessment (7,926). Compare a carry-forward baseline, ridge regression, histogram gradient boosting and CatBoost. The three fitted families each have a latest-panel variant and a two-panel variant. Within each target, freeze the candidate with the lowest validation mean absolute error. The final comparison is paired with carry-forward on the held-out people. Test differences have percentile intervals from 1,000 paired bootstrap samples, conditional on the fitted models. Results do not establish performance at other hospitals, in children, or in early detection of disease. No disease score is returned by the journal.

## One-panel study

Exclude everyone represented in any split of the two-panel benchmark. Among the remaining people, use the first observed date as the only input and the first draw on the second observed date as the target. The gap must be 1–7 calendar days. An unusable first or second date excludes that person. The resulting group has a different pattern of follow-up from the two-panel cohort. The two studies' error values cannot establish the benefit of adding a panel.

Sort participant keys and shuffle with NumPy seed 20261210. Allocate 50% to fitting, 15% to validation, 15% to interval calibration and 20% to final testing, using integer split positions. Each person contributes once. All fitted candidates receive the same three current counts and the full training group.

* Carry-forward repeats the initial result. Ridge, histogram gradient boosting and CatBoost estimate the next value directly using the original benchmark settings.
* A second CatBoost fit and TabICLv2 estimate the change. Add the estimate to the first reading to recover the forecast in laboratory units. The foundation model conditions on every training pair, uses four ensemble members and returns its estimated median change. It uses a fixed local checkpoint. Its pretrained weights are frozen.
* The seventh candidate takes the arithmetic mean of the two change-model forecasts. Clip all final forecasts at zero. Choose each outcome's candidate by lowest validation mean absolute error, resolving exact ties in declaration order. Independently select the strongest established method on the same validation group. Report both paired held-out comparisons with 1,000 bootstrap resamples of people and endpoint-specific 95% percentile intervals. These comparisons are exploratory.

For each selected model, divide initial readings into three bands using training-only tertiles. Set an interval radius separately in each band using the calibration group's absolute errors. For a band with `n` calibration observations, take the error at one-based rank `ceil(0.90 × (n + 1))`. Limit the lower endpoint to zero. On the held-out group report observed coverage and mean interval width, overall and by band. Coverage at this hospital need not hold elsewhere or for a particular person. [Split conformal regression](https://www.stat.berkeley.edu/~ryantibs/papers/conformal-jasa.pdf).

## Reproduction

Use Python 3.12. Obtain `KL_dataset.xlsx` from the publisher's DOI page and keep it outside the checkout. The runner verifies the exact input's SHA-256. Choose a fresh path for the aggregate report.

```sh
python -m pip install -r research/serial_counts/requirements.txt
python -m unittest discover -s research/serial_counts -p 'test_*.py'
python research/serial_counts/benchmark.py /path/to/KL_dataset.xlsx /tmp/counts-report.json
python research/serial_counts/render.py /tmp/counts-report.json personal-journal/dist/research.html
```

The command trains on CPU. The report contains split sizes, aggregate errors, versions and provenance. No weights or individual forecasts are exported. Run the static UI from `personal-journal/dist`.

For the one-panel benchmark, also obtain the pinned regression checkpoint and keep it outside the checkout. Its SHA-256 is checked before the experiment. The reference run used PyTorch 2.14.1 on CPU and TabICL 2.2.1. [Publisher checkpoint](https://huggingface.co/jingang/TabICL/blob/4dcd344ece2c00be9e831fdd35bed57b5ad83e19/tabicl-regressor-v2-20260212.ckpt) · [TabICLv2](https://github.com/soda-inria/tabicl).

```sh
python -m pip install 'torch==2.14.1' --index-url https://download.pytorch.org/whl/cpu
python -m pip install -r research/serial_counts/requirements-first-panel.txt
HF_HUB_OFFLINE=1 OMP_NUM_THREADS=4 OPENBLAS_NUM_THREADS=2 python research/serial_counts/first_panel.py /path/to/KL_dataset.xlsx /path/to/tabicl-regressor-v2-20260212.ckpt /tmp/first-panel-results.json
python research/serial_counts/render_first.py /tmp/first-panel-results.json /tmp/first-panel.html
```

The deployed [aggregate JSON](../../personal-journal/dist/first-panel-results.json) contains model names, errors, interval summaries, sample counts, checksums and package versions. The journal displays these results and handles personal entries entirely inside the browser tab.
