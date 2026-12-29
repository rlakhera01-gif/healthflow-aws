-- CreateFactMedication in the Step Functions integration preview.
-- Reference SQL. Angle brackets mark runtime values.

CREATE TABLE healthflow_curated.fact_medication WITH (format='PARQUET', write_compression='SNAPPY', external_location='s3://<PROJECT_BUCKET>/curated/fact_medication/pipeline_run=<EXECUTION_NAME>/') AS
SELECT patient AS patient_id,
    encounter AS encounter_id,
    payer AS payer_id,
    start AS medication_start,
    stop AS medication_stop,
    code,
    description,
    base_cost,
    payer_coverage,
    dispenses,
    totalcost,
    reasoncode, reasondescription
FROM healthflow_processed.medications
WHERE ingest_date='<INGEST_DATE>'
AND run_id='<RUN_ID>';
