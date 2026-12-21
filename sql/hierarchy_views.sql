-- Star-schema views for Power BI. Unquoted names are folded to lowercase by Postgres.
-- Quoted uppercase names are also created for tools that expect DIM_ / FACT_ labels.

CREATE OR REPLACE VIEW dim_project AS
SELECT
    id AS project_id,
    external_code AS project_code,
    name AS project_name,
    status,
    attributes->>'program_manager' AS program_manager,
    NULLIF(attributes->>'budget_usd', '')::NUMERIC AS budget_usd,
    attributes->>'target_quarter' AS target_quarter
FROM entities
WHERE entity_type = 'project';

CREATE OR REPLACE VIEW dim_region AS
SELECT
    r.id AS region_id,
    r.external_code AS region_code,
    r.name AS region_name,
    r.status,
    l.parent_id AS project_id
FROM entities r
LEFT JOIN entity_links l ON l.child_id = r.id AND l.link_type = 'contains'
WHERE r.entity_type = 'region';

CREATE OR REPLACE VIEW dim_market AS
SELECT
    m.id AS market_id,
    m.external_code AS market_code,
    m.name AS market_name,
    m.status,
    m.attributes->>'warehouse_code' AS warehouse_code,
    l.parent_id AS region_id
FROM entities m
LEFT JOIN entity_links l ON l.child_id = m.id AND l.link_type = 'contains'
WHERE m.entity_type = 'market';

CREATE OR REPLACE VIEW dim_site_h AS
SELECT
    s.id AS site_id,
    s.external_code AS site_code,
    s.name AS site_name,
    s.status,
    s.attributes->>'tower_type' AS tower_type,
    NULLIF(s.attributes->>'latitude', '')::NUMERIC AS latitude,
    NULLIF(s.attributes->>'longitude', '')::NUMERIC AS longitude,
    s.attributes->>'registration_number' AS registration_number,
    s.attributes->>'oas_code' AS oas_code,
    l.parent_id AS market_id
FROM entities s
LEFT JOIN entity_links l ON l.child_id = s.id AND l.link_type = 'contains'
WHERE s.entity_type = 'site';

CREATE OR REPLACE VIEW dim_po AS
SELECT
    p.id AS po_id,
    p.external_code AS po_code,
    p.name AS po_name,
    p.status,
    NULLIF(p.attributes->>'order_date', '')::DATE AS order_date,
    NULLIF(p.attributes->>'promised_delivery', '')::DATE AS promised_delivery,
    NULLIF(p.attributes->>'total_cost_usd', '')::NUMERIC AS total_cost_usd,
    l.parent_id AS site_id
FROM entities p
LEFT JOIN entity_links l ON l.child_id = p.id AND l.link_type = 'ordered_for'
WHERE p.entity_type = 'po';

CREATE OR REPLACE VIEW dim_vendor_h AS
SELECT
    v.id AS vendor_id,
    v.external_code AS vendor_code,
    v.name AS vendor_name,
    v.status,
    v.attributes->>'tier' AS tier,
    NULLIF(v.attributes->>'contract_lead_time_days', '')::INTEGER AS contract_lead_time_days,
    NULLIF(v.attributes->>'otif_target_pct', '')::NUMERIC AS otif_target_pct
FROM entities v
WHERE v.entity_type = 'vendor';

CREATE OR REPLACE VIEW fact_po_line AS
SELECT
    li.line_id,
    li.po_id,
    po.site_id,
    li.line_number,
    li.sku,
    li.qty_ordered,
    li.unit,
    li.unit_cost_usd,
    li.qty_ordered * li.unit_cost_usd AS line_amount_usd,
    li.serialized
FROM po_line_items li
JOIN dim_po po ON po.po_id = li.po_id;

