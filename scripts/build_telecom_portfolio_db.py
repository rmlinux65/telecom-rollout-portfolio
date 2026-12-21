#!/usr/bin/env python3
"""Build the synthetic wireless infrastructure practice database.

Default target is local Postgres. The loader does not contact Neon or any
other hosted database unless PORTFOLIO_DB_URL is set by the caller.
"""

from __future__ import annotations

import io
import os
import sys
from pathlib import Path

import pandas as pd
from sqlalchemy import create_engine, text

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from wireless_portfolio.generate import (  # noqa: E402
    assign_nearest_county,
    build_date_dimension,
    build_markets,
    build_milestones_and_costs,
    build_monthly_usage,
    build_outages,
    build_sites_and_sectors,
    build_technologies,
    build_ticket_types,
    build_tickets,
    build_vendors,
    build_weekly_performance,
    table_source_catalog,
)
from wireless_portfolio.hierarchy import build_hierarchy, export_web_payload  # noqa: E402
from wireless_portfolio.sources import load_public_dimensions  # noqa: E402

DEFAULT_DB_URL = "postgresql+psycopg2://portfolio:portfolio_local@localhost:5432/telecom_portfolio"
EXPORT_DIR = ROOT / "exports"

TABLES_IN_LOAD_ORDER = [
    "dim_date",
    "dim_geography",
    "dim_tower_structure",
    "dim_asr_structure",
    "dim_market_coverage",
    "dim_vendor",
    "dim_technology",
    "dim_site",
    "dim_sector",
    "dim_ticket_type",
    "fact_site_milestones",
    "fact_vendor_costs",
    "fact_sector_performance_weekly",
    "fact_market_usage_monthly",
    "fact_noc_ticket",
    "fact_site_outage",
    "meta_table_source",
]

EXPORT_OBJECTS = TABLES_IN_LOAD_ORDER + [
    "meta_load_run",
    "vw_executive_rollout_summary",
    "vw_vendor_sla_and_crane_variance",
    "vw_site_performance_monthly",
    "vw_market_rollout_and_usage",
    "vw_ticket_sla",
]

FORBIDDEN_TOKENS = ()

HIERARCHY_TABLES = [
    "entities",
    "entity_links",
    "po_line_items",
    "deliveries",
    "receipts",
    "inventory_snapshots",
    "shipments",
]

HIERARCHY_EXPORTS = [
    "entities",
    "entity_links",
    "po_line_items",
    "deliveries",
    "receipts",
    "inventory_snapshots",
    "shipments",
    "dim_project",
    "dim_region",
    "dim_market",
    "dim_site_h",
    "dim_po",
    "dim_vendor_h",
    "fact_po_line",
    "fact_delivery",
    "fact_receipt",
    "fact_inventory",
    "fact_shipment",
    "kpi_otif",
    "kpi_days_of_supply",
    "kpi_inventory_turns",
    "kpi_fill_rate",
    "kpi_po_lead_time_variance",
    "kpi_project_status",
    "kpi_vendor_scorecard",
]


def db_url() -> str:
    return os.getenv("PORTFOLIO_DB_URL", DEFAULT_DB_URL)


def run_sql_file(engine, path: Path) -> None:
    sql = path.read_text()
    with engine.begin() as conn:
        conn.execute(text(sql))


def _csv_ready(frame: pd.DataFrame) -> pd.DataFrame:
    """Keep nullable integers from being written as 54.0, which Postgres rejects."""
    out = frame.copy()
    for col in out.columns:
        series = out[col]
        if pd.api.types.is_float_dtype(series):
            non_null = series.dropna()
            if not non_null.empty and (non_null % 1 == 0).all() and series.isna().any():
                out[col] = series.astype("Int64")
    return out


def copy_frame(engine, frame: pd.DataFrame, table: str) -> None:
    if frame.empty:
        return
    buf = io.StringIO()
    _csv_ready(frame).to_csv(buf, index=False, header=False, na_rep="\\N")
    buf.seek(0)
    columns = ",".join(frame.columns)
    raw = engine.raw_connection()
    try:
        with raw.cursor() as cur:
            cur.copy_expert(
                f"COPY {table} ({columns}) FROM STDIN WITH (FORMAT CSV, NULL '\\N')",
                buf,
            )
        raw.commit()
    finally:
        raw.close()


def assert_carrier_neutral(frames: dict[str, pd.DataFrame]) -> None:
    for name, frame in frames.items():
        text_cols = [c for c in frame.columns if frame[c].dtype == object]
        if not text_cols:
            continue
        blob = " ".join(frame[text_cols].astype(str).fillna("").agg(" ".join, axis=1)).lower()
        for token in FORBIDDEN_TOKENS:
            if token in blob:
                raise RuntimeError(f"{name} contains forbidden carrier token '{token}'")


def prepare_public_frames(census, faa, asr):
    census = census.copy()
    census["county_fips"] = census["county_fips"].astype(str).str.zfill(5)
    census["population_2024"] = pd.to_numeric(census["population_2024"], errors="coerce").astype("Int64")

    faa = faa.copy()
    faa["county_fips"] = assign_nearest_county(faa, census)
    faa["data_source"] = faa.get("data_source", "FAA Digital Obstacle File (Public Domain)")

    asr = asr.copy()
    asr["county_fips"] = asr["county_fips"].astype(str).str.replace(r"\.0$", "", regex=True).str.zfill(5)
    valid = set(census["county_fips"])
    asr.loc[~asr["county_fips"].isin(valid), "county_fips"] = None
    asr["registration_number"] = asr["registration_number"].astype(str)
    return census, faa, asr


