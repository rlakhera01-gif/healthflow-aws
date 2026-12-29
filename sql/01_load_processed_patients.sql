-- LoadProcessedPatients in the Step Functions integration preview.
-- Reference SQL. Angle brackets mark runtime values.

INSERT INTO healthflow_processed.patients
SELECT id,
    TRY_CAST(NULLIF(birthdate, '') AS DATE),
    TRY_CAST(NULLIF(deathdate, '') AS DATE),
    ssn,
    drivers,
    passport,
    prefix,
    first,
    middle,
    last,
    suffix,
    maiden,
    marital,
    race,
    ethnicity,
    gender,
    birthplace,
    address,
    city,
    state,
    county,
    CAST(fips AS VARCHAR),
    CAST(zip AS VARCHAR),
    lat,
    lon,
    healthcare_expenses,
    healthcare_coverage,
    income,
    ingest_date, run_id
FROM healthflow_raw.patients
WHERE ingest_date='<INGEST_DATE>'
AND run_id='<RUN_ID>';
