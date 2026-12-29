-- CreateFactCondition in the Step Functions integration preview.
-- Reference SQL. Angle brackets mark runtime values.

CREATE TABLE healthflow_curated.fact_condition WITH (format='PARQUET', write_compression='SNAPPY', external_location='s3://<PROJECT_BUCKET>/curated/fact_condition/pipeline_run=<EXECUTION_NAME>/') AS
SELECT patient AS patient_id,
    encounter AS encounter_id,
    start AS condition_start,
    stop AS condition_stop,
    system,
    code, description
FROM healthflow_processed.conditions
WHERE ingest_date='<INGEST_DATE>'
AND run_id='<RUN_ID>';
