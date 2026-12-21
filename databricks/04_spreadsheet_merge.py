# Databricks notebook source
# MAGIC %md
# MAGIC # Spreadsheet updates merged with practice SQL data
# MAGIC
# MAGIC This notebook mirrors a weekly operations update:
# MAGIC
# MAGIC 1. Read a legacy spreadsheet with Python.
# MAGIC 2. Clean the messy values in PySpark.
# MAGIC 3. Read the synthetic milestone export, or optionally a Postgres table.
# MAGIC 4. Keep the latest spreadsheet row per project and merge it onto the SQL rows.
# MAGIC 5. Write a gold Delta table for Power BI.
# MAGIC
# MAGIC Credentials are never stored in this notebook. The optional JDBC password comes from a widget or from the `PRACTICE_PG_PASSWORD` environment variable.

# COMMAND ----------

# MAGIC %pip install openpyxl

# COMMAND ----------

dbutils.widgets.text("catalog", "workspace")
dbutils.widgets.text("gold_schema", "wireless_gold")
dbutils.widgets.text("parquet_path", "/Volumes/workspace/default/practice/parquet/fact_site_milestones.parquet")
dbutils.widgets.text("spreadsheet_path", "/Volumes/workspace/default/practice/legacy/weekly_milestone_updates.xlsx")
dbutils.widgets.dropdown("source_mode", "parquet", ["parquet", "jdbc"])
dbutils.widgets.text("jdbc_url", "")
dbutils.widgets.text("jdbc_user", "")
dbutils.widgets.text("jdbc_password", "")

catalog = dbutils.widgets.get("catalog")
gold_schema = dbutils.widgets.get("gold_schema")
parquet_path = dbutils.widgets.get("parquet_path")
spreadsheet_path = dbutils.widgets.get("spreadsheet_path")
source_mode = dbutils.widgets.get("source_mode")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Read the spreadsheet
# MAGIC
# MAGIC pandas is the reliable Excel reader on serverless compute. The same file can also be read with Spark if an Excel connector is installed:
# MAGIC
# MAGIC ```python
# MAGIC spark.read.format("excel").option("header", "true").option("inferSchema", "false").load(spreadsheet_path)
# MAGIC ```
# MAGIC
# MAGIC Serverless compute does not support cluster-scoped Maven libraries, so this notebook uses pandas and then converts to Spark.

# COMMAND ----------

import os
import pandas as pd
from pyspark.sql import functions as F
from pyspark.sql.window import Window

pdf = pd.read_excel(spreadsheet_path, sheet_name="milestone_updates", dtype=str)
pdf = pdf.fillna("")
raw_updates = spark.createDataFrame(pdf)
print(f"spreadsheet rows: {raw_updates.count()}")
display(raw_updates.limit(10))

# COMMAND ----------

# MAGIC %md
# MAGIC ## Clean and keep the latest update per project

# COMMAND ----------

def parse_mixed_date(column):
    trimmed = F.trim(column)
    return F.coalesce(
        F.to_date(trimmed, "yyyy-MM-dd"),
        F.to_date(trimmed, "MM/dd/yyyy"),
        F.to_date(trimmed, "dd-MMM-yyyy"),
    )

cleaned = (
    raw_updates
    .select(
        F.trim(F.col("project_id")).alias("project_id"),
        parse_mixed_date(F.col("update_ts")).alias("update_date"),
        F.when(F.lower(F.trim(F.col("sla_status"))) == "sla breach", F.lit("SLA Breach"))
        .when(F.lower(F.trim(F.col("sla_status"))) == "on track", F.lit("On Track"))
        .when(F.lower(F.trim(F.col("sla_status"))) == "in progress", F.lit("In Progress"))
        .otherwise(F.trim(F.col("sla_status")))
        .alias("spreadsheet_sla_status"),
        parse_mixed_date(F.col("on_air_date")).alias("spreadsheet_on_air_date"),
        F.when(F.trim(F.col("actual_cycle_days")) == "", None)
        .otherwise(F.trim(F.col("actual_cycle_days")).cast("double").cast("int"))
        .alias("spreadsheet_actual_cycle_days"),
        F.when(F.trim(F.col("delay_reason_category")) == "", None)
        .otherwise(F.trim(F.col("delay_reason_category")))
        .alias("spreadsheet_delay_reason"),
        F.trim(F.col("spreadsheet_note")).alias("spreadsheet_note"),
    )
    .filter(F.col("project_id") != "")
    .dropDuplicates()
)

