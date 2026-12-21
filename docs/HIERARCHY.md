# Rollout hierarchy and supply chain

The practice database includes a node-edge model:

- `entities`: project, region, market, site, purchase order, and vendor
- `entity_links`: `contains`, `ordered_for`, and `fulfilled_by`

The starter records are `PRJ-5G-2026`, `REG-SOUTH`, `MKT-DFW`, `DFW-1042`, `PO-90012`, and `VND-1004`. Additional projects, markets, sites, purchase orders, and vendors are synthetic. Generated sites carry public FCC registration numbers and FAA obstacle codes from the practice site dimension.

Supply-chain tables:

- `po_line_items`
- `deliveries` with promised and actual dates
- `receipts`
- `inventory_snapshots`
- `shipments`

Power BI views use the `DIM_`, `FACT_`, and `KPI_` names, plus lowercase equivalents. KPI SQL is in `sql/kpi_queries.sql`.

| KPI | Definition |
| --- | --- |
| OTIF % | Completed deliveries that are on time and in full, divided by completed deliveries |
| Days of Supply | On-hand quantity divided by average daily demand |
| Inventory Turns | Annualized issued value divided by average inventory value |
| Fill Rate % | Quantity shipped divided by quantity ordered |
| PO Lead Time Variance | Actual lead time minus promised lead time, in days |
