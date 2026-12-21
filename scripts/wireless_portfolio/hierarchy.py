"""Synthetic project, purchase-order, and supply-chain hierarchy."""

from __future__ import annotations

import json
import uuid
from datetime import date, timedelta

import numpy as np
import pandas as pd
from sqlalchemy import text

NAMESPACE = uuid.UUID("aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee")
STARTER_CODES = {"PRJ-5G-2026", "REG-SOUTH", "MKT-DFW", "DFW-1042", "PO-90012", "VND-1004"}


def _id(code: str) -> str:
    return str(uuid.uuid5(NAMESPACE, code))


def _entity(code: str, entity_type: str, name: str, status: str, attributes: dict) -> dict:
    return {
        "id": _id(code),
        "entity_type": entity_type,
        "external_code": code,
        "name": name,
        "status": status,
        "attributes": json.dumps(attributes),
    }


def build_hierarchy(sites: pd.DataFrame, vendors: pd.DataFrame) -> dict[str, pd.DataFrame]:
    rng = np.random.default_rng(42)
    entities: list[dict] = []
    links: list[dict] = []

    projects = [
        ("PRJ-5G-2026", "2026 5G Mid-Band Expansion", "In Progress", 4500000, "Q4-2026"),
        ("PRJ-COV-2026", "2026 Coverage Completion", "In Progress", 2800000, "Q3-2026"),
        ("PRJ-CAP-2025", "2025 Capacity Relief", "Closed", 1900000, "Q4-2025"),
        ("PRJ-BH-2026", "2026 Backhaul Refresh", "Planning", 1200000, "Q1-2027"),
    ]
    # Starter project is inserted by hierarchy_seed.sql. Generate the others here.
    for code, name, status, budget, quarter in projects:
        if code in STARTER_CODES:
            continue
        entities.append(
            _entity(
                code,
                "project",
                name,
                status,
                {"program_manager": "Program Office", "budget_usd": budget, "target_quarter": quarter},
            )
        )

    regions = [
        ("REG-SOUTH", "South Central Region", "11111111-1111-1111-1111-111111111111", ["TX", "OK", "LA"]),
        ("REG-ARK", "Arkansas Region", _id("PRJ-COV-2026"), ["AR"]),
        ("REG-WEST", "West Texas Region", _id("PRJ-CAP-2025"), ["TX"]),
        ("REG-GULF", "Gulf Region", _id("PRJ-BH-2026"), ["LA", "TX"]),
    ]
    for code, name, project_id, states in regions:
        if code not in STARTER_CODES:
            entities.append(_entity(code, "region", name, "Active", {"states": states}))
            region_id = _id(code)
            links.append({"parent_id": project_id, "child_id": region_id, "link_type": "contains"})
        else:
            region_id = "22222222-2222-2222-2222-222222222222"

    markets = [
        ("MKT-DFW", "Dallas-Fort Worth", "22222222-2222-2222-2222-222222222222", "WH-DFW-01", "TX"),
        ("MKT-HOU", "Houston", "22222222-2222-2222-2222-222222222222", "WH-HOU-01", "TX"),
        ("MKT-OKC", "Oklahoma City", "22222222-2222-2222-2222-222222222222", "WH-OKC-01", "OK"),
        ("MKT-NOL", "New Orleans", "22222222-2222-2222-2222-222222222222", "WH-NOL-01", "LA"),
        ("MKT-LIT", "Little Rock", _id("REG-ARK"), "WH-LIT-01", "AR"),
        ("MKT-FYV", "Northwest Arkansas", _id("REG-ARK"), "WH-FYV-01", "AR"),
        ("MKT-LBB", "Lubbock", _id("REG-WEST"), "WH-LBB-01", "TX"),
        ("MKT-MAF", "Midland-Odessa", _id("REG-WEST"), "WH-MAF-01", "TX"),
        ("MKT-BTR", "Baton Rouge", _id("REG-GULF"), "WH-BTR-01", "LA"),
        ("MKT-AUS", "Austin", _id("REG-GULF"), "WH-AUS-01", "TX"),
    ]
    market_ids = {}
    for code, name, region_id, warehouse, state in markets:
        if code not in STARTER_CODES:
            entities.append(
                _entity(code, "market", name, "Active", {"warehouse_code": warehouse, "state_code": state})
            )
            market_id = _id(code)
        else:
            market_id = "33333333-3333-3333-3333-333333333333"
        market_ids[code] = (market_id, warehouse, state)
        if code != "MKT-DFW":
            links.append({"parent_id": region_id, "child_id": market_id, "link_type": "contains"})

    vendor_rows = [
        ("VND-1004", "Nordic Telecom Supply", "Tier 1", 21, 95),
        ("VND-2101", "Red River Rigging Supply", "Tier 2", 18, 92),
        ("VND-2102", "Prairie Radio Logistics", "Tier 1", 24, 96),
        ("VND-2103", "Gulf Coast Cable Co", "Tier 2", 16, 90),
        ("VND-2104", "Heartland Power Systems", "Tier 2", 28, 91),
        ("VND-2105", "Metroplex Antenna Works", "Tier 1", 20, 94),
    ]
    vendor_ids = {"VND-1004": "66666666-6666-6666-6666-666666666666"}
    for code, name, tier, lead, otif in vendor_rows:
        if code in STARTER_CODES:
            continue
        entities.append(
            _entity(
                code,
                "vendor",
                name,
                "Approved",
                {"tier": tier, "contract_lead_time_days": lead, "otif_target_pct": otif},
            )
        )
        vendor_ids[code] = _id(code)

    site_sample = sites.sample(n=min(240, len(sites)), random_state=42).reset_index(drop=True)
    market_codes = list(market_ids)
    site_records = []
    for i, site in site_sample.iterrows():
        code = f"SITE-{i+1:04d}"
        market_code = market_codes[i % len(market_codes)]
        market_id, warehouse, _state = market_ids[market_code]
        entities.append(
            _entity(
                code,
                "site",
                f"Practice Site {i+1:04d}",
                str(rng.choice(["Construction", "On Air", "Integration"])),
                {
                    "tower_type": site.get("site_type", "Macro"),
                    "latitude": float(site["latitude"]),
                    "longitude": float(site["longitude"]),
                    "registration_number": str(site["registration_number"]),
                    "oas_code": str(site["oas_code"]),
                    "source_site_id": str(site["site_id"]),
                    "warehouse_code": warehouse,
                },
            )
        )
        links.append({"parent_id": market_id, "child_id": _id(code), "link_type": "contains"})
        site_records.append((_id(code), code, warehouse))

    # Starter site participates in generated purchasing too.
    site_records.append(("44444444-4444-4444-4444-444444444444", "DFW-1042", "WH-DFW-01"))

    skus = [
        ("RRU-5G-88", "Remote radio unit", True, 8200.0, "ea"),
        ("COAX-1-2", "Coaxial cable", False, 4.5, "ft"),
        ("ANT-65-4", "Panel antenna", True, 1450.0, "ea"),
        ("PWR-48-3", "Rectifier shelf", True, 2600.0, "ea"),
    ]
    lines = []
    deliveries = []
    receipts = []
    shipments = []
    vendor_codes = list(vendor_ids)
    po_seq = 91000

    def add_po(po_code: str, po_id: str, site_id: str, warehouse: str, vendor_code: str, order_day: date):
        vendor_id = vendor_ids[vendor_code]
        promised = order_day + timedelta(days=int(rng.integers(14, 35)))
        n_lines = 2
        total = 0.0
        line_payload = []
        qty_ordered_total = 0.0
        for line_no in range(1, n_lines + 1):
            sku, desc, serialized, cost, unit = skus[int(rng.integers(0, len(skus)))]
            qty = float(rng.integers(1, 6) if serialized else rng.integers(50, 400))
            total += qty * cost
            qty_ordered_total += qty
            line_payload.append({"sku": sku, "qty": qty, "serialized": serialized, "unit": unit})
            lines.append(
                {
                    "line_id": str(uuid.uuid5(NAMESPACE, f"{po_code}-{line_no}")),
                    "po_id": po_id,
                    "line_number": line_no,
                    "sku": sku,
                    "description": desc,
                    "qty_ordered": qty,
                    "unit": unit,
                    "unit_cost_usd": cost,
                    "serialized": serialized,
                    "record_class": "synthetic",
                }
            )
        if po_code not in STARTER_CODES:
            entities.append(
                _entity(
                    po_code,
                    "po",
                    f"{po_code} - Site kit",
                    "Shipped",
                    {
                        "order_date": order_day.isoformat(),
                        "promised_delivery": promised.isoformat(),
                        "total_cost_usd": round(total, 2),
                        "line_items": line_payload,
                    },
                )
            )
            links.append({"parent_id": site_id, "child_id": po_id, "link_type": "ordered_for"})
            links.append({"parent_id": po_id, "child_id": vendor_id, "link_type": "fulfilled_by"})

        late = int(rng.choice([-3, -1, 0, 0, 0, 1, 2, 4, 7], p=[0.08, 0.12, 0.28, 0.18, 0.12, 0.08, 0.06, 0.05, 0.03]))
        actual = promised + timedelta(days=late)
        short = rng.random() < 0.06
        qty_delivered = qty_ordered_total if not short else round(qty_ordered_total * float(rng.uniform(0.6, 0.95)), 2)
        delivery_id = str(uuid.uuid5(NAMESPACE, f"DEL-{po_code}"))
        deliveries.append(
            {
                "delivery_id": delivery_id,
                "po_id": po_id,
                "vendor_id": vendor_id,
                "promised_date": promised,
                "actual_date": actual,
                "qty_promised": qty_ordered_total,
                "qty_delivered": qty_delivered,
                "on_time": actual <= promised,
                "in_full": qty_delivered >= qty_ordered_total,
                "record_class": "synthetic",
            }
        )
        rejected = round(qty_delivered * float(rng.choice([0, 0, 0, 0.02])), 2)
        receipts.append(
            {
                "receipt_id": str(uuid.uuid5(NAMESPACE, f"RCV-{po_code}")),
                "delivery_id": delivery_id,
                "po_id": po_id,
                "received_date": actual,
                "qty_received": round(qty_delivered - rejected, 2),
                "qty_rejected": rejected,
                "warehouse_code": warehouse,
                "record_class": "synthetic",
            }
        )
        shipped = round(qty_delivered * float(rng.uniform(0.85, 1.0)), 2)
        shipments.append(
            {
                "shipment_id": str(uuid.uuid5(NAMESPACE, f"SHP-{po_code}")),
                "po_id": po_id,
                "site_id": site_id,
                "ship_date": actual + timedelta(days=int(rng.integers(1, 6))),
                "qty_ordered": qty_ordered_total,
                "qty_shipped": min(shipped, qty_ordered_total),
                "status": "Delivered" if shipped >= qty_ordered_total * 0.98 else "Partial",
                "record_class": "synthetic",
            }
        )

    # Starter PO already exists; still generate its supply-chain facts.
    add_po(
        "PO-90012",
        "55555555-5555-5555-5555-555555555555",
        "44444444-4444-4444-4444-444444444444",
        "WH-DFW-01",
        "VND-1004",
        date(2026, 11, 15),
    )

    for site_id, site_code, warehouse in site_records:
        if site_code == "DFW-1042":
            continue
        for _ in range(2):
            po_seq += 1
            po_code = f"PO-{po_seq}"
            vendor_code = vendor_codes[int(rng.integers(0, len(vendor_codes)))]
            order_day = date(2026, 1, 1) + timedelta(days=int(rng.integers(0, 300)))
            add_po(po_code, _id(po_code), site_id, warehouse, vendor_code, order_day)

    snapshots = []
    snap_dates = [date(2026, 9, 30), date(2026, 10, 31), date(2026, 11, 30)]
    for market_code, (market_id, warehouse, _state) in market_ids.items():
        for snap in snap_dates:
            for sku, _desc, _serialized, cost, _unit in skus:
                demand = float(rng.uniform(0.4, 4.5))
                on_hand = round(demand * float(rng.uniform(12, 55)), 2)
                snapshots.append(
                    {
                        "snapshot_id": str(uuid.uuid5(NAMESPACE, f"INV-{warehouse}-{sku}-{snap.isoformat()}")),
                        "snapshot_date": snap,
                        "warehouse_code": warehouse,
                        "market_id": market_id,
                        "sku": sku,
                        "on_hand_qty": on_hand,
                        "avg_daily_demand": round(demand, 3),
                        "unit_cost_usd": cost,
                        "qty_issued_30d": round(demand * 30 * float(rng.uniform(0.8, 1.1)), 2),
                        "record_class": "synthetic",
                    }
                )

    return {
        "entities": pd.DataFrame(entities),
        "entity_links": pd.DataFrame(links),
        "po_line_items": pd.DataFrame(lines),
        "deliveries": pd.DataFrame(deliveries),
        "receipts": pd.DataFrame(receipts),
        "inventory_snapshots": pd.DataFrame(snapshots),
        "shipments": pd.DataFrame(shipments),
    }


def export_web_payload(engine, path) -> None:
    entities = pd.read_sql(
        "SELECT id::text, entity_type, external_code, name, status, attributes FROM entities ORDER BY entity_type, external_code",
        engine,
    )
    links = pd.read_sql(
        "SELECT parent_id::text, child_id::text, link_type FROM entity_links",
        engine,
    )
    path.mkdir(parents=True, exist_ok=True)
    payload = {
        "entities": json.loads(entities.to_json(orient="records")),
        "links": json.loads(links.to_json(orient="records")),
    }
    (path / "hierarchy.json").write_text(json.dumps(payload))
