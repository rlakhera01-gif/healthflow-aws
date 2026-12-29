# HealthFlow · AWS healthcare data pipeline

**Rahul Lakhera · NJIT master's project · 2026**

I built a pipeline that turns five synthetic healthcare datasets into a QuickSight dashboard of inpatient encounters and 30-day readmissions.

In the final run, **all 10,201 scored encounters reached the dashboard**. The refresh dropped zero rows and the predictions matched the saved output.

[Step Functions workflow](reference/workflow.asl.json) · [Athena SQL](sql) · [Scoring code](reference/healthflow_score.py) · [Recorded results](results.json) · [Operations guide](docs/operations.md)

## Run the local example

Use Python 3.10 or later from the repository root. The example and tests use only the standard library.

```bash
python3 local/demo.py
python3 -m unittest -v local.test_features
python3 verify.py
```

The first command produces four rows from a small SQLite database. The second runs [seven regression tests](local/test_features.py). The last checks the archived workflow and reconciles the recorded results. All three run offline.

## Two ways the numbers can go wrong

| Failure | How to reproduce it | Check |
|---|---|---|
| A join inflates counts | Encounter A has two medications and three procedures. Joining their detail rows directly would produce six combinations. | [Aggregate events](local/features.sql) before joining. A stays one row with counts of two and three. |
| An older batch hides a missing patient | Change A to reference a patient who appears only in a previous batch. A lookup on patient ID alone would succeed. | [Validate both the ID and the batch](local/demo.py). The demo rejects the record. |

The second check tightens the [archived Athena query](sql/06_validate_processed_batch.sql), which scopes the child rows to a batch and joins parent records by ID alone.

The [operations guide](docs/operations.md) explains how to investigate a mismatch. The local tests also cover overlapping visits, outpatient visits and returns on days 30 and 31.

## Architecture

CodeBuild runs Synthea and writes five CSV files to S3. I start Step Functions separately once the batch is present.

The recorded workflow took 32 minutes and 29 seconds, excluding data generation.

```mermaid
flowchart TD
    A["S3 landing files"] --> B["Lambda promotes the batch and Glue catalogs it"]
    B --> C["Athena writes partitioned Parquet"]
    C --> D{"Counts and relationships valid?"}
    D -->|Yes| E["Build two dimensions, four facts and encounter features"]
    E --> F["SageMaker compares models and scores encounters"]
    F --> G{"Predictions reconciled?"}
    G -->|Yes| H["Refresh QuickSight SPICE and check row counts"]
    D -->|No| I["Stop and investigate"]
    G -->|No| I
    H -->|Failed or dropped rows| I
    H -->|Complete| J["Accept the batch"]
```

## What to inspect

1. [Batch validation](sql/06_validate_processed_batch.sql) compares raw and processed counts and checks that clinical records have matching patients or encounters.

2. [Encounter facts](sql/08_create_fact_encounter.sql) sit alongside condition, medication and procedure facts. Patient and date dimensions support reporting. The processed tables use ingestion dates and run IDs. The curated tables represent the selected batch.

3. [Feature construction](sql/13_create_readmission_features.sql) aggregates prior visits and clinical records to one row per inpatient encounter. The label uses the next qualifying admission within 30 days.

4. [Training and scoring](reference/healthflow_score.py) separates patients across training and holdout sets, compares candidates using average precision, then refits the selected model on all encounters before publishing predictions.

![The patient dimension joins to encounters. Clinical facts are aggregated before the scored view.](docs/encounters.png)

## Recorded model comparison

The November 10, 2026 run used 8,047 training encounters from 3,198 patients and 2,154 holdout encounters from 800 other patients. No patients appeared in both groups.

| Model | Holdout average precision | Holdout ROC AUC | False negatives |
|---|---:|---:|---:|
| Logistic regression | 0.6418 | 0.8956 | 40 |
| XGBoost | 0.7031 | 0.9163 | 29 |

This holdout informed model selection. A separate independent test would be needed to estimate performance after selection. The dashboard uses all 10,201 encounters after refitting, including 1,745 observed readmissions and 3,332 positive predictions.

The data are synthetic. These results have no established clinical validity.

![Full cohort with 10,201 encounters and the refitted model’s prediction counts](docs/cohort.png)

*Full-data comparison from the final report. These counts describe the refitted dashboard model. The table above uses only the held-out patients.*

## Additional batch quality checks

The [batch diagnostics query](sql/14_batch_quality_checks.sql) is a portfolio extension of the original quality gate. It returns **19 named checks** covering per-table row-count differences, empty primary tables, null and duplicate keys, bidirectional patient/encounter key reconciliation, and event-to-encounter/patient consistency.

All parent and child inputs are scoped to both the selected ingestion date and run ID.

The query is read-only. A pipeline integrating it must inspect all 19 results and stop before publication if any violation is nonzero. It does not change the historical workflow or claim to have been deployed on AWS.

The regression suite executes the same SQL over synthetic SQLite partitions, including failures that equal source/target counts alone would miss.

```bash
python -m unittest -v local.test_features local.test_batch_quality
python verify.py
```

This verifies **16 local regression tests** and the recorded workflow consistency. Production adoption still requires Athena integration and orchestration testing.

## Check the saved results locally

[The verification script](verify.py) walks the 35-state reference workflow, reconciles the recorded split and dashboard counts, checks confusion-matrix arithmetic and verifies model selection against the saved scores. It requires only the Python standard library.

It cannot independently recalculate ROC AUC or average precision from aggregate results.

## Reproduction scope

This repository is a reviewable project snapshot. The 13 SQL files were extracted from the archived Step Functions integration preview.

The separately saved final scoring script and [bootstrap reference](reference/bootstrap.py.txt) include the later XGBoost comparison. The workflow preview predates that revision. The aggregate results come from the final evaluation and validation outputs.

Account identifiers, bucket names, code revisions and deployment-specific references have been replaced with placeholders.

Direct execution of the cloud scoring entry point is disabled. The original AWS resources, deployment permissions, Lambda packages and dashboard are outside the snapshot. The local check does not deploy resources, train models or connect to AWS.
