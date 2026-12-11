# Setup and reproducibility

This repository contains sanitized exports of the deployed Fabric notebooks, pipeline, Warehouse SQL project and Direct Lake semantic model, plus local Python automation and the V9 report generator. Follow this guide for manual reconstruction. See [export notes](export_notes.md) for all resource bindings and limitations. Do not deploy the placeholder definitions unchanged.

## Workspace

Use a Fabric-enabled workspace named `Retail Data Platform`, with `LH_Bronze`, `LH_Silver`, `WH_Gold`, `PL_Retail_EndToEnd` and `SM_Retail_Analytics`.

### 1. Ingest and transform

Download the [UCI Online Retail Excel file](https://archive.ics.uci.edu/dataset/352/online+retail). Convert to CSV with headers using pandas and openpyxl (install separately for dataset preparation):

```powershell
python -m pip install pandas openpyxl
python -c "import pandas as pd; pd.read_excel('Online Retail.xlsx').to_csv('online_retail.csv', index=False)"
```

Upload the CSV to `Files/online_retail.csv` in Bronze. Import the [Bronze](../notebooks/NB_01_Bronze_Ingestion.ipynb) and [Silver](../notebooks/NB_02_Silver_Transformation.ipynb) notebooks. Configure their respective default lakehouse attachments in Fabric and execute Bronze before Silver. Inspect the quality metrics and rejected rows.

### 2. Create and validate Gold

- Create the seven tables from [Warehouse DDL](../sql/warehouse/dbo/Tables/) in `WH_Gold`. The [SQL project](../sql/warehouse/WH_Gold.sqlproj) is also included for reference. Do not additionally execute `audit_tables.sql` if the audit tables are already created.
- Create [both stored procedures](../sql/warehouse/dbo/StoredProcedures/). The three-part references assume the Silver lakehouse is named `LH_Silver` and is in the same workspace.
- Populate `dim_date` before the first Gold refresh. The [date seed helper](../sql/01_seed_dim_date.sql) inserts distinct dates found in Silver, unlike the continuous calendar in the original implementation. Use a continuous calendar for equivalent date coverage.
- Run `EXEC dbo.usp_Refresh_Gold;` and `EXEC dbo.usp_Log_Data_Quality;` in Gold. Check the reconciliation results and [observability validation queries](../sql/validate_observability.sql). For the original historical source the expected Silver and Gold row counts are both 536,639 and the signed total is £9,748,131.0740.

### 3. Configure and run the pipeline

Use the [exported pipeline JSON](../pipelines/PL_Retail_EndToEnd/pipeline-content.json) and replace resource placeholders in a local copy as described in [export notes](export_notes.md). Configure connections and permissions in the Fabric UI. The six activities follow success dependencies: Bronze → 60-second Spark wait → Silver → SQL endpoint refresh → Gold refresh → quality audit. Silver has three retries at 120-second intervals. The final activity passes the pipeline run ID to the audit procedure and throws if no PASSED record exists.

Run once without concurrent refreshes. Validate the final audit status and pipeline history before continuing.

### 4. Configure the semantic model

Reconstruct or import and rebind the [TMDL definition](../semantic_model/SM_Retail_Analytics/) to the target Warehouse. Check seven tables, four business relationships and the DAX measures. The two audit tables are disconnected from the business dimensions. Reconfigure credentials and permissions in Fabric rather than committing them.

## Local automation (PowerShell)

Install Python, the Fabric CLI and Microsoft ODBC Driver 18 (for direct SQL writes). Install Python dependencies:

```powershell
python -m pip install -r requirements.txt
fab auth login
```

Launch and monitor a pipeline (only when no other run is active):

```powershell
python automation/run_pipeline.py --start
```

Collect history without writing to SQL:

```powershell
python automation/sync_pipeline_history_v2.py
```

To upsert history directly, provide the Warehouse SQL hostname and your Entra account:

```powershell
$server = Read-Host 'Warehouse SQL hostname'
$user = Read-Host 'Entra account'
python automation/sync_pipeline_history_v2.py --apply --server "$server" --user "$user"
```

This opens a browser for authentication. Run only one sync at a time; the audit table does not enforce uniqueness itself. Generated private SQL files and logs must remain local.

## Power BI

The V9 generator expects a working V8 PBIR report connected to the existing semantic model, including the observability measures. It creates a separate report rather than overwriting the source. It is not a standalone PBIX file.

```powershell
python powerbi/build_retail_report_v9.py --preview-only
```

The preview writes local report definitions. With the existing workspace/model and V8 report, run without `--preview-only` to deploy the V9 report. Do not publish generated private JSON definitions.

## Limitations

Full-refresh historical batch processing, interactive authentication, no concurrent refresh/sync guarantee, and no automated failure-injection test suite. Sanitized definitions have not been redeployed in a clean tenant. The original source V8 PBIR report definition is not included; V9 is not independently deployable from this repository alone. A real Spark capacity error was observed and a resource wait was added before the second notebook; this is a mitigation rather than a guarantee against future capacity errors.