latest_window = Window.partitionBy("project_id").orderBy(F.col("update_date").desc_nulls_last())
latest_updates = (
    cleaned
    .withColumn("update_rank", F.row_number().over(latest_window))
    .filter(F.col("update_rank") == 1)
    .drop("update_rank")
)
print(f"cleaned spreadsheet rows: {cleaned.count()}")
print(f"latest updates: {latest_updates.count()}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Read the synthetic SQL data
# MAGIC
# MAGIC The default path reads the Parquet export. JDBC is optional and only works when the Postgres host is reachable from the workspace. Free Edition restricts outbound internet, so use Parquet there unless the database is reachable.

# COMMAND ----------

if source_mode == "jdbc":
    jdbc_url = dbutils.widgets.get("jdbc_url") or os.environ.get("PRACTICE_PG_JDBC_URL", "")
    jdbc_user = dbutils.widgets.get("jdbc_user") or os.environ.get("PRACTICE_PG_USER", "")
    jdbc_password = dbutils.widgets.get("jdbc_password") or os.environ.get("PRACTICE_PG_PASSWORD", "")
    if not jdbc_url or not jdbc_user or not jdbc_password:
        raise ValueError("JDBC mode needs jdbc_url, jdbc_user, and a password from the widget or PRACTICE_PG_PASSWORD.")
    sql_milestones = (
        spark.read.format("jdbc")
        .option("url", jdbc_url)
        .option("dbtable", "fact_site_milestones")
        .option("user", jdbc_user)
        .option("password", jdbc_password)
        .option("driver", "org.postgresql.Driver")
        .load()
    )
else:
    sql_milestones = spark.read.parquet(parquet_path)

print(f"sql milestone rows: {sql_milestones.count()}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Merge spreadsheet updates onto the SQL rows
# MAGIC
# MAGIC This is an upsert-style merge: SQL rows stay, and a matching spreadsheet update replaces status, on-air date, cycle days, and delay reason.

# COMMAND ----------

merged = (
    sql_milestones.alias("sql")
    .join(latest_updates.alias("sheet"), on="project_id", how="left")
    .select(
        F.col("sql.project_id"),
        F.col("sql.site_id"),
        F.col("sql.gc_vendor_id"),
        F.col("sql.project_scope"),
        F.col("sql.ntp_date"),
        F.col("sql.planned_cycle_days"),
        F.coalesce(F.col("sheet.spreadsheet_actual_cycle_days"), F.col("sql.actual_cycle_days")).alias("actual_cycle_days"),
        F.coalesce(F.col("sheet.spreadsheet_on_air_date"), F.col("sql.on_air_date")).alias("on_air_date"),
        F.coalesce(F.col("sheet.spreadsheet_sla_status"), F.col("sql.sla_status")).alias("sla_status"),
        F.coalesce(F.col("sheet.spreadsheet_delay_reason"), F.col("sql.delay_reason_category")).alias("delay_reason_category"),
        F.col("sheet.update_date").alias("spreadsheet_update_date"),
        F.when(F.col("sheet.project_id").isNotNull(), F.lit("spreadsheet")).otherwise(F.lit("sql")).alias("status_source"),
        F.col("sql.record_class"),
    )
    .withColumn(
        "schedule_variance_days",
        F.col("actual_cycle_days") - F.col("planned_cycle_days"),
    )
    .withColumn(
        "derived_status",
        F.when(F.col("actual_cycle_days").isNull(), F.lit("In Progress"))
        .when(F.col("schedule_variance_days") > 0, F.lit("SLA Breach"))
        .otherwise(F.lit("On Track")),
    )
)

print(f"merged rows: {merged.count()}")
display(merged.groupBy("status_source", "derived_status").count().orderBy("status_source", "derived_status"))

# COMMAND ----------

spark.sql(f"CREATE SCHEMA IF NOT EXISTS {catalog}.{gold_schema}")
target = f"{catalog}.{gold_schema}.milestone_updates_merged"
(
    merged.write.format("delta")
    .mode("overwrite")
    .option("overwriteSchema", "true")
    .saveAsTable(target)
)
print(f"wrote {spark.table(target).count()} rows to {target}")
display(spark.table(target).limit(20))

# COMMAND ----------

# MAGIC %md
# MAGIC ## Power BI
# MAGIC
# MAGIC In Power BI Desktop, choose Get data, then Databricks. Enter the SQL warehouse server hostname and HTTP path from the warehouse connection details. Sign in with OAuth. Select this gold table. Do not paste a token into this notebook or into source control.
