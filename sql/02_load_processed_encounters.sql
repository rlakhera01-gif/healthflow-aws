-- LoadProcessedEncounters in the Step Functions integration preview.
-- Reference SQL. Angle brackets mark runtime values.

INSERT INTO healthflow_processed.encounters
SELECT id,
    TRY(CAST(from_iso8601_timestamp(start) AS TIMESTAMP)),
    TRY(CAST(from_iso8601_timestamp(stop) AS TIMESTAMP)),
    patient,
    organization,
    provider,
    payer,
    encounterclass,
    CAST(code AS VARCHAR),
    description,
    base_encounter_cost,
    total_claim_cost,
    payer_coverage, CASE
WHEN reasoncode IS NULL THEN NULL
ELSE CAST(CAST(reasoncode AS BIGINT) AS VARCHAR) END,
    reasondescription,
    ingest_date, run_id
FROM healthflow_raw.encounters
WHERE ingest_date='<INGEST_DATE>'
AND run_id='<RUN_ID>';
