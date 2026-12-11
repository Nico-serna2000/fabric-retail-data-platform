CREATE TABLE [dbo].[audit_data_quality] (
    [audit_timestamp]   DATETIME2 (6)   NOT NULL,
    [silver_checked_at] DATETIME2 (6)   NOT NULL,
    [pipeline_run_id]   VARCHAR (64)    NULL,
    [source_rows]       BIGINT          NOT NULL,
    [duplicate_rows]    BIGINT          NOT NULL,
    [accepted_rows]     BIGINT          NOT NULL,
    [rejected_rows]     BIGINT          NOT NULL,
    [silver_rows]       BIGINT          NOT NULL,
    [gold_rows]         BIGINT          NOT NULL,
    [silver_amount_gbp] DECIMAL (38, 4) NULL,
    [gold_amount_gbp]   DECIMAL (38, 4) NULL,
    [acceptance_rate]   DECIMAL (12, 6) NULL,
    [quality_status]    VARCHAR (20)    NULL
);


GO