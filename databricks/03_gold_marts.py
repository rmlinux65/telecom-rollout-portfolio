# Databricks notebook source
# MAGIC %md
# MAGIC # Gold marts
# MAGIC Build practice marts for rollout SLA, vendor cost, site performance, and county usage.

# COMMAND ----------

dbutils.widgets.text("catalog", "wireless")
catalog = dbutils.widgets.get("catalog")
spark.sql(f"CREATE SCHEMA IF NOT EXISTS {catalog}.wireless_gold")

silver = f"{catalog}.wireless_silver"
gold = f"{catalog}.wireless_gold"

# COMMAND ----------

spark.sql(f"""
CREATE OR REPLACE TABLE {gold}.rollout_sla AS
SELECT
  t.state_code,
  v.vendor_name,
  m.project_scope,
  DATE_TRUNC('month', m.ntp_date) AS ntp_month,
  COUNT(*) AS projects,
  SUM(CASE WHEN m.sla_status = 'SLA Breach' THEN 1 ELSE 0 END) AS sla_breaches,
  AVG(m.actual_cycle_days) AS avg_cycle_days
FROM {silver}.fact_site_milestones m
JOIN {silver}.dim_tower_structure t ON t.oas_code = m.oas_code
JOIN {silver}.dim_vendor v ON v.vendor_id = m.gc_vendor_id
GROUP BY t.state_code, v.vendor_name, m.project_scope, DATE_TRUNC('month', m.ntp_date)
""")

spark.sql(f"""
CREATE OR REPLACE TABLE {gold}.vendor_cost AS
SELECT
  v.vendor_id,
  v.vendor_name,
  c.cost_category,
  SUM(c.budgeted_amount) AS budgeted_usd,
  SUM(c.actual_billed_amount) AS billed_usd,
  SUM(c.variance_amount) AS variance_usd
FROM {silver}.fact_vendor_costs c
JOIN {silver}.dim_vendor v ON v.vendor_id = c.vendor_id
GROUP BY v.vendor_id, v.vendor_name, c.cost_category
""")

spark.sql(f"""
CREATE OR REPLACE TABLE {gold}.site_performance_monthly AS
SELECT
  p.site_id,
  s.state_code,
  s.county_fips,
  DATE_TRUNC('month', p.week_start_date) AS month_start,
  AVG(p.availability_pct) AS avg_availability_pct,
  AVG(p.dl_throughput_mbps) AS avg_dl_throughput_mbps,
  SUM(p.traffic_gb) AS traffic_gb
FROM {silver}.fact_sector_performance_weekly p
JOIN {silver}.dim_site s ON s.site_id = p.site_id
GROUP BY p.site_id, s.state_code, s.county_fips, DATE_TRUNC('month', p.week_start_date)
""")

spark.sql(f"""
CREATE OR REPLACE TABLE {gold}.county_usage AS
SELECT
  g.state_code,
  g.county_fips,
  g.county_name,
  g.population_2024,
  u.month_start_date,
  u.synthetic_subscribers,
  u.traffic_tb,
  ROUND(u.synthetic_subscribers / NULLIF(g.population_2024, 0), 4) AS synthetic_subscribers_per_resident
FROM {silver}.fact_market_usage_monthly u
JOIN {silver}.dim_geography g ON g.county_fips = u.county_fips
""")

spark.sql(f"""
CREATE OR REPLACE TABLE {gold}.supply_chain_kpis AS
SELECT
  o.vendor_code,
  o.vendor_name,
  o.otif_pct,
  v.avg_lead_time_variance_days
FROM {silver}.kpi_otif o
LEFT JOIN {silver}.kpi_po_lead_time_variance v ON v.vendor_code = o.vendor_code
""")

for table in ["rollout_sla", "vendor_cost", "site_performance_monthly", "county_usage", "supply_chain_kpis"]:
    count = spark.table(f"{gold}.{table}").count()
    print(f"gold {table}: {count} rows")