CREATE OR REPLACE VIEW fact_delivery AS
SELECT
    d.delivery_id,
    d.po_id,
    d.vendor_id,
    po.site_id,
    d.promised_date,
    d.actual_date,
    d.qty_promised,
    d.qty_delivered,
    d.on_time,
    d.in_full,
    (d.actual_date - po.order_date) AS actual_lead_time_days,
    (d.promised_date - po.order_date) AS promised_lead_time_days,
    (d.actual_date - d.promised_date) AS lead_time_variance_days
FROM deliveries d
JOIN dim_po po ON po.po_id = d.po_id;

CREATE OR REPLACE VIEW fact_receipt AS
SELECT
    receipt_id,
    delivery_id,
    po_id,
    received_date,
    qty_received,
    qty_rejected,
    warehouse_code
FROM receipts;

CREATE OR REPLACE VIEW fact_inventory AS
SELECT
    snapshot_id,
    snapshot_date,
    warehouse_code,
    market_id,
    sku,
    on_hand_qty,
    avg_daily_demand,
    unit_cost_usd,
    on_hand_qty * unit_cost_usd AS inventory_value_usd,
    qty_issued_30d,
    CASE WHEN avg_daily_demand > 0 THEN ROUND(on_hand_qty / avg_daily_demand, 2) END AS days_of_supply
FROM inventory_snapshots;

CREATE OR REPLACE VIEW fact_shipment AS
SELECT
    shipment_id,
    po_id,
    site_id,
    ship_date,
    qty_ordered,
    qty_shipped,
    status,
    CASE WHEN qty_ordered > 0 THEN ROUND(qty_shipped / qty_ordered, 4) END AS fill_rate
FROM shipments;

CREATE OR REPLACE VIEW kpi_otif AS
SELECT
    v.vendor_code,
    v.vendor_name,
    COUNT(*) AS deliveries,
    SUM(CASE WHEN d.on_time AND d.in_full THEN 1 ELSE 0 END) AS otif_deliveries,
    ROUND(
        100.0 * SUM(CASE WHEN d.on_time AND d.in_full THEN 1 ELSE 0 END) / NULLIF(COUNT(*), 0),
        2
    ) AS otif_pct
FROM fact_delivery d
JOIN dim_vendor_h v ON v.vendor_id = d.vendor_id
WHERE d.actual_date IS NOT NULL
GROUP BY v.vendor_code, v.vendor_name;

CREATE OR REPLACE VIEW kpi_days_of_supply AS
SELECT
    warehouse_code,
    sku,
    snapshot_date,
    on_hand_qty,
    avg_daily_demand,
    days_of_supply
FROM fact_inventory;

CREATE OR REPLACE VIEW kpi_inventory_turns AS
SELECT
    warehouse_code,
    ROUND(SUM(qty_issued_30d * unit_cost_usd), 2) AS issued_value_usd,
    ROUND(AVG(inventory_value_usd), 2) AS avg_inventory_value_usd,
    ROUND(
        12.0 * SUM(qty_issued_30d * unit_cost_usd) / NULLIF(AVG(inventory_value_usd) * COUNT(DISTINCT snapshot_date), 0),
        2
    ) AS annualized_turns
FROM fact_inventory
GROUP BY warehouse_code;

CREATE OR REPLACE VIEW kpi_fill_rate AS
SELECT
    ROUND(100.0 * SUM(qty_shipped) / NULLIF(SUM(qty_ordered), 0), 2) AS fill_rate_pct,
    SUM(qty_ordered) AS qty_ordered,
    SUM(qty_shipped) AS qty_shipped
FROM fact_shipment;

CREATE OR REPLACE VIEW kpi_po_lead_time_variance AS
SELECT
    v.vendor_code,
    v.vendor_name,
    COUNT(*) AS delivered_pos,
    ROUND(AVG(d.lead_time_variance_days), 2) AS avg_lead_time_variance_days,
    ROUND(AVG(d.actual_lead_time_days), 2) AS avg_actual_lead_time_days,
    ROUND(AVG(d.promised_lead_time_days), 2) AS avg_promised_lead_time_days
