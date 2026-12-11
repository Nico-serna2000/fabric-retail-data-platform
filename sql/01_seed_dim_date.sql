-- Reconstructed setup helper (not part of the original Warehouse export).
-- Run after Silver is populated and before the first Gold refresh.
-- Creates one date row for each date present in the historical source.
-- Execute only while no pipeline run is active.
INSERT INTO dbo.dim_date (invoice_date, [year], [month], [day], [quarter], month_name)
SELECT d.invoice_date,
       DATEPART(year, d.invoice_date),
       DATEPART(month, d.invoice_date),
       DATEPART(day, d.invoice_date),
       DATEPART(quarter, d.invoice_date),
       DATENAME(month, d.invoice_date)
FROM (SELECT DISTINCT invoice_date FROM LH_Silver.dbo.retail_transactions
      WHERE invoice_date IS NOT NULL) AS d
WHERE NOT EXISTS (SELECT 1 FROM dbo.dim_date AS existing
                  WHERE existing.invoice_date = d.invoice_date);
