INSERT INTO entities (id, entity_type, external_code, name, status, attributes) VALUES
    ('11111111-1111-1111-1111-111111111111', 'project', 'PRJ-5G-2026', '2026 5G Mid-Band Expansion', 'In Progress',
     '{"program_manager": "George Mills", "budget_usd": 4500000, "target_quarter": "Q4-2026"}'::jsonb),
    ('22222222-2222-2222-2222-222222222222', 'region', 'REG-SOUTH', 'South Central Region', 'Active',
     '{"vp_lead": "Alex Rivera", "states": ["TX", "OK", "LA"]}'::jsonb),
    ('33333333-3333-3333-3333-333333333333', 'market', 'MKT-DFW', 'Dallas-Fort Worth', 'Active',
     '{"market_director": "Sam Patel", "warehouse_code": "WH-DFW-01"}'::jsonb),
    ('44444444-4444-4444-4444-444444444444', 'site', 'DFW-1042', 'Trenton North Tower', 'Construction',
     '{"tower_type": "Monopole", "latitude": 33.4312, "longitude": -96.3389, "power_ready": true, "construction_start": "2026-11-01"}'::jsonb),
    ('55555555-5555-5555-5555-555555555555', 'po', 'PO-90012', 'PO-90012 - Radio & Coax Kit', 'Shipped',
     '{"order_date": "2026-11-15", "promised_delivery": "2026-12-10", "total_cost_usd": 48500, "line_items": [{"sku": "RRU-5G-88", "qty": 3, "serialized": true}, {"sku": "COAX-1-2", "qty": 450, "unit": "ft", "serialized": false}]}'::jsonb),
    ('66666666-6666-6666-6666-666666666666', 'vendor', 'VND-1004', 'Nordic Telecom Supply', 'Approved',
     '{"tier": "Tier 1", "contract_lead_time_days": 21, "otif_target_pct": 95}'::jsonb);

INSERT INTO entity_links (parent_id, child_id, link_type) VALUES
    ('11111111-1111-1111-1111-111111111111', '22222222-2222-2222-2222-222222222222', 'contains'),
    ('22222222-2222-2222-2222-222222222222', '33333333-3333-3333-3333-333333333333', 'contains'),
    ('33333333-3333-3333-3333-333333333333', '44444444-4444-4444-4444-444444444444', 'contains'),
    ('44444444-4444-4444-4444-444444444444', '55555555-5555-5555-5555-555555555555', 'ordered_for'),
    ('55555555-5555-5555-5555-555555555555', '66666666-6666-6666-6666-666666666666', 'fulfilled_by');
