-- SQLite demonstration of encounter-level aggregation and the 30-day label.
-- Scope every input to the selected batch, even if a key also exists in an older run.
WITH visits AS (
  SELECT * FROM encounter WHERE batch = :batch
), admissions AS (
  SELECT * FROM visits WHERE kind = 'inpatient'
), counts AS (
  SELECT encounter_id,
         SUM(kind = 'condition') AS conditions,
         SUM(kind = 'medication') AS medications,
         SUM(kind = 'procedure') AS procedures
  FROM event WHERE batch = :batch
  GROUP BY encounter_id
), history AS (
  SELECT a.encounter_id, COUNT(v.encounter_id) AS previous_visits
  FROM admissions a LEFT JOIN visits v
    ON v.patient_id = a.patient_id AND v.arrived < a.arrived
  GROUP BY a.encounter_id
), next_stay AS (
  SELECT a.encounter_id, MIN(n.arrived) AS next_start
  FROM admissions a LEFT JOIN admissions n
    ON a.patient_id = n.patient_id AND n.arrived > a.discharged
  GROUP BY a.encounter_id
)
SELECT a.encounter_id, h.previous_visits,
       COALESCE(c.conditions, 0) AS conditions,
       COALESCE(c.medications, 0) AS medications,
       COALESCE(c.procedures, 0) AS procedures,
       CASE WHEN julianday(date(s.next_start)) - julianday(date(a.discharged))
                 BETWEEN 0 AND 30 THEN 1 ELSE 0 END AS readmitted_30d
FROM admissions a
JOIN history h USING (encounter_id)
JOIN next_stay s USING (encounter_id)
LEFT JOIN counts c USING (encounter_id)
ORDER BY a.encounter_id;
