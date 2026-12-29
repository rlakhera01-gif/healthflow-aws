-- CreateFactProcedure in the Step Functions integration preview.
-- Reference SQL. Angle brackets mark runtime values.

CREATE TABLE healthflow_curated.fact_procedure WITH (format='PARQUET', write_compression='SNAPPY', external_location='s3://<PROJECT_BUCKET>/curated/fact_procedure/pipeline_run=<EXECUTION_NAME>/') AS
SELECT patient AS patient_id,
    encounter AS encounter_id,
    start AS procedure_start,
    stop AS procedure_stop,
    system,
    code,
    description,
    base_cost,
    reasoncode, reasondescription
FROM healthflow_processed.procedures
WHERE ingest_date='<INGEST_DATE>'
AND run_id='<RUN_ID>';
