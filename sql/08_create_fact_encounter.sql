-- CreateFactEncounter in the Step Functions integration preview.
-- Reference SQL. Angle brackets mark runtime values.

CREATE TABLE healthflow_curated.fact_encounter WITH (format='PARQUET', write_compression='SNAPPY', external_location='s3://<PROJECT_BUCKET>/curated/fact_encounter/pipeline_run=<EXECUTION_NAME>/') AS
SELECT id AS encounter_id,
    patient AS patient_id,
    start AS encounter_start,
    stop AS encounter_stop,
    organization AS organization_id,
    provider AS provider_id,
    payer AS payer_id,
    encounterclass,
    code,
    description,
    base_encounter_cost,
    total_claim_cost,
    payer_coverage, (total_claim_cost-payer_coverage) AS patient_responsibility,
    date_diff('minute',
    start, stop) AS encounter_duration_minutes,
    reasoncode, reasondescription
FROM healthflow_processed.encounters
WHERE ingest_date='<INGEST_DATE>'
AND run_id='<RUN_ID>';
