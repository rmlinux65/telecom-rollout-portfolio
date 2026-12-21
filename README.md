# Synthetic wireless infrastructure practice database

This repository builds a SQL practice database for wireless network operations and rollout analysis. It is meant for SQL, Power BI, and Databricks practice.

The owner preparing with this platform is Highway (George Mills). The data is a fictional carrier footprint in Texas, Oklahoma, Louisiana, and Arkansas. It is not a copy of any carrier's internal systems.

## What is public and what is synthetic

Public records:

- FAA Digital Obstacle File tower-like structures
- FCC Antenna Structure Registration structures and coordinates
- Census county geography and 2024 population estimates

Synthetic records, labeled with `record_class = 'synthetic'` and `SYN-` identifiers:

- vendors, sites, sectors, technologies, and ticket types
- rollout milestones and vendor costs
- weekly sector KPIs
- monthly county usage aggregates
- NOC tickets and outages

There are no customer records. FCC ASR contact names, phones, emails, and street addresses are not loaded.

FCC Broadband Data Collection and Form 477 county downloads returned HTTP 403 in the build environment, so market speed fields are a labeled synthetic overlay on top of Census counties. Details are in [docs/DATA_SOURCES.md](docs/DATA_SOURCES.md).

## Schema

The model keeps the original rollout tables and views, and adds geography, ASR structures, sites, sectors, performance, usage, tickets, and outages.

See [docs/SCHEMA.md](docs/SCHEMA.md). After a load, `meta_table_source` lists the source of every table.

Original views retained:

- `vw_executive_rollout_summary`
- `vw_vendor_sla_and_crane_variance`

## Build locally

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Local Postgres example
createdb telecom_portfolio   # or use an existing local database
export PORTFOLIO_DB_URL=postgresql+psycopg2://portfolio:portfolio_local@localhost:5432/telecom_portfolio
python scripts/build_telecom_portfolio_db.py
python scripts/run_practice_queries.py
```

The loader downloads the public files when the network allows it, writes filtered extracts to `data/public/`, and falls back to those vendored extracts if a later download fails. If neither is available, it generates clearly labeled fallback rows and records `source_mode = synthetic_fallback` in `meta_load_run`.

Set `ALLOW_PUBLIC_DOWNLOAD=0` to rebuild from the vendored extracts only.

The default connection is local Postgres. The loader does not write to Neon unless you deliberately set `PORTFOLIO_DB_URL` to a database you control.

## Query practice

Example joins, CTEs, window functions, and time trends are in [sql/practice_queries.sql](sql/practice_queries.sql).

```sql
SELECT source_mode, loaded_at, notes FROM meta_load_run;
SELECT table_name, record_class, source_name FROM meta_table_source ORDER BY table_name;
```

## Power BI

See [docs/POWER_BI.md](docs/POWER_BI.md).

- Live connection: PostgreSQL connector to a database you control
- Offline load: `exports/csv/` or `exports/parquet/`

## Databricks

See [docs/DATABRICKS.md](docs/DATABRICKS.md). The notebooks load the exported Parquet files into bronze, silver, and gold Delta tables. `databricks/04_spreadsheet_merge.py` reads the weekly spreadsheet in `data/legacy/`, merges it with the milestone export, and writes `milestone_updates_merged` for Power BI.

## Architecture

- Local Postgres holds the practice star schema, the project hierarchy, and the supply-chain facts.
- Public FAA, FCC ASR, and Census extracts feed the structure and geography dimensions.
- Synthetic operations, purchase orders, deliveries, receipts, inventory, and shipments feed the KPI views.
- Power BI can connect to Postgres or load `exports/csv` and `exports/parquet`.
- Databricks notebooks load those Parquet files into bronze, silver, and gold tables.
- The hosted Evidence dashboard reads the existing Neon views. This branch does not change that live database.
- `web/` is a separate static hierarchy browser. It is not part of the Cloudflare Evidence output directory `build`.

## Live dashboard

The Evidence dashboard is published at https://telecom-rollout-portfolio.pages.dev.

It reads Neon with the read-only role `portfolio_reader`. `sources/neon_telecom/connection.yaml` stores the host, database, and user only. The password must be supplied at build time as `EVIDENCE_SOURCE__neon_telecom__password`. Do not commit that password.

## Sample SQL for hiring managers

```sql
-- 1. Recursive project tree: project to region to market to site to purchase order to vendor.
WITH RECURSIVE tree AS (
    SELECT id, entity_type, external_code, name, 0 AS depth, external_code AS path
    FROM entities
    WHERE entity_type = 'project'
    UNION ALL
    SELECT child.id, child.entity_type, child.external_code, child.name,
           tree.depth + 1, tree.path || ' > ' || child.external_code
    FROM tree
    JOIN entity_links link ON link.parent_id = tree.id
    JOIN entities child ON child.id = link.child_id
)
SELECT depth, entity_type, external_code, name, path
FROM tree
ORDER BY path;
```

```sql
-- 2. Vendor OTIF and lead-time variance.
SELECT vendor_name, otif_pct, avg_lead_time_variance_days, purchase_orders
FROM kpi_vendor_scorecard
ORDER BY otif_pct DESC;
```

```sql
-- 3. Project purchase-order value against budget.
SELECT project_code, project_name, sites, purchase_orders, po_value_usd, budget_usd
FROM kpi_project_status
ORDER BY project_code;
```

KPI definitions are in [sql/kpi_queries.sql](sql/kpi_queries.sql). The hierarchy tree query is in [sql/hierarchy_tree.sql](sql/hierarchy_tree.sql).

## Evidence dashboard

`pages/index.md` reads `neon_telecom.vw_executive_rollout_summary` and `neon_telecom.vw_vendor_sla_and_crane_variance`. The page keeps the SLA calculation `1.0 * ...`, `fmt=pct1`, one line chart, and one data table.

## Hierarchy browser

After a local load:

```bash
python3 -m http.server 8080
```

Open `http://localhost:8080/web/`. The tree, grid, and entity page read `exports/web/hierarchy.json`.

## Credential note

`sources/neon_telecom/connection.yaml` previously contained a database password in plain text, and that value remains in git history. Rotate that database credential. This branch keeps the Neon host, database, and user, and leaves the password out of the file.

## Hosted services

Cloudflare Pages builds the Evidence site. This branch does not change Cloudflare settings or the live Neon database. The weekly GitHub workflow no longer writes to Neon. CI builds the practice database on a temporary Postgres service.
