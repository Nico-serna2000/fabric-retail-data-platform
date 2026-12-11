-- Run in WH_Gold. Table definitions used in the project.
IF OBJECT_ID('dbo.audit_data_quality', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.audit_data_quality (
        audit_timestamp DATETIME2(6) NOT NULL,
        silver_checked_at DATETIME2(6) NOT NULL,
        pipeline_run_id VARCHAR(64) NULL,
        source_rows BIGINT NOT NULL,
        duplicate_rows BIGINT NOT NULL,
        accepted_rows BIGINT NOT NULL,
        rejected_rows BIGINT NOT NULL,
        silver_rows BIGINT NOT NULL,
        gold_rows BIGINT NOT NULL,
        silver_amount_gbp DECIMAL(38,4),
        gold_amount_gbp DECIMAL(38,4),
        acceptance_rate DECIMAL(12,6),
        quality_status VARCHAR(20)
    );
END;

IF OBJECT_ID('dbo.audit_pipeline_runs', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.audit_pipeline_runs (
        run_id VARCHAR(64) NOT NULL,
        pipeline_name VARCHAR(100),
        status VARCHAR(30),
        invoke_type VARCHAR(30),
        start_time_utc DATETIME2(6),
        end_time_utc DATETIME2(6),
        duration_seconds DECIMAL(18,3),
        error_code VARCHAR(100),
        error_message VARCHAR(8000),
        collected_at DATETIME2(6)
    );
END;
