# Databricks practice path

The Postgres build exports CSV and Parquet files. The notebooks in `databricks/` load those files into Delta tables. This page also covers a weekly spreadsheet merge for a brand-new Databricks Free Edition workspace.

Nothing here creates a Databricks account. The owner does the workspace steps below.

## Free Edition notes

These points come from the Databricks Free Edition documentation updated in November 2026:

- Compute is serverless only. Custom clusters are not available.
- A workspace has one SQL warehouse, limited to `2X-Small`.
- Unity Catalog is enabled by default. Use the workspace catalog and a schema you can write to. The default schema is available to Free Edition users.
- Upload files in the workspace UI. Free Edition restricts outbound internet, so a notebook should not download the practice files, and JDBC to a private or unreachable Postgres host will fail.
- Install Python packages with notebook-scoped `%pip`. Cluster libraries are not available on serverless compute.
- Free Edition is for non-commercial use and has a daily compute quota.

## First-time setup

1. Sign in to the Databricks Free Edition workspace.
2. Open Catalog. Note the workspace catalog name. The examples below use `workspace`. If Catalog Explorer shows a different catalog name, use that name in the widgets.
3. Create a volume for the practice files:
   - Catalog: the workspace catalog
   - Schema: `default`
   - Volume name: `practice`
4. Upload these files from this repository into that volume:
   - `exports/parquet/fact_site_milestones.parquet` into a `parquet` folder
   - `data/legacy/weekly_milestone_updates.xlsx` into a `legacy` folder
   - `data/legacy/weekly_milestone_updates.csv` is optional; the notebook reads the workbook
5. Import `databricks/04_spreadsheet_merge.py` as a notebook. Python is the supported language on Free Edition.
6. Attach the notebook to serverless compute.
7. Set the widgets:
   - `catalog`: the workspace catalog name
   - `gold_schema`: `wireless_gold`
   - `parquet_path`: `/Volumes/<catalog>/default/practice/parquet/fact_site_milestones.parquet`
   - `spreadsheet_path`: `/Volumes/<catalog>/default/practice/legacy/weekly_milestone_updates.xlsx`
   - `source_mode`: `parquet`
8. Run the notebook from top to bottom. The first code cell installs `openpyxl`.
9. Verify the result:

```sql
SELECT status_source, derived_status, COUNT(*) AS rows
FROM workspace.wireless_gold.milestone_updates_merged
GROUP BY status_source, derived_status
ORDER BY status_source, derived_status;
```

The merged table should have one row per SQL project. Projects with a spreadsheet update should show `status_source = spreadsheet`.

## Optional JDBC read

Leave `source_mode` on `parquet` for Free Edition. If a reachable Postgres database is available, set `source_mode` to `jdbc` and provide the URL and user in the widgets. Put the password in the `jdbc_password` widget for that session, or set `PRACTICE_PG_PASSWORD` in the compute environment. Do not save the password in the notebook or in git.

## Other notebooks

The bronze, silver, and gold notebooks remain available:

- `databricks/01_bronze_load.py`
- `databricks/02_silver_conform.py`
- `databricks/03_gold_marts.py`

Upload `exports/parquet/` and set `landing_path` to the volume folder that contains those files.

## Power BI

1. In Databricks, open SQL Warehouses and start the warehouse.
2. Open the warehouse Connection details and copy the server hostname and HTTP path.
3. In Power BI Desktop, choose Get data, search for Databricks, and connect.
4. Enter the server hostname and HTTP path.
5. Choose Import for a practice model.
6. Sign in with OAuth. Do not paste a token into the repository.
7. Select `milestone_updates_merged` from the gold schema and load it.

Partner Connect can download a Power BI connection file when that tile is available in the workspace. The manual Databricks connector works the same way and does not require a stored secret in this repo.

## Local check

```bash
python scripts/generate_legacy_spreadsheet.py
python scripts/run_spreadsheet_merge_local.py
```

The local script uses open-source Spark and Delta. It does not connect to Databricks.
