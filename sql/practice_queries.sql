-- Practice queries for the synthetic wireless infrastructure database.
-- All operational measures are synthetic. Tower, ASR, and county attributes are public.

-- 1. Join path: project -> FAA tower -> county, with vendor SLA.
SELECT
    m.project_id,
    t.state_code,
    g.county_name,
    v.vendor_name,
    m.project_scope,
    m.sla_status,
    m.actual_cycle_days
FROM fact_site_milestones m
JOIN dim_tower_structure t ON t.oas_code = m.oas_code
JOIN dim_vendor v ON v.vendor_id = m.gc_vendor_id
LEFT JOIN dim_geography g ON g.county_fips = t.county_fips
WHERE m.sla_status = 'SLA Breach'
ORDER BY m.actual_cycle_days DESC
LIMIT 25;

-- 2. CTE: cost variance by project scope.
WITH project_cost AS (
    SELECT
        m.project_id,
        m.project_scope,
        SUM(c.budgeted_amount) AS budgeted_usd,
        SUM(c.actual_billed_amount) AS billed_usd,
        SUM(c.variance_amount) AS variance_usd
    FROM fact_site_milestones m
    JOIN fact_vendor_costs c ON c.project_id = m.project_id
    GROUP BY m.project_id, m.project_scope
)
SELECT
    project_scope,
    COUNT(*) AS projects,
    ROUND(AVG(variance_usd), 2) AS avg_variance_usd,
    ROUND(SUM(variance_usd), 2) AS total_variance_usd
FROM project_cost
GROUP BY project_scope
ORDER BY total_variance_usd DESC;

-- 3. Window function: rank vendors inside each state by SLA compliance.
WITH vendor_state AS (
    SELECT
        t.state_code,
        v.vendor_name,
        COUNT(*) AS projects,
        ROUND(
            100.0 * SUM(CASE WHEN m.sla_status = 'On Track' THEN 1 ELSE 0 END)
            / NULLIF(SUM(CASE WHEN m.sla_status <> 'In Progress' THEN 1 ELSE 0 END), 0),
            2
        ) AS sla_compliance_pct
    FROM fact_site_milestones m
    JOIN dim_tower_structure t ON t.oas_code = m.oas_code
    JOIN dim_vendor v ON v.vendor_id = m.gc_vendor_id
    GROUP BY t.state_code, v.vendor_name
)
SELECT
    *,
    RANK() OVER (PARTITION BY state_code ORDER BY sla_compliance_pct DESC NULLS LAST) AS sla_rank
FROM vendor_state
ORDER BY state_code, sla_rank;

-- 4. Time trend: monthly on-air count and a 3-month moving average.
WITH monthly AS (
    SELECT
        DATE_TRUNC('month', on_air_date)::DATE AS on_air_month,
        COUNT(*) AS sites_on_air
    FROM fact_site_milestones
    WHERE on_air_date IS NOT NULL
    GROUP BY 1
)
SELECT
    on_air_month,
    sites_on_air,
    ROUND(AVG(sites_on_air) OVER (
        ORDER BY on_air_month
        ROWS BETWEEN 2 PRECEDING AND CURRENT ROW
    ), 1) AS moving_avg_3mo
FROM monthly
ORDER BY on_air_month;

-- 5. Sector performance: worst availability sites in the latest loaded week.
WITH latest AS (
    SELECT MAX(week_start_date) AS week_start_date
    FROM fact_sector_performance_weekly
)
SELECT
    s.site_id,
    s.state_code,
    g.county_name,
    ROUND(AVG(p.availability_pct), 3) AS avg_availability_pct,
    ROUND(AVG(p.drop_rate_pct), 3) AS avg_drop_rate_pct,
    ROUND(SUM(p.traffic_gb), 1) AS traffic_gb
FROM fact_sector_performance_weekly p
JOIN latest l ON l.week_start_date = p.week_start_date
JOIN dim_site s ON s.site_id = p.site_id
JOIN dim_geography g ON g.county_fips = s.county_fips
GROUP BY s.site_id, s.state_code, g.county_name
ORDER BY avg_availability_pct ASC
LIMIT 20;

-- 6. Usage trend versus public population, by market tier.
SELECT
    m.market_tier,
    u.month_start_date,
    SUM(u.synthetic_subscribers) AS synthetic_subscribers,
    ROUND(SUM(u.traffic_tb), 2) AS traffic_tb,
    SUM(g.population_2024) AS population_2024
FROM fact_market_usage_monthly u
JOIN dim_market_coverage m ON m.market_key = u.market_key
JOIN dim_geography g ON g.county_fips = u.county_fips
GROUP BY m.market_tier, u.month_start_date
ORDER BY m.market_tier, u.month_start_date;

-- 7. Ticket aging: open tickets older than their SLA, using a CTE.
WITH open_tickets AS (
    SELECT
        t.ticket_id,
        t.site_id,
        tt.ticket_type,
        t.severity,
        t.opened_at,
        t.sla_hours,
        ROUND(EXTRACT(EPOCH FROM (TIMESTAMP '2026-12-15 00:00:00' - t.opened_at)) / 3600.0, 1) AS age_hours
    FROM fact_noc_ticket t
    JOIN dim_ticket_type tt ON tt.ticket_type_key = t.ticket_type_key
    WHERE t.status <> 'Closed'
)
SELECT *
FROM open_tickets
WHERE age_hours > sla_hours
ORDER BY age_hours DESC
LIMIT 25;

-- 8. Outage minutes per 1,000 public residents, by county.
SELECT
    g.state_code,
    g.county_name,
    g.population_2024,
    COUNT(o.outage_id) AS outages,
    COALESCE(SUM(o.duration_minutes), 0) AS outage_minutes,
    ROUND(
        1000.0 * COALESCE(SUM(o.duration_minutes), 0) / NULLIF(g.population_2024, 0),
        2
    ) AS outage_minutes_per_1000_residents
FROM dim_geography g
LEFT JOIN fact_site_outage o ON o.county_fips = g.county_fips
GROUP BY g.state_code, g.county_name, g.population_2024
HAVING COUNT(o.outage_id) > 0
ORDER BY outage_minutes_per_1000_residents DESC
LIMIT 20;
