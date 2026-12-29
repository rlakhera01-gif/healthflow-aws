-- CreateDimPatient in the Step Functions integration preview.
-- Reference SQL. Angle brackets mark runtime values.

CREATE TABLE healthflow_curated.dim_patient WITH (format='PARQUET', write_compression='SNAPPY', external_location='s3://<PROJECT_BUCKET>/curated/dim_patient/pipeline_run=<EXECUTION_NAME>/') AS
SELECT id AS patient_id,
    birthdate,
    deathdate,
    gender,
    race,
    ethnicity,
    marital,
    city,
    state,
    zip,
    income,
    healthcare_expenses, healthcare_coverage
FROM healthflow_processed.patients
WHERE ingest_date='<INGEST_DATE>'
AND run_id='<RUN_ID>';
