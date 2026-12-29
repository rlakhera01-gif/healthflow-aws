-- LoadProcessedMedications in the Step Functions integration preview.
-- Reference SQL. Angle brackets mark runtime values.

INSERT INTO healthflow_processed.medications
SELECT TRY(CAST(from_iso8601_timestamp(start) AS TIMESTAMP)),
    TRY(CAST(from_iso8601_timestamp(stop) AS TIMESTAMP)),
    patient,
    payer,
    encounter,
    CAST(code AS VARCHAR),
    description,
    base_cost,
    payer_coverage,
    dispenses,
    totalcost, CASE
WHEN reasoncode IS NULL THEN NULL
ELSE CAST(CAST(reasoncode AS BIGINT) AS VARCHAR) END,
    reasondescription,
    ingest_date, run_id
FROM healthflow_raw.medications
WHERE ingest_date='<INGEST_DATE>'
AND run_id='<RUN_ID>';
