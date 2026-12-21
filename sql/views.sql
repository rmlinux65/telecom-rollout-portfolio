-- Analytical View 1: Executive Rollout Cycle Time & SLA Performance (Window Functions + CTEs)
-- Column list is unchanged from the original portfolio view so the Evidence dashboard keeps working.
CREATE OR REPLACE VIEW vw_executive_rollout_summary AS
WITH site_metrics AS (
    SELECT
        t.state_code,
        t.city_name,
        m.project_id,
        m.project_scope,
        m.equipment_tier,
        v.vendor_name AS general_contractor,
        m.ntp_date,
        DATE_TRUNC('month', m.ntp_date)::DATE AS ntp_month,
        m.planned_cycle_days,
        m.actual_cycle_days,
        (m.actual_cycle_days - m.planned_cycle_days) AS schedule_variance_days,
        m.sla_status,
        m.delay_reason_category
    FROM fact_site_milestones m
    JOIN dim_tower_structure t ON m.oas_code = t.oas_code
    JOIN dim_vendor v ON m.gc_vendor_id = v.vendor_id
)
SELECT
    *,
    ROUND(AVG(actual_cycle_days) OVER (
        PARTITION BY state_code, project_scope
        ORDER BY ntp_month
        ROWS BETWEEN 2 PRECEDING AND CURRENT ROW
    ), 1) AS rolling_3mo_avg_cycle_days
FROM site_metrics;

-- Analytical View 2: Vendor Cost & Crane Pass-Through Audit
CREATE OR REPLACE VIEW vw_vendor_sla_and_crane_variance AS
SELECT
    v.vendor_id,
    v.vendor_name,
    v.specialty_tier,
    COUNT(DISTINCT m.project_id) AS total_sites,
    SUM(CASE WHEN m.sla_status = 'SLA Breach' THEN 1 ELSE 0 END) AS sla_breaches,
    ROUND(
        100.0 * SUM(CASE WHEN m.sla_status = 'On Track' THEN 1 ELSE 0 END) / NULLIF(COUNT(m.project_id), 0),
        2
    ) AS sla_compliance_pct,
    SUM(c.budgeted_amount) AS total_budgeted_usd,
    SUM(c.actual_billed_amount) AS total_billed_usd,
    SUM(c.variance_amount) AS total_cost_variance_usd
FROM dim_vendor v
LEFT JOIN fact_site_milestones m ON v.vendor_id = m.gc_vendor_id
LEFT JOIN fact_vendor_costs c ON m.project_id = c.project_id
GROUP BY v.vendor_id, v.vendor_name, v.specialty_tier;

-- Monthly sector performance rolled to site, with a trailing 3-month average.
CREATE OR REPLACE VIEW vw_site_performance_monthly AS
WITH weekly AS (
    SELECT
        p.site_id,
        s.state_code,
        s.county_fips,
        DATE_TRUNC('month', p.week_start_date)::DATE AS month_start,
        AVG(p.availability_pct) AS avg_availability_pct,
        AVG(p.dl_throughput_mbps) AS avg_dl_throughput_mbps,
        AVG(p.drop_rate_pct) AS avg_drop_rate_pct,
        SUM(p.traffic_gb) AS traffic_gb
    FROM fact_sector_performance_weekly p
    JOIN dim_site s ON s.site_id = p.site_id
    GROUP BY p.site_id, s.state_code, s.county_fips, DATE_TRUNC('month', p.week_start_date)::DATE
)
SELECT
    weekly.*,
    ROUND(AVG(avg_availability_pct) OVER (
        PARTITION BY site_id
        ORDER BY month_start
        ROWS BETWEEN 2 PRECEDING AND CURRENT ROW
    ), 3) AS rolling_3mo_availability_pct
FROM weekly;

-- County rollout progress joined to synthetic usage and public population.
CREATE OR REPLACE VIEW vw_market_rollout_and_usage AS
SELECT
    g.county_fips,
    g.state_code,
    g.county_name,
    g.population_2024,
    m.market_tier,
    COUNT(DISTINCT s.site_id) AS synthetic_sites,
    COUNT(DISTINCT p.project_id) AS synthetic_projects,
    SUM(CASE WHEN p.sla_status = 'SLA Breach' THEN 1 ELSE 0 END) AS sla_breaches,
    ROUND(AVG(u.synthetic_subscribers), 0) AS avg_monthly_synthetic_subscribers,
    ROUND(AVG(u.traffic_tb), 3) AS avg_monthly_traffic_tb
FROM dim_geography g
JOIN dim_market_coverage m ON m.county_fips = g.county_fips
LEFT JOIN dim_site s ON s.county_fips = g.county_fips
LEFT JOIN fact_site_milestones p ON p.site_id = s.site_id
LEFT JOIN fact_market_usage_monthly u ON u.county_fips = g.county_fips
GROUP BY g.county_fips, g.state_code, g.county_name, g.population_2024, m.market_tier;

-- Ticket SLA by type and state.
CREATE OR REPLACE VIEW vw_ticket_sla AS
SELECT
    g.state_code,
    tt.ticket_type,
    t.severity,
    COUNT(*) AS tickets,
    SUM(CASE WHEN t.status = 'Closed' THEN 1 ELSE 0 END) AS closed_tickets,
    ROUND(AVG(t.resolve_hours), 2) AS avg_resolve_hours,
    ROUND(
        100.0 * SUM(CASE WHEN t.sla_met THEN 1 ELSE 0 END) / NULLIF(SUM(CASE WHEN t.status = 'Closed' THEN 1 ELSE 0 END), 0),
        2
    ) AS sla_met_pct
FROM fact_noc_ticket t
JOIN dim_ticket_type tt ON tt.ticket_type_key = t.ticket_type_key
JOIN dim_geography g ON g.county_fips = t.county_fips
GROUP BY g.state_code, tt.ticket_type, t.severity;
