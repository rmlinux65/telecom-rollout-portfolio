-- Node-edge rollout and supply-chain model.
-- Hierarchy: project -> region -> market -> site -> purchase order -> vendor.

CREATE EXTENSION IF NOT EXISTS pgcrypto;

DROP VIEW IF EXISTS "KPI_VENDOR_SCORECARD" CASCADE;
DROP VIEW IF EXISTS "KPI_PROJECT_STATUS" CASCADE;
DROP VIEW IF EXISTS "KPI_PO_LEAD_TIME_VARIANCE" CASCADE;
DROP VIEW IF EXISTS "KPI_FILL_RATE" CASCADE;
DROP VIEW IF EXISTS "KPI_INVENTORY_TURNS" CASCADE;
DROP VIEW IF EXISTS "KPI_DAYS_OF_SUPPLY" CASCADE;
DROP VIEW IF EXISTS "KPI_OTIF" CASCADE;
DROP VIEW IF EXISTS "FACT_SHIPMENT" CASCADE;
DROP VIEW IF EXISTS "FACT_INVENTORY" CASCADE;
DROP VIEW IF EXISTS "FACT_RECEIPT" CASCADE;
DROP VIEW IF EXISTS "FACT_DELIVERY" CASCADE;
DROP VIEW IF EXISTS "FACT_PO_LINE" CASCADE;
DROP VIEW IF EXISTS "DIM_VENDOR" CASCADE;
DROP VIEW IF EXISTS "DIM_PO" CASCADE;
DROP VIEW IF EXISTS "DIM_SITE" CASCADE;
DROP VIEW IF EXISTS "DIM_MARKET" CASCADE;
DROP VIEW IF EXISTS "DIM_REGION" CASCADE;
DROP VIEW IF EXISTS "DIM_PROJECT" CASCADE;

DROP TABLE IF EXISTS shipments CASCADE;
DROP TABLE IF EXISTS inventory_snapshots CASCADE;
DROP TABLE IF EXISTS receipts CASCADE;
DROP TABLE IF EXISTS deliveries CASCADE;
DROP TABLE IF EXISTS po_line_items CASCADE;
DROP TABLE IF EXISTS entity_links CASCADE;
DROP TABLE IF EXISTS entities CASCADE;

CREATE TABLE entities (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    entity_type     TEXT NOT NULL,
    external_code   TEXT UNIQUE,
    name            TEXT NOT NULL,
    status          TEXT DEFAULT 'Active',
    attributes      JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_entities_type ON entities (entity_type);
CREATE INDEX idx_entities_attributes_gin ON entities USING GIN (attributes);

CREATE TABLE entity_links (
    parent_id       UUID NOT NULL REFERENCES entities(id) ON DELETE CASCADE,
    child_id        UUID NOT NULL REFERENCES entities(id) ON DELETE CASCADE,
    link_type       TEXT NOT NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (parent_id, child_id, link_type),
    CONSTRAINT chk_no_self_link CHECK (parent_id <> child_id)
);

CREATE INDEX idx_entity_links_parent ON entity_links (parent_id);
CREATE INDEX idx_entity_links_child ON entity_links (child_id);

CREATE TABLE po_line_items (
    line_id UUID PRIMARY KEY,
    po_id UUID NOT NULL REFERENCES entities(id),
    line_number INTEGER NOT NULL,
    sku TEXT NOT NULL,
    description TEXT NOT NULL,
    qty_ordered NUMERIC(12,2) NOT NULL,
    unit TEXT NOT NULL,
    unit_cost_usd NUMERIC(12,2) NOT NULL,
    serialized BOOLEAN NOT NULL,
    record_class TEXT NOT NULL DEFAULT 'synthetic'
);

CREATE TABLE deliveries (
    delivery_id UUID PRIMARY KEY,
    po_id UUID NOT NULL REFERENCES entities(id),
    vendor_id UUID NOT NULL REFERENCES entities(id),
    promised_date DATE NOT NULL,
    actual_date DATE,
    qty_promised NUMERIC(12,2) NOT NULL,
    qty_delivered NUMERIC(12,2) NOT NULL,
    on_time BOOLEAN,
    in_full BOOLEAN,
    record_class TEXT NOT NULL DEFAULT 'synthetic'
);

CREATE TABLE receipts (
    receipt_id UUID PRIMARY KEY,
    delivery_id UUID NOT NULL REFERENCES deliveries(delivery_id),
    po_id UUID NOT NULL REFERENCES entities(id),
    received_date DATE NOT NULL,
    qty_received NUMERIC(12,2) NOT NULL,
    qty_rejected NUMERIC(12,2) NOT NULL,
    warehouse_code TEXT NOT NULL,
    record_class TEXT NOT NULL DEFAULT 'synthetic'
);

CREATE TABLE inventory_snapshots (
    snapshot_id UUID PRIMARY KEY,
    snapshot_date DATE NOT NULL,
    warehouse_code TEXT NOT NULL,
    market_id UUID REFERENCES entities(id),
    sku TEXT NOT NULL,
    on_hand_qty NUMERIC(12,2) NOT NULL,
    avg_daily_demand NUMERIC(12,3) NOT NULL,
    unit_cost_usd NUMERIC(12,2) NOT NULL,
    qty_issued_30d NUMERIC(12,2) NOT NULL,
    record_class TEXT NOT NULL DEFAULT 'synthetic'
);

CREATE TABLE shipments (
    shipment_id UUID PRIMARY KEY,
    po_id UUID NOT NULL REFERENCES entities(id),
    site_id UUID NOT NULL REFERENCES entities(id),
    ship_date DATE NOT NULL,
    qty_ordered NUMERIC(12,2) NOT NULL,
    qty_shipped NUMERIC(12,2) NOT NULL,
    status TEXT NOT NULL,
    record_class TEXT NOT NULL DEFAULT 'synthetic'
);
