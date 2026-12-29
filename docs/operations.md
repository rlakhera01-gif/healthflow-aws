# From a source batch to a dashboard

The project used two explicit starts. CodeBuild ran [Synthea](https://github.com/synthetichealth/synthea) to generate five synthetic CSVs. Once those exports were present, a Step Functions execution started the pipeline. The final recorded workflow ran in 32 minutes and 29 seconds. This duration excludes the separate generation step.

## What a run needs

| Stage | Input and checks | Output |
|---|---|---|
| Landing | Patients, encounters, conditions, medications and procedures from the same Synthea run | Five complete source files in S3 |
| Raw | A Lambda function promotes the batch. Glue catalogs the raw files. | Partitioned source tables identified by ingestion date and run ID |
| Processed | Five Athena loads parse dates, timestamps and codes. Compare counts with source files and check for missing parents. | Parquet data grouped by batch |
| Curated | Select one batch. Create two dimensions, four fact tables and the feature table. | A reporting snapshot with one feature row per inpatient encounter |
| Scoring | Split by patient, compare average precision, refit the chosen estimator and score the snapshot. | Predictions, holdout metrics and validation totals |
| Reporting | Request a full SPICE refresh and poll its status. Require completion, a positive row count and zero dropped rows. | Clinical and risk views that can be reconciled to the saved predictions |

## Investigating a failed run

1. Identify the batch by ingestion date and run ID. Record the Step Functions execution separately so that a retry can be distinguished from its source data.
2. For a count discrepancy, compare the five raw and processed counts for that batch. Check CSV parsing and which partitions Glue discovered. Equal counts alone cannot rule out duplicate keys.
3. For an orphan, inspect the patient or encounter key in **the same batch**. The archived [Athena gate](../sql/06_validate_processed_batch.sql) filters child rows by batch but joins parents by ID alone. A prior batch may contain that ID. The [local example](../local/demo.py) demonstrates a stricter check using both batch and ID.
4. For a scoring discrepancy, compare distinct encounter IDs and row counts before and after the join. Multiple medications and procedures for the same visit must be aggregated separately before joining.
5. If SPICE reports a failure or dropped rows, inspect the ingestion status and reconcile the published count before treating the dashboard as current.

## Reading the reference code

The [workflow preview](../reference/workflow.asl.json) and [Athena extracts](../sql) illustrate the original orchestration. The [later scoring revision](../reference/healthflow_score.py) and [recorded evaluation](../results.json) document the final comparison. Creating a fresh AWS deployment would also require account-specific IAM roles, Lambda packages, Glue and Athena configuration, S3 destinations, a processing image and a QuickSight dataset. The archived workflow includes cleanup and table replacement steps. Use the local demo to inspect the logic without touching those resources.
