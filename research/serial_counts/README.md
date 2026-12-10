# Repeat blood counts from one hospital

We tested whether a model given two panels can estimate the next observed haemoglobin, white blood cell count and platelet count more accurately than using the latest measurement as its estimate. Read the [held-out results](../../personal-journal/dist/research.html) or reproduce the study with the commands below.

## Data and eligibility

The source is the public, pseudonymised Klinikum Lippe Detmold release by Barış Gün Sürmeli, René Staritzbichler, Clemens Friedrich Ringel, Saleem Al-Dakkak, Helene Dörksen and Thorsten Kaiser. [Version 1, 7 July 2025, DOI and CC BY 4.0 licence](https://doi.org/10.5281/zenodo.15674541). The authors excluded certain samples, including single-sample participants and recent documented transfusions. The workbook reports shifted specimen collection times. Age, neutrophils, leukaemia outcomes and clinician review or referral times are unavailable.

We verified the publisher's MD5 and pinned SHA-256 for the 45,864,858-byte workbook. The program reads only the participant key, collection time and the three analytes. Source Hb is converted from g/dL to g/L. The other two numeric values are expressed in ×10⁹/L, equivalent to the supplied ×10³/µL.

Use the first collected specimen on each observed calendar date. An ambiguous first timestamp or an unusable value disqualifies windows containing that day. Take the first eligible three-date sequence per person, with the earlier and current measurements 1–90 days apart and the next measurement within 1–7 calendar days. The future result and gap are unavailable to the predictor. This estimates an observed result conditional on repeat testing. Test timing is selected by care processes, and the participants are from a single centre. No inference is made about who should have another test.

## Model comparison

A fixed seeded split reserves whole people for training (23,776), validation (7,925) and final assessment (7,926). Compare a carry-forward baseline, ridge regression, histogram gradient boosting and CatBoost. The three fitted families each have a latest-panel variant and a two-panel variant. Within each target, freeze the candidate with the lowest validation mean absolute error. The final comparison is paired with carry-forward on the held-out people. Test differences have percentile intervals from 1,000 paired bootstrap samples, conditional on the fitted models. Results do not establish performance at other hospitals, in children, or in early detection of disease. No disease score is returned by the journal.

## Reproduction

Use Python 3.12. Obtain `KL_dataset.xlsx` from the publisher's DOI page and keep it outside the checkout. The runner verifies the exact input's SHA-256. Choose a fresh path for the aggregate report.

```sh
python -m pip install -r research/serial_counts/requirements.txt
python -m unittest discover -s research/serial_counts -p 'test_*.py'
python research/serial_counts/benchmark.py /path/to/KL_dataset.xlsx /tmp/counts-report.json
python research/serial_counts/render.py /tmp/counts-report.json personal-journal/dist/research.html
```

The command trains on CPU. The report contains split sizes, aggregate errors, versions and provenance. No weights or individual forecasts are exported. Run the static UI from `personal-journal/dist`.
