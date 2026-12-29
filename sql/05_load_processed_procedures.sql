-- LoadProcessedProcedures in the Step Functions integration preview.
-- Reference SQL. Angle brackets mark runtime values.

INSERT INTO healthflow_processed.procedures
SELECT TRY(CAST(from_iso8601_timestamp(start) AS TIMESTAMP)),
    TRY(CAST(from_iso8601_timestamp(stop) AS TIMESTAMP)),
    patient,
    encounter,
    system,
    CAST(code AS VARCHAR),
    description,
    base_cost, CASE
WHEN reasoncode IS NULL THEN NULL
ELSE CAST(CAST(reasoncode AS BIGINT) AS VARCHAR) END,
    reasondescription,
    ingest_date, run_id
FROM healthflow_raw.procedures
WHERE ingest_date='<INGEST_DATE>'
AND run_id='<RUN_ID>';
