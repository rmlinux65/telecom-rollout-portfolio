# Databricks practice path

The Postgres build exports CSV and Parquet files. The notebooks in `databricks/` load those files into a bronze / silver / gold layout. They are written for a Databricks workspace with Unity Catalog or a Hive metastore. They do not create a workspace and they do not need the Postgres password.

## Setup

1. Run `python scripts/build_telecom_portfolio_db.py` so `exports/parquet/` exists.
2. Upload `exports/parquet/` to a volume or DBFS path, for example `/Volumes/wireless/practice/landing/parquet`.
3. Import the three notebooks:
   - `databricks/01_bronze_load.py`
   - `databricks/02_silver_conform.py`
   - `databricks/03_gold_marts.py`
4. Set the `landing_path` and `catalog` widgets, then run bronze, silver, and gold in order.

## Layout

| Layer | Schema | Contents |
| --- | --- | --- |
| Bronze | `wireless_bronze` | Raw Parquet tables, plus `ingest_ts` and `source_file` |
| Silver | `wireless_silver` | Typed dimensions and facts, with public versus synthetic flags preserved |
| Gold | `wireless_gold` | Rollout SLA, vendor cost, site performance, and county usage marts |

Gold tables are the ones to query while practicing Spark SQL, window functions, and joins. The same questions are in `sql/practice_queries.sql` for Postgres.
