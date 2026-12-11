-- Inspect historical quality results.
SELECT * FROM dbo.audit_data_quality ORDER BY audit_timestamp DESC;

-- Verify sequential synchronization does not create duplicates.
SELECT COUNT_BIG(*) AS total_rows,
       COUNT_BIG(DISTINCT run_id) AS unique_runs,
       COUNT_BIG(*) - COUNT_BIG(DISTINCT run_id) AS duplicates,
       MAX(collected_at) AS last_sync_utc
FROM dbo.audit_pipeline_runs;

SELECT status, COUNT_BIG(*) AS total_runs,
       AVG(duration_seconds) AS avg_duration_seconds
FROM dbo.audit_pipeline_runs
GROUP BY status;
