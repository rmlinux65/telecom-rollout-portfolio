# Databricks notebook source
# MAGIC %md
# MAGIC # Bronze load
# MAGIC Load exported Parquet files into bronze Delta tables.
# MAGIC Upload `exports/parquet` first, then set `landing_path`.

# COMMAND ----------

dbutils.widgets.text("landing_path", "/Volumes/wireless/practice/landing/parquet")
dbutils.widgets.text("catalog", "wireless")

landing_path = dbutils.widgets.get("landing_path")
catalog = dbutils.widgets.get("catalog")

spark.sql(f"CREATE CATALOG IF NOT EXISTS {catalog}")
spark.sql(f"CREATE SCHEMA IF NOT EXISTS {catalog}.wireless_bronze")

tables = [
    "dim_date",
    "dim_geography",
    "dim_tower_structure",
    "dim_asr_structure",
    "dim_market_coverage",
    "dim_vendor",
    "dim_technology",
    "dim_site",
    "dim_sector",
    "dim_ticket_type",
    "fact_site_milestones",
    "fact_vendor_costs",
    "fact_sector_performance_weekly",
    "fact_market_usage_monthly",
    "fact_noc_ticket",
    "fact_site_outage",
    "meta_table_source",
    "meta_load_run",
    "entities",
    "entity_links",
    "po_line_items",
    "deliveries",
    "receipts",
    "inventory_snapshots",
    "shipments",
    "kpi_otif",
    "kpi_fill_rate",
    "kpi_inventory_turns",
    "kpi_po_lead_time_variance",
    "kpi_project_status",
    "kpi_vendor_scorecard",
]

# COMMAND ----------

from pyspark.sql import functions as F

for table in tables:
    source = f"{landing_path}/{table}.parquet"
    df = (
        spark.read.parquet(source)
        .withColumn("ingest_ts", F.current_timestamp())
        .withColumn("source_file", F.lit(source))
    )
    (
        df.write.format("delta")
        .mode("overwrite")
        .option("overwriteSchema", "true")
        .saveAsTable(f"{catalog}.wireless_bronze.{table}")
    )
    print(f"bronze {table}: {df.count()} rows")
