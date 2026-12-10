# Validation protocol and model limitations

## Pathway study

**Question.** Can reviewers correctly recognise whether the available record supports completion of a particular handoff? Start with children under 18 in simulation, with age bands and local pathways agreed with each site. Define investigation ordered, specimen obtained, valid result posted, clinician review documented, referral transmitted, receiving-team acknowledgement and specialist assessment as distinct events. A source event can be missing, duplicated, delayed, superseded or unverifiable.

1. Observe the current workflow with a GP, laboratory reviewer, receiving clinician and family adviser. Identify an event and a named owner at each boundary. Get the current system's actual coverage and assess whether the existing tool already meets the need.
2. Two clinicians independently label synthetic episodes, including completed external follow-up with missing documentation and a documented handoff requiring further clinical action. Resolve disagreements with a third reviewer. Store unavailable truth as indeterminate. Use new scenarios after training. The workbench offers three practice cases and five scripted referral-receipt cases.
3. Counterbalance reviewers between the local comparator and the prototype using different matched scenarios. Pre-register sampling and analysis. Primary estimand is within-reviewer difference in correct identification of genuinely unresolved handoffs. Secondary outcomes include missed handoffs, false flags, time per record, inter-reviewer agreement, confidence and workload. Report denominators and uncertainty accounting for clustering by reviewer and episode. The study must not interrupt care.
4. Propose an initial 6–10 staff interviews and a small usability pilot per participating system. This is a feasibility target. Use observed prevalence, clustering, missingness and variance to calculate the comparative sample size with a statistician. Specify minimum worthwhile benefit and workload ceiling with clinicians before looking at pilot comparisons.
5. Only after signed governance and site approval, audit historical episodes in a secure environment. Include consecutive eligible patients and symptomatic mimics, record the pre-specified index date, timestamps and final outcome, document loss to follow-up, and hold out a later period or separate site. Compare source-derived events against chart adjudication by reviewers blinded to tool outputs. UK and India estimates are separate.
6. Time from initial presentation to specialist assessment is a downstream outcome. Distinguish investigation interval, referral interval and appointment capacity. Improvement in the exercise cannot demonstrate earlier diagnosis. A later prospective controlled impact study needs its own protocol, event monitoring and ethics review.

Stop on evidence of clinical dependence, missing ground truth that invalidates the endpoint, disproportionate alert burden, unaddressed site bias, or a local system that already solves the problem.

## Facilitated receipt exercise

Use one fresh local database per participant. For example, set `CANSCAN_DB=reviewer-01.sqlite3` when starting the native workbench. With Compose, use a new project name for each participant so the named volume is separate. End one session before starting the next on the same port. Give the participant the workbench URL. The facilitator keeps the answer key and terminal. A role label does not identify an individual.

1. Practise with Cedar, Willow or Rowan. Then assign Birch, Elm, Aspen, Maple and Linden. Keep the five new timelines free of prior observations. Ask the reviewer to use the primary-care or specialist reviewer role, select one supporting event and judge receipt as of the end of day 2. Leave the order and any training assistance in the study notes.
2. Read the debrief only after the participant has finished. The report selects the first clinician-role response for each assigned case. It excludes practice cases, facilitator entries and later revisions. It lists unreviewed cases separately. Each response contributes at most one count.
3. Discuss cases with identical visible evidence. A transmitted referral and an empty correspondence file can coexist with a referral received elsewhere, a referral still outstanding, or a receiving record that cannot be recovered. Two other extracts include direct receiving-team evidence. The date of receipt, recording of an acknowledgement and later attendance are separate events.
4. Report agreement with the finding supported by the extract as a count over reviewed cases. The cited event is available for discussion and is not scored automatically. The cross-tabulation shows findings against the scripted receiver status, including indeterminate status. A correct guess at a hidden outcome earns no credit unless supported by the extract. The case mix was constructed to demonstrate this distinction. It cannot estimate real-world prevalence, diagnostic accuracy, referrals missed or clinical benefit.

These five cases and their answer key are authored teaching material. Independent clinical adjudication, comparator assignment and timing belong to the subsequent study. Use fresh, unseen cases for that study.

## Comparing independent reviewers

For two or more participants, use the numbered sessions in the README. Each person reviews the same five cases independently. The starting case advances one position for each successive reviewer and wraps after five. This balances the starting positions across complete groups of five. The picker allows skips and revisions, so presentation order does not establish the actual reading order. Keep any practice or training outside the assigned session. Discuss the answer key only after everyone has finished.

