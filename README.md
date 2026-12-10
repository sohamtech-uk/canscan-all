# canscan-all

A browser-based blood count journal and a research workbench for earlier recognition of childhood leukaemia. The journal accepts haemoglobin, white blood cells, neutrophils and platelets, records units and dates, and compares consecutive panels. Two studies measure how accurately machine learning can forecast the next recorded count from one or two blood panels.

## Open the application

[Open the public blood count journal](https://canscan-all.vercel.app/) · [One-panel study](https://canscan-all.vercel.app/first-panel.html) · [Two-panel study](https://canscan-all.vercel.app/research.html)

To run the same interface locally, use Python 3 from the repository root.

```sh
python -m http.server 8000 --bind 127.0.0.1 --directory personal-journal/dist
```

Open [the journal](http://127.0.0.1:8000/). The static files in `personal-journal/dist` require no installation or backend. Values stay in the browser tab. Download a journal before refreshing or leaving and reopen it on your own device for a later entry. The study shows aggregate results. It does not offer a personal leukaemia or relapse score.

Choose **Try fictional history** to run a model immediately in the browser. **Test my journal history** uses a person's existing dated readings to compare a local ridge regression with repeating the previous count. The display reports errors on past measurements. The foundation-model comparison runs separately on the research cohort.

## Reproduce the machine learning

The one-panel study compares seven approaches, including CatBoost, the TabICLv2 foundation model, and an equal-weight average of their forecasts. It tests accuracy and the coverage of 90% prediction intervals in people excluded from the two-panel study. The earlier experiment compares four model families on repeat measurements. Both runners verify their inputs and return aggregate metrics. [Methods and reproduction instructions](research/serial_counts/README.md).

The historical cell-image baseline, cohort validator and synthetic texture generator are in `canscan/`. See [source attribution](SOURCE-NOTICE.md). With Python 3.12 and the research dependencies installed, run `python -m canscan.synthetic research-data/texture-demo` followed by `python -m canscan.experiment research-data/texture-demo configs/smoke.json runs/texture-demo`. Outputs are local research artefacts.

## Run the fictional reviewer workbench

Use `docker compose up --build` and open [the local workbench](http://127.0.0.1:8000/). It runs a separate local exercise with invented cases and stores reviewer responses in a local database. [Technical design](docs/ARCHITECTURE.md) · [Reviewer study](docs/VALIDATION_PROTOCOL.md) · [Clinical safety](docs/CLINICAL_SAFETY.md).

The [feasibility check](feasibility/README.md) helps an approved data partner count how often serial results were available before a first diagnosis. An Azure ML command-job example runs the synthetic tests.

## Collaborate

We welcome paediatric haematology and oncology teams, GPs, laboratories, researchers, software engineers and family advocates. We are interested in how clinicians could act sooner on results already available and how to measure the burden of false alerts. Use [public issues](https://github.com/sohamtech-uk/canscan-all/issues) for technical questions or proposals. Share only fictional or aggregate examples there. Contact the project privately at info@theinnerpeace.org for partnership enquiries.

The public repository contains reviewed source, tests, source-generated fictional exercises and aggregate benchmark results. Obtain any clinical data and weights separately from the appropriate custodian. The app is a research and journaling prototype.
