CREATE TABLE [dbo].[audit_pipeline_runs] (
    [run_id]           VARCHAR (64)    NOT NULL,
    [pipeline_name]    VARCHAR (100)   NULL,
    [status]           VARCHAR (30)    NULL,
    [invoke_type]      VARCHAR (30)    NULL,
    [start_time_utc]   DATETIME2 (6)   NULL,
    [end_time_utc]     DATETIME2 (6)   NULL,
    [duration_seconds] DECIMAL (18, 3) NULL,
    [error_code]       VARCHAR (100)   NULL,
    [error_message]    VARCHAR (8000)  NULL,
    [collected_at]     DATETIME2 (6)   NULL
);


GO