The facilitator reads the comparison offline after closing the servers. A reviewer who chooses “cannot establish receipt” has answered the question. A blank case remains unanswered. For each case the report displays every reviewer's first finding, the event cited, and the finding supported by the extract. Later corrections stay in the individual history.

| Report measure | Counting rule |
|---|---|
| Response coverage | Submitted first findings out of five assigned cases per enrolled reviewer. |
| Reviewer agreement | Each pair of reviewers contributes once per case both answered. Count matching findings over observed pairs. The possible-pair count includes all assigned cases. Zero observed pairs means agreement cannot be assessed. |
| Agreement with the extract | Count individual first findings that match the authored answer over all submitted findings. A pair can agree while both answers lack support. |
| Cases for discussion | A case enters the list if two findings differ, or at least two respondents share the same unsupported finding. A facilitator can inspect the cited events to understand the reason. |

These are descriptive comparisons on designed cases. With partial completion, cases attracting more responses contribute more reviewer pairs. Clinical reliability, comparison with existing practice and time to diagnosis require separate evidence.

## Independent reading of flagged cases

After collecting participant responses, the facilitator opens the adjudication session and assigns a clinician who has not seen the participant findings or the authored answer key. A01 is a workstation session code. The facilitator is responsible for choosing a different person. Every case has been flagged, so the reader knows the set was selected for review. The screen withholds the individual answers, the reason for selection and the scripted receiving-service record.

The clinician reads the same extract through day 2, records what it establishes and cites an event. “Cannot establish receipt” is a complete reading. Reopening the session restores the reader’s own history. A correction adds a revision with a UTC timestamp.

Once the independent reading is complete, discuss the source event each person relied on. If the independent reading differs from the authored finding, review whether the fictional case or the study instructions are ambiguous. Keep both interpretations in the study record. Agreement between the original reviewers and agreement with the authored extract continue to use the original first answers.

The JSON comparison distinguishes flagged cases awaiting assignment, assigned cases awaiting a reading and completed readings. It retains the first answers available at assignment and flags subsequent changes. Restart the adjudication session to add newly eligible cases. The Markdown debrief can be read alongside the study team after the exercise. Selected disputed cases cannot establish performance across the full case mix.

## Historical CNN and modern experiment

The reference architecture is a 3-layer convolutional PyTorch classifier on 64×64 RGB cell crops. The historic two-case split and its pseudo-identifiers cannot establish patient-level performance. Distribution shift, stain/scan artefacts, healthy-control spectrum bias, lack of symptom chronology and image selection limit transportability. The project has no validated diagnostic threshold or patient probability.

A cohort directory requires provenance.json with dataset, version, purpose, permission_reference, patient_mapping_source and outcome_source. Manifest rows give filename, patient_id, cell_label and patient_outcome. A patient outcome must come from the reference standard separately from the cell label. The scanner rejects missing provenance, inconsistent outcomes, traversal, repeated file paths and decoded-image duplicates. A 64-bit difference hash with Hamming distance at most two flags perceptually close images for reconciliation before splitting. Declared strings cannot authenticate patients. Require the custodian's mapping and split/consent evidence.

The current experiment runs deterministic CPU stratified patient-level outer folds. Separate training and calibration patients within each fold. A single temperature is fit only on calibration logits. Assessment folds are internal development evaluation. Pre-specify the 0.5 operating point. Report cell- and group-level sensitivity, specificity, precision, recall, NPV, ROC-AUC, average precision (step-integrated PR summary), Brier score and counts. Undefined rates are JSON null. Compute percentile intervals by stratified bootstrap of out-of-fold patient summaries. This conditional interval omits refitting and site uncertainty. Calibrated cell scores averaged per patient have no validated clinical probability interpretation. The report carries manifest/image fingerprints, split ledger, configuration, versions and checkpoint hashes.

Future comparison: pre-specify a frozen pretrained encoder and a simple baseline under identical patient partitions, local licence and model provenance; record PR-AUC, calibration curves/slope, threshold performance, missing data and subgroup intervals. Avoid tuning using C-NMC challenge test or cAItomorph's released test. If a truly independent custodian site is secured, lock the preprocessing/aggregator/threshold before evaluation. A pretrained score or a confidence interval from synthetic images cannot select a clinical model. No clinical performance study or external validation has taken place.