FROM fact_delivery d
JOIN dim_vendor_h v ON v.vendor_id = d.vendor_id
WHERE d.actual_date IS NOT NULL
GROUP BY v.vendor_code, v.vendor_name;

CREATE OR REPLACE VIEW kpi_project_status AS
SELECT
    p.project_code,
    p.project_name,
    p.status,
    p.budget_usd,
    COUNT(DISTINCT s.site_id) AS sites,
    COUNT(DISTINCT po.po_id) AS purchase_orders,
    ROUND(SUM(po.total_cost_usd), 2) AS po_value_usd
FROM dim_project p
LEFT JOIN dim_region r ON r.project_id = p.project_id
LEFT JOIN dim_market m ON m.region_id = r.region_id
LEFT JOIN dim_site_h s ON s.market_id = m.market_id
LEFT JOIN dim_po po ON po.site_id = s.site_id
GROUP BY p.project_code, p.project_name, p.status, p.budget_usd;

CREATE OR REPLACE VIEW kpi_vendor_scorecard AS
SELECT
    v.vendor_code,
    v.vendor_name,
    v.tier,
    v.otif_target_pct,
    o.otif_pct,
    lt.avg_lead_time_variance_days,
    COUNT(DISTINCT d.po_id) AS purchase_orders
FROM dim_vendor_h v
LEFT JOIN kpi_otif o ON o.vendor_code = v.vendor_code
LEFT JOIN kpi_po_lead_time_variance lt ON lt.vendor_code = v.vendor_code
LEFT JOIN fact_delivery d ON d.vendor_id = v.vendor_id
GROUP BY v.vendor_code, v.vendor_name, v.tier, v.otif_target_pct, o.otif_pct, lt.avg_lead_time_variance_days;

CREATE OR REPLACE VIEW "DIM_PROJECT" AS SELECT * FROM dim_project;
CREATE OR REPLACE VIEW "DIM_REGION" AS SELECT * FROM dim_region;
CREATE OR REPLACE VIEW "DIM_MARKET" AS SELECT * FROM dim_market;
CREATE OR REPLACE VIEW "DIM_SITE" AS SELECT * FROM dim_site_h;
CREATE OR REPLACE VIEW "DIM_PO" AS SELECT * FROM dim_po;
CREATE OR REPLACE VIEW "DIM_VENDOR" AS SELECT * FROM dim_vendor_h;
CREATE OR REPLACE VIEW "FACT_PO_LINE" AS SELECT * FROM fact_po_line;
CREATE OR REPLACE VIEW "FACT_DELIVERY" AS SELECT * FROM fact_delivery;
CREATE OR REPLACE VIEW "FACT_RECEIPT" AS SELECT * FROM fact_receipt;
CREATE OR REPLACE VIEW "FACT_INVENTORY" AS SELECT * FROM fact_inventory;
CREATE OR REPLACE VIEW "FACT_SHIPMENT" AS SELECT * FROM fact_shipment;
CREATE OR REPLACE VIEW "KPI_OTIF" AS SELECT * FROM kpi_otif;
CREATE OR REPLACE VIEW "KPI_DAYS_OF_SUPPLY" AS SELECT * FROM kpi_days_of_supply;
CREATE OR REPLACE VIEW "KPI_INVENTORY_TURNS" AS SELECT * FROM kpi_inventory_turns;
CREATE OR REPLACE VIEW "KPI_FILL_RATE" AS SELECT * FROM kpi_fill_rate;
CREATE OR REPLACE VIEW "KPI_PO_LEAD_TIME_VARIANCE" AS SELECT * FROM kpi_po_lead_time_variance;
CREATE OR REPLACE VIEW "KPI_PROJECT_STATUS" AS SELECT * FROM kpi_project_status;
CREATE OR REPLACE VIEW "KPI_VENDOR_SCORECARD" AS SELECT * FROM kpi_vendor_scorecard;
