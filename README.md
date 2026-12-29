# HealthFlow · AWS healthcare data pipeline

**Rahul Lakhera · NJIT master's project · 2026**

How can an analyst tell whether a dashboard reflects the latest completed batch? HealthFlow checks each stage from the five synthetic source files through the QuickSight refresh. The final run reconciled **10,201 inpatient encounters** with **zero prediction mismatches** and **zero rows dropped**.

[Workflow](reference/workflow.asl.json) · [Athena SQL](sql) · [Scoring source](reference/healthflow_score.py) · [Recorded results](results.json)

## Run an example in under a minute

With Python 3.10 or later, run both commands from the repository root. They use the standard library and require no cloud credentials.

```bash
python3 local/demo.py
python3 verify.py
```

The [SQLite example](local/features.sql) generates four inpatient feature rows from a small fixture. Encounter A has two medication records and three procedure records. It stays one row, with counts of two and three. A return on day 30 is positive and a return on day 31 is negative. The demo then introduces a patient from the wrong batch and verifies that validation stops processing.

## Architecture

```mermaid
flowchart TD
   A["CodeBuild runs Synthea"] --> B["S3 landing area"]
   B -->|"Start Step Functions separately"| C["Lambda and Glue crawler"]
   C --> D["Athena loads partitioned Parquet"]
   D --> E{"Counts and joins valid?"}
   E -->|No| Z["Stop and investigate"]
   E -->|Yes| F["Dimensions, facts and features"]
   F --> G["SageMaker Processing"]
   G --> H{"Do predictions reconcile?"}
   H -->|No| Z
   H -->|Yes| I["QuickSight SPICE refresh"]
   I --> J{"Complete with no drops?"}
   J -->|No| Z
   J -->|Yes| K["Accept the batch"]
```

I implemented batch processing, the analytical model, readmission features, model comparison and dashboard refresh checks. Synthea generated the patient histories. The two starts are intentional. CodeBuild creates the files, then a separately started state machine handles the remaining work.

[Operational walkthrough and failure checks](docs/operations.md)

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

This holdout informed model selection. A separate independent test would be needed to estimate performance after selection. The dashboard uses all 10,201 encounters after refitting, including 1,745 observed readmissions and 3,332 positive predictions. The data are synthetic. These results have no established clinical validity.

![Full cohort with 10,201 encounters and the refitted model’s prediction counts](docs/cohort.png)

*Full-data comparison from the final report. These counts describe the refitted dashboard model. The table above uses only the held-out patients.*

## Check the saved results locally

[The verification script](verify.py) walks the 35-state reference workflow, reconciles the recorded split and dashboard counts, checks confusion-matrix arithmetic and verifies model selection against the saved scores. It requires only the Python standard library. It cannot independently recalculate ROC AUC or average precision from aggregate results.

## Reproduction scope

This repository is a reviewable project snapshot. The 13 SQL files were extracted from the archived Step Functions integration preview. The separately saved final scoring script and [bootstrap reference](reference/bootstrap.py.txt) include the later XGBoost comparison. The workflow preview predates that revision. The aggregate results come from the final evaluation and validation outputs.

Account identifiers, bucket names, code revisions and deployment-specific references have been replaced with placeholders. Direct execution of the cloud scoring entry point is disabled. The original AWS resources, deployment permissions, Lambda packages and dashboard are outside the snapshot. The local check does not deploy resources, train models or connect to AWS.
