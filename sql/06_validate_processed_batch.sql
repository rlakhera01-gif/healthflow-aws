-- ValidateProcessedBatch in the Step Functions integration preview.
-- Reference SQL. Angle brackets mark runtime values.

SELECT IF( (SELECT COUNT(*)
FROM healthflow_raw.patients
WHERE ingest_date='<INGEST_DATE>'
AND run_id='<RUN_ID>') = (SELECT COUNT(*)
FROM healthflow_processed.patients
WHERE ingest_date='<INGEST_DATE>'
AND run_id='<RUN_ID>')
AND (SELECT COUNT(*)
FROM healthflow_raw.encounters
WHERE ingest_date='<INGEST_DATE>'
AND run_id='<RUN_ID>') = (SELECT COUNT(*)
FROM healthflow_processed.encounters
WHERE ingest_date='<INGEST_DATE>'
AND run_id='<RUN_ID>')
AND (SELECT COUNT(*)
FROM healthflow_raw.conditions
WHERE ingest_date='<INGEST_DATE>'
AND run_id='<RUN_ID>') = (SELECT COUNT(*)
FROM healthflow_processed.conditions
WHERE ingest_date='<INGEST_DATE>'
AND run_id='<RUN_ID>')
AND (SELECT COUNT(*)
FROM healthflow_raw.medications
WHERE ingest_date='<INGEST_DATE>'
AND run_id='<RUN_ID>') = (SELECT COUNT(*)
FROM healthflow_processed.medications
WHERE ingest_date='<INGEST_DATE>'
AND run_id='<RUN_ID>')
AND (SELECT COUNT(*)
FROM healthflow_raw.procedures
WHERE ingest_date='<INGEST_DATE>'
AND run_id='<RUN_ID>') = (SELECT COUNT(*)
FROM healthflow_processed.procedures
WHERE ingest_date='<INGEST_DATE>'
AND run_id='<RUN_ID>')
AND (SELECT COUNT(*)
FROM healthflow_processed.encounters e
LEFT JOIN healthflow_processed.patients p ON e.patient=p.id
WHERE e.ingest_date='<INGEST_DATE>'
AND e.run_id='<RUN_ID>'
AND p.id IS NULL)=0
AND (SELECT COUNT(*)
FROM healthflow_processed.conditions c
LEFT JOIN healthflow_processed.encounters e ON c.encounter=e.id
WHERE c.ingest_date='<INGEST_DATE>'
AND c.run_id='<RUN_ID>'
AND e.id IS NULL)=0
AND (SELECT COUNT(*)
FROM healthflow_processed.medications m
LEFT JOIN healthflow_processed.encounters e ON m.encounter=e.id
WHERE m.ingest_date='<INGEST_DATE>'
AND m.run_id='<RUN_ID>'
AND e.id IS NULL)=0
AND (SELECT COUNT(*)
FROM healthflow_processed.procedures pr
LEFT JOIN healthflow_processed.encounters e ON pr.encounter=e.id
WHERE pr.ingest_date='<INGEST_DATE>'
AND pr.run_id='<RUN_ID>'
AND e.id IS NULL)=0,
    1,
    CAST('QUALITY_CHECK_FAILED' AS INTEGER)) AS quality_gate;
