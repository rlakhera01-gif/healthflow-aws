-- CreateReadmissionFeatures in the Step Functions integration preview.
-- Reference SQL. Angle brackets mark runtime values.

CREATE TABLE healthflow_curated.patient_readmission_features WITH (format='PARQUET', write_compression='SNAPPY', external_location='s3://<PROJECT_BUCKET>/curated/patient_readmission_features/pipeline_run=<EXECUTION_NAME>/')
AS WITH inpatient AS (SELECT *
FROM healthflow_curated.fact_encounter
WHERE encounterclass='inpatient'),

next_admission AS (SELECT i.encounter_id,
    MIN(n.encounter_start) AS next_inpatient_start
FROM inpatient i
LEFT JOIN inpatient n ON i.patient_id=n.patient_id
AND n.encounter_start>i.encounter_stop
GROUP BY i.encounter_id),

prior_counts AS (SELECT i.encounter_id,
    COUNT(e.encounter_id) AS prior_encounter_count,
    COUNT_IF(e.encounterclass='inpatient') AS prior_inpatient_count
FROM inpatient i
LEFT JOIN healthflow_curated.fact_encounter e ON i.patient_id=e.patient_id
AND e.encounter_start<i.encounter_start
GROUP BY i.encounter_id),

cc AS (SELECT encounter_id,
    COUNT(*) condition_count
FROM healthflow_curated.fact_condition
GROUP BY encounter_id),

mc AS (SELECT encounter_id,
    COUNT(*) medication_count
FROM healthflow_curated.fact_medication
GROUP BY encounter_id),

pc AS (SELECT encounter_id,
    COUNT(*) procedure_count
FROM healthflow_curated.fact_procedure
GROUP BY encounter_id)
SELECT i.encounter_id,
    i.patient_id,
    i.encounter_start,
    i.encounter_stop,
    date_diff('year',p.birthdate,CAST(i.encounter_stop AS DATE)) AS age_at_discharge,
    p.gender,
    i.encounter_duration_minutes,
    i.total_claim_cost,
    i.patient_responsibility,
    COALESCE(pr.prior_encounter_count,0) AS prior_encounter_count,
    COALESCE(pr.prior_inpatient_count,0) AS prior_inpatient_count,
    COALESCE(cc.condition_count,0) AS condition_count,
    COALESCE(mc.medication_count,0) AS medication_count,
    COALESCE(pc.procedure_count,0) AS procedure_count, CASE
WHEN na.next_inpatient_start IS NOT NULL
AND date_diff('day',CAST(i.encounter_stop AS DATE),CAST(na.next_inpatient_start AS DATE)) BETWEEN 0
AND 30 THEN 1
ELSE 0 END AS readmitted_30d
FROM inpatient i JOIN healthflow_curated.dim_patient p ON i.patient_id=p.patient_id
LEFT JOIN next_admission na ON i.encounter_id=na.encounter_id
LEFT JOIN prior_counts pr ON i.encounter_id=pr.encounter_id
LEFT JOIN cc ON i.encounter_id=cc.encounter_id
LEFT JOIN mc ON i.encounter_id=mc.encounter_id
LEFT JOIN pc ON i.encounter_id=pc.encounter_id;
