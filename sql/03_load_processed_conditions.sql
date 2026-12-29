-- LoadProcessedConditions in the Step Functions integration preview.
-- Reference SQL. Angle brackets mark runtime values.

INSERT INTO healthflow_processed.conditions
SELECT TRY_CAST(NULLIF(start,'') AS DATE),
    TRY_CAST(NULLIF(stop,'') AS DATE),
    patient,
    encounter,
    system,
    CAST(code AS VARCHAR),
    description,
    ingest_date, run_id
FROM healthflow_raw.conditions
WHERE ingest_date='<INGEST_DATE>'
AND run_id='<RUN_ID>';
