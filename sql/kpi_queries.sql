-- Supply-chain KPI definitions. All operational quantities are synthetic.

-- OTIF %: share of completed deliveries that arrived on or before the promised date
-- and delivered the full promised quantity.
SELECT vendor_code, vendor_name, deliveries, otif_deliveries, otif_pct
FROM kpi_otif
ORDER BY otif_pct DESC;

-- Days of Supply: on-hand quantity divided by average daily demand.
SELECT warehouse_code, sku, snapshot_date, days_of_supply
FROM kpi_days_of_supply
ORDER BY days_of_supply ASC
LIMIT 25;

-- Inventory Turns: annualized issued value divided by average inventory value.
SELECT warehouse_code, issued_value_usd, avg_inventory_value_usd, annualized_turns
FROM kpi_inventory_turns
ORDER BY annualized_turns DESC;

-- Fill Rate %: quantity shipped divided by quantity ordered.
SELECT fill_rate_pct, qty_ordered, qty_shipped
FROM kpi_fill_rate;

-- PO Lead Time Variance: actual receipt lead time minus promised lead time, in days.
SELECT vendor_code, vendor_name, delivered_pos, avg_lead_time_variance_days
FROM kpi_po_lead_time_variance
ORDER BY avg_lead_time_variance_days DESC;

-- Project management rollup.
SELECT project_code, project_name, status, sites, purchase_orders, po_value_usd, budget_usd
FROM kpi_project_status
ORDER BY project_code;

-- Vendor management scorecard.
SELECT vendor_code, vendor_name, tier, otif_target_pct, otif_pct, avg_lead_time_variance_days, purchase_orders
FROM kpi_vendor_scorecard
ORDER BY otif_pct DESC NULLS LAST;