def export_tables(engine) -> None:
    csv_dir = EXPORT_DIR / "csv"
    parquet_dir = EXPORT_DIR / "parquet"
    csv_dir.mkdir(parents=True, exist_ok=True)
    parquet_dir.mkdir(parents=True, exist_ok=True)
    for name in EXPORT_OBJECTS:
        frame = pd.read_sql(f'SELECT * FROM {name}', engine)
        frame.to_csv(csv_dir / f"{name}.csv", index=False)
        frame.to_parquet(parquet_dir / f"{name}.parquet", index=False)
        print(f"Exported {name}: {len(frame)} rows")


def print_row_counts(engine) -> pd.DataFrame:
    rows = []
    with engine.connect() as conn:
        for name in EXPORT_OBJECTS:
            count = conn.execute(text(f"SELECT COUNT(*) FROM {name}")).scalar_one()
            rows.append({"object_name": name, "row_count": int(count)})
    counts = pd.DataFrame(rows)
    print(counts.to_string(index=False))
    EXPORT_DIR.mkdir(parents=True, exist_ok=True)
    counts.to_csv(EXPORT_DIR / "row_counts.csv", index=False)
    return counts


def main() -> None:
    engine = create_engine(db_url())
    print(f"Loading database at {engine.url.render_as_string(hide_password=True)}")

    census, faa, asr, source_mode = load_public_dimensions()
    census, faa, asr = prepare_public_frames(census, faa, asr)

    dates = build_date_dimension()
    markets = build_markets(census)
    vendors = build_vendors()
    technologies = build_technologies()
    ticket_types = build_ticket_types()
    sites, sectors = build_sites_and_sectors(asr, faa, markets)
    milestones, costs = build_milestones_and_costs(sites, faa, vendors)

    print("Generating synthetic weekly sector performance...")
    performance = build_weekly_performance(sectors, sites)
    usage = build_monthly_usage(markets)
    tickets = build_tickets(sites, sectors, vendors, ticket_types)
    outages = build_outages(sites)
    catalog = table_source_catalog()

    frames = {
        "dim_date": dates,
        "dim_geography": census[
            [
                "county_fips",
                "state_code",
                "county_name",
                "land_sq_mi",
                "latitude",
                "longitude",
                "population_2024",
                "data_source",
            ]
        ],
        "dim_tower_structure": faa[
            [
                "oas_code",
                "state_code",
                "city_name",
                "county_fips",
                "latitude",
                "longitude",
                "structure_type",
                "agl_height_ft",
                "amsl_height_ft",
                "lighting_code",
                "verification_status",
                "faa_action",
                "data_source",
            ]
        ],
        "dim_asr_structure": asr,
        "dim_market_coverage": markets,
        "dim_vendor": vendors,
        "dim_technology": technologies,
        "dim_site": sites[
            [
                "site_id",
                "site_name",
                "registration_number",
                "oas_code",
                "county_fips",
                "market_key",
                "state_code",
                "latitude",
                "longitude",
                "site_type",
                "landlord_category",
                "on_air_year",
                "record_class",
            ]
        ],
        "dim_sector": sectors,
        "dim_ticket_type": ticket_types,
        "fact_site_milestones": milestones,
        "fact_vendor_costs": costs,
        "fact_sector_performance_weekly": performance,
        "fact_market_usage_monthly": usage,
        "fact_noc_ticket": tickets,
        "fact_site_outage": outages,
        "meta_table_source": catalog,
    }
    assert_carrier_neutral(frames)

    print("Creating star-schema tables...")
    run_sql_file(engine, ROOT / "sql" / "schema.sql")

    for table in TABLES_IN_LOAD_ORDER:
        print(f"Loading {table} ({len(frames[table])} rows)...")
        copy_frame(engine, frames[table], table)

    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO meta_load_run (source_mode, notes) "
                "VALUES (:mode, :notes)"
            ),
            {
                "mode": source_mode,
                "notes": (
                    "Public FAA, FCC ASR, and Census attributes loaded when available. "
                    "Operational facts are synthetic. FCC BDC files were not used."
                ),
            },
        )
        print("Creating analytical views...")
    run_sql_file(engine, ROOT / "sql" / "views.sql")

    print("Loading hierarchical rollout and supply-chain model...")
    run_sql_file(engine, ROOT / "sql" / "hierarchy.sql")
    run_sql_file(engine, ROOT / "sql" / "hierarchy_seed.sql")
    sites_db = pd.read_sql(
        "SELECT site_id, site_type, latitude, longitude, registration_number, oas_code FROM dim_site",
        engine,
    )
    vendors_db = pd.read_sql("SELECT vendor_id, vendor_name FROM dim_vendor", engine)
    hierarchy = build_hierarchy(sites_db, vendors_db)
    assert_carrier_neutral(hierarchy)
    for table in HIERARCHY_TABLES:
        print(f"Loading {table} ({len(hierarchy[table])} rows)...")
        copy_frame(engine, hierarchy[table], table)
    run_sql_file(engine, ROOT / "sql" / "hierarchy_views.sql")
    EXPORT_OBJECTS.extend(name for name in HIERARCHY_EXPORTS if name not in EXPORT_OBJECTS)
    export_web_payload(engine, EXPORT_DIR / "web")

    print("Exporting CSV and Parquet for Power BI and Databricks...")
    export_tables(engine)
    print("Row counts:")
    print_row_counts(engine)
    print(f"Done. Source mode: {source_mode}")


if __name__ == "__main__":
    main()
