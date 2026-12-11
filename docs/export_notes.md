# Deployed Fabric exports (sanitized)

These files are derived from the exported working Fabric items and Warehouse SQL project. They are provided for code review and manual reconstruction, not as a tested one-command deployment.

| Path | Contents |
|---|---|
| `notebooks/` | Both deployed PySpark notebooks, including the default lakehouse configuration cells. Execution outputs, cached widget data, account/session metadata and resource attachments were removed. Attach the appropriate lakehouse before running. |
| `pipelines/PL_Retail_EndToEnd/` | Six-activity pipeline definition, with the original dependencies, scripts and retry/wait settings. |
| `semantic_model/SM_Retail_Analytics/` | TMDL model, seven tables, four relationships, 21 DAX measures and Direct Lake partitions. Model-local UUIDs were regenerated and source connection identifiers replaced. |
| `sql/warehouse/` | Exported SQL project, seven table definitions and two stored procedures. |
| `sql/01_seed_dim_date.sql` | Added reconstruction helper; not part of the original export. Inserts distinct source dates only, not a continuous calendar. |

## Resource bindings

Replace placeholders in a local copy before deployment, never in the public repository:

- `<WORKSPACE_ID>`: target Fabric workspace ID.
- `<BRONZE_NOTEBOOK_ID>` / `<SILVER_NOTEBOOK_ID>`: imported notebook item IDs.
- `<SILVER_SQL_ENDPOINT_ID>`: SQL analytics endpoint of the Silver lakehouse.
- `<SQL_ENDPOINT_CONNECTION_ID>`: connection for the refresh activity.
- `<GOLD_WAREHOUSE_ID>`: target Warehouse item ID.
- `<GOLD_SQL_HOSTNAME>`: target Warehouse SQL connection hostname (without credentials).

The TMDL expression must be rebound to the target workspace and Warehouse. Use the Fabric UI to configure connections/permissions and attach lakehouses. Original `.platform` descriptors were excluded to avoid reusing item identity. No credentials are required in these source files.

## Reconstruction order

1. Set up the Bronze/Silver lakehouses and Gold warehouse in the same Fabric workspace. Upload the UCI CSV and execute the two notebooks in order.
2. Create the seven Warehouse tables using the exported DDL. Create both stored procedures. The export contains schema and procedure definitions, not table contents. Populate `dim_date` before running `usp_Refresh_Gold`; the added seed helper is one possible approach. If a continuous calendar is required, use a calendar dimension instead.
3. Run the Gold refresh and audit, then validate counts and signed amounts. Configure and run the six-activity pipeline after replacing resource bindings. The original deployed audit activity has zero retries; Silver has three retries separated by 120 seconds and follows a 60-second wait.
4. Rebuild/rebind the Direct Lake semantic model, preserve the four commercial relationships, and check the DAX measures. The V9 report generator still requires a working source PBIR report connected to the semantic model; the exported ZIPs did not contain that source report definition.
5. Synchronize execution history using the Python script with interactive Entra ID authentication. See [setup notes](setup.md).

The sanitized definitions and the added date helper have not been redeployed against another Fabric tenant. The original deployed project was executed successfully, as documented in the screenshots. A post-refresh audit failure marks the pipeline as failed, but does not roll back an already committed Gold refresh.
