CREATE   PROCEDURE dbo.usp_Log_Data_Quality
    @pipeline_run_id VARCHAR(64) = NULL
AS
BEGIN
    SET NOCOUNT ON;

    INSERT INTO dbo.audit_data_quality
    (
        audit_timestamp,
        silver_checked_at,
        pipeline_run_id,
        source_rows,
        duplicate_rows,
        accepted_rows,
        rejected_rows,
        silver_rows,
        gold_rows,
        silver_amount_gbp,
        gold_amount_gbp,
        acceptance_rate,
        quality_status
    )
    SELECT
        CAST(SYSUTCDATETIME() AS DATETIME2(6)),
        CAST(q.checked_at AS DATETIME2(6)),
        @pipeline_run_id,
        q.source_rows,
        q.duplicate_rows,
        q.accepted_rows,
        q.rejected_rows,
        s.total_rows,
        g.total_rows,
        s.total_amount,
        g.total_amount,

        CAST(
            100.0 * q.accepted_rows /
            NULLIF(q.source_rows, 0)
            AS DECIMAL(12,6)
        ),

        CASE
            WHEN q.source_rows > 0
             AND q.source_rows =
                 q.accepted_rows +
                 q.duplicate_rows +
                 q.rejected_rows
             AND q.accepted_rows = s.total_rows
             AND s.total_rows = g.total_rows
             AND s.total_amount = g.total_amount
            THEN 'PASSED'
            ELSE 'FAILED'
        END

    FROM LH_Silver.dbo.retail_quality_metrics AS q

    CROSS JOIN (
        SELECT
            COUNT_BIG(*) AS total_rows,
            SUM(line_amount_gbp) AS total_amount
        FROM LH_Silver.dbo.retail_transactions
    ) AS s

    CROSS JOIN (
        SELECT
            COUNT_BIG(*) AS total_rows,
            SUM(line_amount_gbp) AS total_amount
        FROM dbo.fact_sales
    ) AS g

    WHERE NOT EXISTS (
        SELECT 1
        FROM dbo.audit_data_quality AS a
        WHERE
            (
                @pipeline_run_id IS NOT NULL
                AND a.pipeline_run_id = @pipeline_run_id
            )
            OR
            (
                @pipeline_run_id IS NULL
                AND a.pipeline_run_id IS NULL
                AND a.silver_checked_at =
                    CAST(q.checked_at AS DATETIME2(6))
            )
    );
END;

GO