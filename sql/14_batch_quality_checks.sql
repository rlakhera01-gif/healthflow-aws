-- Portfolio extension: read-only batch checks. Replace both placeholders with
-- the intended partition values. The orchestrator must inspect every result
-- and stop on any nonzero violations before publishing. No DDL or DML.
-- This query is deliberately kept separate from the archived Athena gate.
WITH
rp AS (SELECT id FROM healthflow_raw.patients WHERE ingest_date = '<INGEST_DATE>' AND run_id = '<RUN_ID>'),
re AS (SELECT id FROM healthflow_raw.encounters WHERE ingest_date = '<INGEST_DATE>' AND run_id = '<RUN_ID>'),
rc AS (SELECT 1 AS row_present FROM healthflow_raw.conditions WHERE ingest_date = '<INGEST_DATE>' AND run_id = '<RUN_ID>'),
rm AS (SELECT 1 AS row_present FROM healthflow_raw.medications WHERE ingest_date = '<INGEST_DATE>' AND run_id = '<RUN_ID>'),
rr AS (SELECT 1 AS row_present FROM healthflow_raw.procedures WHERE ingest_date = '<INGEST_DATE>' AND run_id = '<RUN_ID>'),
p AS (SELECT id FROM healthflow_processed.patients WHERE ingest_date = '<INGEST_DATE>' AND run_id = '<RUN_ID>'),
e AS (SELECT id, patient FROM healthflow_processed.encounters WHERE ingest_date = '<INGEST_DATE>' AND run_id = '<RUN_ID>'),
c AS (SELECT encounter, patient FROM healthflow_processed.conditions WHERE ingest_date = '<INGEST_DATE>' AND run_id = '<RUN_ID>'),
m AS (SELECT encounter, patient FROM healthflow_processed.medications WHERE ingest_date = '<INGEST_DATE>' AND run_id = '<RUN_ID>'),
r AS (SELECT encounter, patient FROM healthflow_processed.procedures WHERE ingest_date = '<INGEST_DATE>' AND run_id = '<RUN_ID>')
SELECT 'patients_count_delta' AS check_name, ABS((SELECT COUNT(*) FROM rp) - (SELECT COUNT(*) FROM p)) AS violations
UNION ALL SELECT 'encounters_count_delta', ABS((SELECT COUNT(*) FROM re) - (SELECT COUNT(*) FROM e))
UNION ALL SELECT 'conditions_count_delta', ABS((SELECT COUNT(*) FROM rc) - (SELECT COUNT(*) FROM c))
UNION ALL SELECT 'medications_count_delta', ABS((SELECT COUNT(*) FROM rm) - (SELECT COUNT(*) FROM m))
UNION ALL SELECT 'procedures_count_delta', ABS((SELECT COUNT(*) FROM rr) - (SELECT COUNT(*) FROM r))
UNION ALL SELECT 'empty_patients', CASE WHEN EXISTS (SELECT 1 FROM p) THEN 0 ELSE 1 END
UNION ALL SELECT 'empty_encounters', CASE WHEN EXISTS (SELECT 1 FROM e) THEN 0 ELSE 1 END
UNION ALL SELECT 'null_patient_key', COUNT(*) FROM p WHERE id IS NULL OR TRIM(id) = ''
UNION ALL SELECT 'null_encounter_key', COUNT(*) FROM e WHERE id IS NULL OR TRIM(id) = ''
UNION ALL SELECT 'duplicate_patient_keys', COUNT(*) FROM (SELECT id FROM p GROUP BY id HAVING COUNT(*) > 1) dp
UNION ALL SELECT 'duplicate_encounter_keys', COUNT(*) FROM (SELECT id FROM e GROUP BY id HAVING COUNT(*) > 1) de
UNION ALL SELECT 'patient_keys_missing_in_processed', COUNT(*) FROM rp WHERE NOT EXISTS (SELECT 1 FROM p WHERE p.id = rp.id)
UNION ALL SELECT 'patient_keys_missing_in_raw', COUNT(*) FROM p WHERE NOT EXISTS (SELECT 1 FROM rp WHERE rp.id = p.id)
UNION ALL SELECT 'encounter_keys_missing_in_processed', COUNT(*) FROM re WHERE NOT EXISTS (SELECT 1 FROM e WHERE e.id = re.id)
UNION ALL SELECT 'encounter_keys_missing_in_raw', COUNT(*) FROM e WHERE NOT EXISTS (SELECT 1 FROM re WHERE re.id = e.id)
UNION ALL SELECT 'encounter_patient_missing_in_batch', COUNT(*) FROM e WHERE NOT EXISTS (SELECT 1 FROM p WHERE p.id = e.patient)
UNION ALL SELECT 'condition_encounter_patient_mismatch', COUNT(*) FROM c WHERE NOT EXISTS (SELECT 1 FROM e WHERE e.id = c.encounter AND e.patient = c.patient)
UNION ALL SELECT 'medication_encounter_patient_mismatch', COUNT(*) FROM m WHERE NOT EXISTS (SELECT 1 FROM e WHERE e.id = m.encounter AND e.patient = m.patient)
UNION ALL SELECT 'procedure_encounter_patient_mismatch', COUNT(*) FROM r WHERE NOT EXISTS (SELECT 1 FROM e WHERE e.id = r.encounter AND e.patient = r.patient)
ORDER BY check_name;
