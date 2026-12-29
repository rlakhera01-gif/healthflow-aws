-- CreateDimDate in the Step Functions integration preview.
-- Reference SQL. Angle brackets mark runtime values.

CREATE TABLE healthflow_curated.dim_date WITH (format='PARQUET', write_compression='SNAPPY', external_location='s3://<PROJECT_BUCKET>/curated/dim_date/pipeline_run=<EXECUTION_NAME>/')
AS WITH b AS (SELECT CAST(MIN(encounter_start) AS DATE) min_date,
    CAST(MAX(encounter_start) AS DATE) max_date
FROM healthflow_curated.fact_encounter),

d AS (SELECT CAST(x AS DATE) date_value
FROM b CROSS JOIN UNNEST(sequence(CAST(min_date AS TIMESTAMP),CAST(max_date AS TIMESTAMP),INTERVAL '1' DAY)) t(x))
SELECT date_value AS date_key,
    year(date_value) AS year,
    quarter(date_value) AS quarter,
    month(date_value) AS month_number,
    date_format(CAST(date_value AS TIMESTAMP),'%M') AS month_name,
    day(date_value) AS day_of_month,
    day_of_week(date_value) AS day_of_week_number,
    date_format(CAST(date_value AS TIMESTAMP),'%W') AS day_of_week_name,
    week(date_value) AS week_of_year, CASE
WHEN day_of_week(date_value) IN (6,7) THEN true
ELSE false END AS is_weekend
FROM d;
