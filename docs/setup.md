# Setup and reproducibility

This snapshot contains the notebook templates and Python scripts used in the project. The exact deployed Gold SQL, Fabric pipeline definition, current notebook attachments and semantic model definition still need to be exported from the original workspace for full reproducibility.

## Workspace

Use a Fabric-enabled workspace named `Retail Data Platform`, with `LH_Bronze`, `LH_Silver`, `WH_Gold`, `PL_Retail_EndToEnd` and `SM_Retail_Analytics`.

1. Download the UCI Online Retail Excel file, convert it to CSV with headers using pandas, and upload it as `Files/online_retail.csv` in Bronze.
2. Import both notebooks, attach their respective default Lakehouses, and run Bronze before Silver. The templates assume Fabric notebook utilities and an attached Lakehouse. Export the actual working versions to preserve any session configuration changes made during deployment.
3. Set up the Gold star schema (`fact_sales`, `dim_customer`, `dim_product`, `dim_date`, `dim_country`) and the transactional refresh procedure `dbo.usp_Refresh_Gold`. Export the actual SQL from the Warehouse to reproduce this step.
4. Create the audit tables with `sql/audit_tables.sql`. Export `dbo.usp_Log_Data_Quality` from the Warehouse as well.
5. The pipeline uses success dependencies: Bronze notebook → Spark resource wait → Silver notebook → SQL analytics endpoint refresh → Gold refresh → quality audit. The final activity passes `pipeline().RunId` to the SQL audit procedure and throws if the recorded quality status is not PASSED.
6. The semantic model contains the five business tables with four one-to-many relationships and two independent audit tables. The business and operational dates are separate. Export the actual DAX/model definition before attempting a full recreation.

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

Full-refresh historical batch processing, interactive authentication, no concurrent refresh/sync guarantee, and no automated failure-injection test suite. A real Spark capacity error was observed and a resource wait was added before the second notebook; this is a mitigation rather than a guarantee against future capacity errors.
