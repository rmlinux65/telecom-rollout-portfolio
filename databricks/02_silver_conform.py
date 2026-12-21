# Databricks notebook source
# MAGIC %md
# MAGIC # Silver conform
# MAGIC Cast bronze tables into typed silver Delta tables. Public and synthetic flags are preserved.

# COMMAND ----------

dbutils.widgets.text("catalog", "wireless")
catalog = dbutils.widgets.get("catalog")

spark.sql(f"CREATE SCHEMA IF NOT EXISTS {catalog}.wireless_silver")

# COMMAND ----------

from pyspark.sql import functions as F

bronze = f"{catalog}.wireless_bronze"
silver = f"{catalog}.wireless_silver"

date_cols = {
    "dim_date": ["full_date", "month_start_date"],
    "dim_asr_structure": ["date_constructed"],
    "fact_site_milestones": ["ntp_date", "cx_start_date", "on_air_date", "closeout_approved_date"],
    "fact_vendor_costs": ["invoice_date"],
    "fact_sector_performance_weekly": ["week_start_date"],
    "fact_market_usage_monthly": ["month_start_date"],
}

timestamp_cols = {
    "fact_noc_ticket": ["opened_at", "closed_at"],
    "fact_site_outage": ["started_at", "ended_at"],
}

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

for table in tables:
    df = spark.table(f"{bronze}.{table}").drop("ingest_ts", "source_file")
    for col in date_cols.get(table, []):
        df = df.withColumn(col, F.to_date(col))
    for col in timestamp_cols.get(table, []):
        df = df.withColumn(col, F.to_timestamp(col))
    if "county_fips" in df.columns:
        df = df.withColumn("county_fips", F.lpad(F.col("county_fips").cast("string"), 5, "0"))
    (
        df.write.format("delta")
        .mode("overwrite")
        .option("overwriteSchema", "true")
        .saveAsTable(f"{silver}.{table}")
    )
    print(f"silver {table}: {df.count()} rows")
