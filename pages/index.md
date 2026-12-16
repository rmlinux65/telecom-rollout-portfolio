---
title: Wireless Infrastructure & Vendor SLA Executive Dashboard
---

This interactive dashboard connects directly to a **live, public read-only PostgreSQL database** combining public-domain FAA tower records and FCC broadband tiers with modeled program deployment schedules and crane pass-through audits.

```sql states
SELECT DISTINCT state_code FROM neon_telecom.vw_executive_rollout_summary ORDER BY state_code;
```

<Dropdown
  data={states}
  name=selected_state
  value=state_code
  title="Filter by State"
  defaultValue="TX"
/>

```sql kpis
SELECT
  COUNT(*) AS total_projects,
  ROUND(AVG(actual_cycle_days), 1) AS avg_cycle_days,
  ROUND(100.0 * SUM(CASE WHEN sla_status = 'On Track' THEN 1 ELSE 0 END) / COUNT(*), 1) AS sla_pct
FROM neon_telecom.vw_executive_rollout_summary
WHERE state_code = '${inputs.selected_state.value}'
  AND sla_status != 'In Progress';
```

<BigValue data={kpis} value=total_projects title="Completed Sites" />
<BigValue data={kpis} value=avg_cycle_days title="Avg Cycle Time (Days)" />
<BigValue data={kpis} value=sla_pct title="SLA Compliance (%)" />

## Monthly Cycle Time Trend vs. Rolling 3-Month Average

```sql trend
SELECT
  ntp_month,
  ROUND(AVG(actual_cycle_days), 1) AS monthly_avg_days,
  ROUND(AVG(rolling_3mo_avg_cycle_days), 1) AS rolling_3mo_days
FROM neon_telecom.vw_executive_rollout_summary
WHERE state_code = '${inputs.selected_state.value}'
  AND actual_cycle_days IS NOT NULL
GROUP BY ntp_month
ORDER BY ntp_month;
```

<LineChart
  data={trend}
  x=ntp_month
  y={['monthly_avg_days', 'rolling_3mo_days']}
  yAxisTitle="Cycle Days"
/>

## Vendor SLA & Crane Cost Variance Scorecard

```sql vendor_audit
SELECT
  vendor_name AS "Vendor",
  specialty_tier AS "Specialty",
  total_sites AS "Sites",
  sla_compliance_pct AS "SLA %",
  total_budgeted_usd AS "Budget ($)",
  total_billed_usd AS "Actual Billed ($)",
  total_cost_variance_usd AS "Variance ($)"
FROM neon_telecom.vw_vendor_sla_and_crane_variance
ORDER BY total_cost_variance_usd DESC;
```

<DataTable data={vendor_audit} search=true />
  total_cost_variance_usd AS "Variance ($)"
FROM vw_vendor_sla_and_crane_variance
ORDER BY total_cost_variance_usd DESC;
```

<DataTable data={vendor_audit} search=true />
