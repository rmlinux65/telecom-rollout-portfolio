#!/usr/bin/env python3
"""Run the spreadsheet merge locally with open-source Spark and Delta."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
from delta import configure_spark_with_delta_pip
from pyspark.sql import SparkSession
from pyspark.sql import functions as F
from pyspark.sql.window import Window

ROOT = Path(__file__).resolve().parents[1]
PARQUET = ROOT / "exports" / "parquet" / "fact_site_milestones.parquet"
SPREADSHEET = ROOT / "data" / "legacy" / "weekly_milestone_updates.xlsx"
WAREHOUSE = Path("/tmp/wireless-delta")


def parse_mixed_date(column):
    trimmed = F.trim(column)
    return F.coalesce(
        F.to_date(trimmed, "yyyy-MM-dd"),
        F.to_date(trimmed, "MM/dd/yyyy"),
        F.to_date(trimmed, "dd-MMM-yyyy"),
    )


def main() -> None:
    builder = (
        SparkSession.builder.master("local[2]")
        .appName("spreadsheet-merge")
        .config("spark.sql.extensions", "io.delta.sql.DeltaSparkSessionExtension")
        .config("spark.sql.catalog.spark_catalog", "org.apache.spark.sql.delta.catalog.DeltaCatalog")
        .config("spark.sql.warehouse.dir", str(WAREHOUSE))
        .config("spark.ui.enabled", "false")
    )
    spark = configure_spark_with_delta_pip(builder).getOrCreate()
    spark.sparkContext.setLogLevel("ERROR")

    pdf = pd.read_excel(SPREADSHEET, sheet_name="milestone_updates", dtype=str).fillna("")
    raw_updates = spark.createDataFrame(pdf)
    cleaned = (
        raw_updates.select(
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
        )
        .filter(F.col("project_id") != "")
        .dropDuplicates()
    )
    latest = (
        cleaned.withColumn(
            "update_rank",
            F.row_number().over(Window.partitionBy("project_id").orderBy(F.col("update_date").desc_nulls_last())),
        )
        .filter(F.col("update_rank") == 1)
        .drop("update_rank")
    )
    sql_milestones = spark.read.parquet(str(PARQUET))
    merged = (
        sql_milestones.alias("sql")
        .join(latest.alias("sheet"), on="project_id", how="left")
        .select(
            F.col("sql.project_id"),
            F.coalesce(F.col("sheet.spreadsheet_actual_cycle_days"), F.col("sql.actual_cycle_days")).alias("actual_cycle_days"),
            F.col("sql.planned_cycle_days"),
            F.coalesce(F.col("sheet.spreadsheet_sla_status"), F.col("sql.sla_status")).alias("sla_status"),
            F.when(F.col("sheet.project_id").isNotNull(), F.lit("spreadsheet")).otherwise(F.lit("sql")).alias("status_source"),
        )
        .withColumn("schedule_variance_days", F.col("actual_cycle_days") - F.col("planned_cycle_days"))
        .withColumn(
            "derived_status",
            F.when(F.col("actual_cycle_days").isNull(), F.lit("In Progress"))
            .when(F.col("schedule_variance_days") > 0, F.lit("SLA Breach"))
            .otherwise(F.lit("On Track")),
        )
    )

    spark.sql("CREATE DATABASE IF NOT EXISTS wireless_gold")
    target = "wireless_gold.milestone_updates_merged"
    merged.write.format("delta").mode("overwrite").option("overwriteSchema", "true").saveAsTable(target)

    print(f"spreadsheet_rows={raw_updates.count()}")
    print(f"cleaned_rows={cleaned.count()}")
    print(f"latest_updates={latest.count()}")
    print(f"sql_rows={sql_milestones.count()}")
    print(f"merged_rows={spark.table(target).count()}")
    print(f"spreadsheet_applied={spark.table(target).filter(F.col('status_source') == 'spreadsheet').count()}")
    spark.table(target).groupBy("status_source", "derived_status").count().orderBy("status_source", "derived_status").show()
    corrected = (
        spark.table(target)
        .filter(F.col("status_source") == "spreadsheet")
        .orderBy("project_id")
        .limit(3)
        .select("project_id", "actual_cycle_days", "sla_status", "status_source", "derived_status")
    )
    corrected.show(truncate=False)
    spark.table(target).filter(F.col("actual_cycle_days") == 41).select(
        "project_id", "actual_cycle_days", "sla_status", "status_source"
    ).show(truncate=False)
    spark.stop()


if __name__ == "__main__":
    main()
