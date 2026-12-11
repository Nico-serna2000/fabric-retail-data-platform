# Retail Data Platform | Microsoft Fabric

An end-to-end data engineering portfolio project that transforms historical retail transactions into a validated analytical warehouse and interactive Power BI reports, with operational monitoring and data quality controls.

## Results

| Metric | Verified project result |
|---|---:|
| Source transaction lines | 541,909 |
| Accepted lines | 536,639 |
| Exact duplicates removed | 5,268 |
| Quarantined rows | 2 |
| Accepted / source | 99.03% |
| Silver–Gold row difference | 0 |
| Net transaction value | £9,748,131.0740 |
| Sales orders | 20,726 |
| Identified customers | 4,372 |

These are results from the historical dataset, not live business metrics. Net transaction value is a signed sum of transaction lines, not audited revenue. Exact-match deduplication is a documented assumption because the source has no line-level identifier.

## Architecture

```mermaid
flowchart LR
    A[UCI Online Retail CSV] --> B[Bronze: OneLake / Delta]
    B --> C[Silver: PySpark validation]
    C --> D[Gold: Fabric Warehouse / T-SQL]
    D --> E[Direct Lake semantic model]
    E --> F[Power BI: business and platform insights]
    C --> Q[Quality metrics / quarantine]
    Q --> G[SQL audit + reconciliation]
    D --> G
    H[Fabric pipeline REST API] --> I[Python + Entra ID + ODBC]
    I --> J[Run history audit]
    G --> E
    J --> E
```

**Stack:** Microsoft Fabric, OneLake, PySpark, Delta Lake, T-SQL, Data Factory, Python, REST API, ODBC, Microsoft Entra ID, Direct Lake, DAX and Power BI.

## Engineering highlights

- Bronze preserves raw data and verifies schema and row counts.
- Silver standardizes types, handles anonymous customers, classifies transactions and quarantines invalid rows.
- Gold uses a fact table and four dimensions, with a controlled full refresh and reconciliation.
- The six-activity pipeline includes a capacity wait and a post-refresh quality gate.
- Python collects execution metadata through the Fabric REST API and upserts history into the Warehouse through ODBC. The observed four-run history contained three completed runs, one capacity-related failure and no duplicate run IDs after synchronization.
- A three-page Power BI report covers business performance, architecture and operational observability.

## Observability

![Power BI observability dashboard](screenshots/observability.webp)

The screenshot is a verified historical snapshot. Audit data is captured during pipeline runs; execution history updates when the Python synchronization is invoked. Browser sign-in is interactive, so this is not an unattended monitoring service. The quality gate runs after Gold refresh and does not undo an already committed update.

## Repository

| Folder | Contents |
|---|---|
| `notebooks/` | Original Bronze and Silver notebook templates |
| `automation/` | Pipeline launcher and run-history synchronizer |
| `sql/` | Audit table definitions and validation queries |
| `powerbi/` | V9 PBIR report generator |
| `docs/` | Setup and deployment notes |
| `screenshots/` | Verified report evidence |

See [setup notes](docs/setup.md) for requirements and remaining deployment exports. This repository is a portfolio snapshot, not yet a one-command deployment package.

## Data source

[UCI Online Retail dataset](https://archive.ics.uci.edu/dataset/352/online+retail). Transactions cover December 2010 to December 2011; the final month is partial. Download the source from UCI rather than committing a local copy. No credentials, private API payloads or raw execution logs are included.
