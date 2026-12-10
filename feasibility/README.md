# Are earlier blood counts available for a childhood ALL study?

A feasibility question for an academic lead and data custodian: among children aged under 18 with a first registry-confirmed diagnosis of acute lymphoblastic leukaemia (ALL), and symptomatic comparison children from the same practices and calendar periods, how many had one or two usable full blood counts available before the index date?

The existing CanScan pathway study evaluates review and referral handoffs. This feasibility study asks whether sufficient data exist for a distinct first-diagnosis prediction study. Follow-up after treatment and detection of relapse require their own cohort, outcome definitions and validation.

## Request for the custodian

Please identify the latest **complete linked release** suitable for this question. Record the extract version, the last date of complete cancer registration, the pathology coverage dates, the ability to distinguish result availability from collection, and the units and nature of neutrophil results. Return approved aggregate counts, broken down by case and comparison group, showing how many children have a usable panel and how many have panels on two distinct days. Specify coverage by age band, site and year where disclosure controls allow. If availability timestamps or historical amendments are unavailable, report the limitation separately. Request the number excluded for insufficient observation and outcome linkage.

Discuss this as an extension with the OX94 team. Dr Defne Saatci leads an Oxford project on earlier detection of childhood and young adult cancers, including ALL. QResearch is now hosted at Queen Mary University of London. A researcher employed by a UK university can lead an application and The Inner Peace Foundation can contribute as a co-applicant. [OX94](https://www.qresearch.org/research/research-programs-and-projects/development-and-validation-of-a-risk-assessment-tool-to-improve-early-detection-of-childhood-adolescent-and-young-adult-cancer/) · [Eligibility](https://qweb.qresearch.org/SelfSignUp.aspx) · [Contact](https://www.qresearch.org/about/contact-us/)

## Run the coverage check

Run the tests from this directory with `python -m unittest discover -s job -v`. They use only invented events and the Python standard library. The query runs on SQLite with window functions. A custodian using another SQL engine should port the small VALUES table and verify all fixtures locally before use.

Build these two local study views in the approved environment.

| View | One row represents | Fields |
| --- | --- | --- |
| eligible_child | One eligible, distinct child. Keep children with zero recorded tests. | child_key (unique), study_group (all_case or comparison). |
| panel_version | One version of a full blood count specimen report. | child_key, specimen_key, monotonically increasing version, collection_day, available_day, status, hb_ok, wbc_ok, anc_ok, plt_ok. |

For cases, day zero is the first confirmed ALL diagnosis. For comparisons, assign an analogous index date under a pre-agreed risk-set sampling design, including the same preceding observation requirement of 90 days. Define symptom eligibility identically in both groups, exclude earlier leukaemia and follow local linked-record rules when identifying children at risk. These retrospective anchors measure data availability. A future prospective model must use an observable decision point, such as release of an eligible report.

Use stable, locally generated keys. Day fields are signed calendar-day offsets from the index. For available_day use when that report version was visible to the intended clinician. Specify tie ordering by version within specimen. Keep a stable collection day per specimen. Missing or invalid dates require a separate coverage count. Map preliminary and withdrawn versions explicitly. Set each analyte flag to 1 only for a usable quantitative value with verified unit and specimen meaning in that version. ANC requires an absolute neutrophil count. An unknown unit, a percentage alone or a missing reading does not qualify. Complete means all four counts on the same report.

Run `job/coverage.sql` against the two local views. At each cutoff (1, 7 or 30 days before the index), the query considers reports collected from day −90 through that cutoff and already released by that day. It uses the latest visible version, then checks validity. An amendment released later cannot revise an earlier snapshot. Multiple panels on one day count once toward serial coverage. Output counts use distinct children as denominators. Apply the custodian's disclosure and complementary suppression rules locally before releasing counts. No small-cell threshold is assumed by the query.

## Model and deployment decision

If enough evaluable cases and comparisons remain, agree a clinically actionable horizon and split by child, then reserve later dates and a separate practice or site for evaluation. Compare current practice, a simple model using the latest panel, and the same model with prior panels. Include symptoms and age as prespecified baseline predictors. Compare regularised logistic regression, gradient boosting and an eligible tabular foundation model on the same data available at the index. Estimate predictive values and alert burden using the eligible population prevalence or appropriate sampling weights. Predefine alert workload with clinicians, assess missed cases, false alerts per 1,000 children, calibration, lead time, subgroup uncertainty and access to repeat testing. A retrospective improvement warrants a prospective silent evaluation.

LeukoAlert v1 (14 July 2026) describes hospital cohorts with 72 CBC parameters. Paediatric prediagnostic coverage and the intended four-value input need verification. Use it as a methods comparator. TabPFN-4 (announced 1 December 2026) is a candidate for evaluation. The publisher announced API access first, with open weights planned for 2027. Confirm the exact checkpoint, terms and supported execution environment with the custodian before any use with clinical data. [LeukoAlert v1](https://data.mendeley.com/datasets/vc7kwnyppz/1) · [TabPFN-4 announcement](https://priorlabs.ai/blog-posts/tabpfn-4)

For a first cloud rehearsal, use the synthetic Azure ML v2 command job in `azure-smoke.yml`. It runs the same four local tests and uploads only the SQL and fixture code. It expects an existing CPU cluster called `canscan-cpu` and an environment registered as `canscan-python:1` with Python 3.12 and SQLite window functions; change the references to assets approved for your workspace. One node is requested, with a 600-second job limit. Allow the cluster to scale to zero between jobs. Agree funding, subscription, workspace and region before submission. For a provider using AWS, the same tests can run inside an isolated SageMaker AI training job. Clinical data analysis belongs in the environment named in the data agreement. [Azure command jobs](https://learn.microsoft.com/en-us/azure/machine-learning/reference-yaml-job-command?view=azureml-api-2) · [SageMaker isolation](https://docs.aws.amazon.com/sagemaker/latest/dg/mkt-algo-model-internet-free.html)
