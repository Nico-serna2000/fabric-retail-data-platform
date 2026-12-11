# Retail Data Platform | Microsoft Fabric

**End-to-end data engineering portfolio project** · Nicolás Serna Prieto

A cloud-based batch analytics platform that transforms historical retail transactions into a validated SQL data warehouse and interactive Power BI reports. Built with Microsoft Fabric, from raw ingestion to operational monitoring.

**Microsoft Fabric · PySpark · Delta Lake · T-SQL · Python · REST API · Direct Lake · Power BI**

## Project at a glance

| 541,909 | 99.03% | 0 | £9.75M |
| :---: | :---: | :---: | :---: |
| Source transaction lines | Accepted records | Silver–Gold row difference | Net transaction value |

![Business overview — Power BI](screenshots/business_overview.png)

*Interactive commercial report with date, market and customer-type filters. Historical UCI Online Retail data, December 2010–December 2011.*

[Architecture](#architecture) · [Engineering implementation](#engineering-implementation) · [Observability](#observability) · [Repository and setup](#repository-and-setup)

## Architecture

```mermaid
flowchart TD
    A["UCI Online Retail CSV"] --> B["BRONZE · OneLake / Delta"]
    B --> C["SILVER · PySpark / Delta"]
    C --> D["GOLD · Fabric Warehouse / T-SQL"]
    D --> E["Direct Lake semantic model"]
    E --> F["Power BI · 3 report pages"]
    C --> Q["Quality metrics and quarantine"]
    Q --> G["SQL audit and reconciliation"]
    D --> G
    H["Fabric pipeline REST API"] --> I["Python / Entra ID / ODBC"]
    I --> J["Run history audit"]
    G --> E
    J --> E
```

| Layer | Implementation |
|---|---|
| Bronze | Raw CSV ingestion, schema and row-count validation, Delta storage |
| Silver | PySpark transformations, type casting, deduplication, data quality and quarantine |
| Gold | T-SQL warehouse, dimensional model, transactional full refresh |
| Serving | Direct Lake semantic model, DAX measures, interactive Power BI |
| Operations | Fabric Data Factory, Python REST API integration, SQL audit history |

![Data platform architecture and validation](screenshots/data_platform.png)

## Engineering implementation

### 1. Ingestion and data quality — PySpark

Raw source values are preserved in Bronze. Silver validates required fields, standardizes types, handles anonymous customers, classifies transactions and separates invalid records.

| Quality check | Verified result |
|---|---:|
| Source transaction lines | 541,909 |
| Accepted lines | 536,639 |
| Exact duplicates removed | 5,268 |
| Quarantined rows | 2 |
| Acceptance rate | 99.03% |
| Silver–Gold row difference | 0 |

![Silver notebook validation results](screenshots/silver_data_quality.png)

[Bronze notebook](notebooks/NB_01_Bronze_Ingestion.ipynb) · [Silver notebook](notebooks/NB_02_Silver_Transformation.ipynb)

Exact-match deduplication is an explicit assumption because the source has no line-level identifier. The acceptance rate measures accepted source rows, not a guarantee of absolute data accuracy.

### 2. SQL Warehouse and semantic modeling

The Gold layer uses a star schema: one transaction-line fact table and four dimensions (customer, product, date and country). A transactional stored procedure refreshes the warehouse and reconciles row counts and signed monetary amounts.

The Direct Lake model retains four one-to-many commercial relationships, plus two independent operational audit tables.

![Direct Lake semantic model and star schema](screenshots/semantic_model.png)

### 3. Pipeline orchestration and automation

The six-activity Fabric pipeline runs sequentially using success dependencies:

`Bronze ingestion → Spark resource wait → Silver transformation → SQL endpoint refresh → Gold refresh → Quality audit`

![Fabric Data Factory pipeline orchestration](screenshots/pipeline_orchestration.png)

- A post-refresh quality gate records reconciliation results with the pipeline run ID and marks the run as failed if validation does not pass.
- Python starts and monitors runs using the Fabric REST API.
- Execution history is synchronized into SQL through ODBC using Microsoft Entra ID browser authentication, without storing credentials in the scripts.

[Pipeline launcher](automation/run_pipeline.py) · [History synchronizer](automation/sync_pipeline_history_v2.py) · [Audit SQL](sql/audit_tables.sql)

## Observability

![Power BI platform observability](screenshots/observability.webp)

The operational report uses persisted audit tables rather than manually entered KPIs. It displays run outcomes, execution durations, the latest data-quality audit and the latest history synchronization time.

**Verified execution history:** four runs, three completed and one failed. A Spark capacity error (HTTP 430) was diagnosed and mitigated by adding a resource wait before Silver processing. Subsequent runs completed successfully. History synchronization was verified with four unique run IDs and zero duplicates.

The displayed 75% success rate is a small historical sample, not a production reliability SLA. Audit data is captured during pipeline runs; execution history updates when the Python synchronization is invoked.

## Business results

| Metric | Verified result |
|---|---:|
| Net transaction value | £9,748,131.0740 |
| Sales orders | 20,726 |
| Identified customers | 4,372 |
| Markets | 38 |

Net transaction value is a signed sum of transaction lines, not audited revenue. December 2011 is a partial month.

## Repository and setup

| Directory | Contents |
|---|---|
| [notebooks/](notebooks/) | Bronze and Silver PySpark notebook templates |
| [sql/](sql/) | Audit tables and validation queries |
| [automation/](automation/) | Python pipeline launcher and REST API history synchronization |
| [powerbi/](powerbi/) | Programmatic V9 report generator |
| [docs/](docs/) | Setup and deployment notes |
| [screenshots/](screenshots/) | Implementation and report evidence |

See [setup and reproducibility notes](docs/setup.md) for workspace requirements, dependencies, execution instructions and remaining exports.

**Scope and limitations:** historical full-refresh batch processing, interactive authentication, no concurrent refresh/sync guarantee, and no unattended monitoring service. The quality gate runs after Gold refresh and does not undo an already committed update. The repository is a portfolio snapshot; exact deployed Gold SQL, pipeline and semantic model exports are still required for complete reproduction.

## Data source

[UCI Online Retail dataset](https://archive.ics.uci.edu/dataset/352/online+retail). Download the dataset from the original source rather than committing a local copy. Private API payloads, local configuration and execution logs are excluded from the intended repository contents.
