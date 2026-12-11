CREATE TABLE [dbo].[fact_sales] (
    [invoice_no]       VARCHAR (MAX)   NULL,
    [customer_id]      BIGINT          NULL,
    [stock_code]       VARCHAR (MAX)   NULL,
    [invoice_date]     DATE            NULL,
    [country]          VARCHAR (MAX)   NULL,
    [invoice_ts]       DATETIME2 (6)   NULL,
    [quantity]         INT             NULL,
    [unit_price]       DECIMAL (18, 4) NULL,
    [line_amount_gbp]  DECIMAL (28, 4) NULL,
    [transaction_type] VARCHAR (MAX)   NULL
);


GO