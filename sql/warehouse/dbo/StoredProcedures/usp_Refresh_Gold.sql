CREATE   PROCEDURE dbo.usp_Refresh_Gold
AS
BEGIN
    SET NOCOUNT ON;

    BEGIN TRY
        BEGIN TRANSACTION;

        -- Validate source before refreshing
        DECLARE @source_rows BIGINT;
        DECLARE @gold_rows BIGINT;
        DECLARE @source_amount DECIMAL(38,4);
        DECLARE @gold_amount DECIMAL(38,4);

        SELECT
            @source_rows = COUNT_BIG(*),
            @source_amount = SUM(line_amount_gbp)
        FROM LH_Silver.dbo.retail_transactions;

        IF @source_rows = 0
            THROW 50001, 'Silver source is empty.', 1;

        -- Clear existing data without dropping tables
        DELETE FROM dbo.fact_sales;
        DELETE FROM dbo.dim_customer;
        DELETE FROM dbo.dim_product;
        DELETE FROM dbo.dim_country;

        -- Refresh customer dimension
        INSERT INTO dbo.dim_customer
            (customer_id, customer_type)
        SELECT DISTINCT
            COALESCE(customer_id, CAST(-1 AS BIGINT)),
            CASE
                WHEN customer_id IS NULL THEN 'Anonymous'
                ELSE 'Registered'
            END
        FROM LH_Silver.dbo.retail_transactions;

        -- Refresh product dimension
        ;WITH product_frequency AS (
            SELECT
                stock_code,
                description,
                COUNT_BIG(*) AS frequency
            FROM LH_Silver.dbo.retail_transactions
            GROUP BY stock_code, description
        ),
        ranked_products AS (
            SELECT *,
                ROW_NUMBER() OVER (
                    PARTITION BY stock_code
                    ORDER BY
                        CASE WHEN description IS NULL
                             THEN 1 ELSE 0 END,
                        frequency DESC,
                        description
                ) AS rn
            FROM product_frequency
        )
        INSERT INTO dbo.dim_product
            (stock_code, description)
        SELECT
            stock_code,
            COALESCE(description, 'Unknown product')
        FROM ranked_products
        WHERE rn = 1;

        -- Refresh country dimension
        INSERT INTO dbo.dim_country (country)
        SELECT DISTINCT country
        FROM LH_Silver.dbo.retail_transactions;

        -- Refresh fact table
        INSERT INTO dbo.fact_sales (
            invoice_no,
            customer_id,
            stock_code,
            invoice_date,
            country,
            invoice_ts,
            quantity,
            unit_price,
            line_amount_gbp,
            transaction_type
        )
        SELECT
            s.invoice_no,
            c.customer_id,
            p.stock_code,
            d.invoice_date,
            g.country,
            s.invoice_ts,
            s.quantity,
            s.unit_price,
            s.line_amount_gbp,
            s.transaction_type
        FROM LH_Silver.dbo.retail_transactions AS s
        INNER JOIN dbo.dim_customer AS c
            ON COALESCE(s.customer_id, -1) = c.customer_id
        INNER JOIN dbo.dim_product AS p
            ON s.stock_code = p.stock_code
        INNER JOIN dbo.dim_date AS d
            ON s.invoice_date = d.invoice_date
        INNER JOIN dbo.dim_country AS g
            ON s.country = g.country;

        -- Automated data reconciliation
        SELECT
            @gold_rows = COUNT_BIG(*),
            @gold_amount = SUM(line_amount_gbp)
        FROM dbo.fact_sales;

        IF @source_rows <> @gold_rows
            THROW 50002, 'Row count validation failed.', 1;

        IF @source_amount IS NULL
           OR @gold_amount IS NULL
           OR @source_amount <> @gold_amount
            THROW 50003, 'Amount reconciliation failed.', 1;

        COMMIT TRANSACTION;

        SELECT
            'GOLD SUCCESS' AS status,
            @source_rows AS source_rows,
            @gold_rows AS gold_rows,
            @gold_amount AS total_amount_gbp;

    END TRY
    BEGIN CATCH

        IF @@TRANCOUNT > 0
            ROLLBACK TRANSACTION;

        THROW;

    END CATCH;
END;

GO