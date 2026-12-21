"""Deterministic synthetic operations data for SQL and Power BI practice."""

from __future__ import annotations

from datetime import datetime, timedelta

import numpy as np
import pandas as pd

RANDOM_SEED = 42
SITE_COUNT = 2800
PROJECT_COUNT = 2500
AS_OF = datetime(2026, 12, 15)


def build_date_dimension(start: str = "2023-01-01", end: str = "2027-12-31") -> pd.DataFrame:
    dates = pd.date_range(start, end, freq="D")
    iso = dates.isocalendar()
    return pd.DataFrame(
        {
            "date_key": dates.strftime("%Y%m%d").astype(int),
            "full_date": dates.date,
            "year": dates.year,
            "quarter": dates.quarter,
            "month": dates.month,
            "month_name": dates.strftime("%B"),
            "week_of_year": iso.week.astype(int),
            "day_of_month": dates.day,
            "day_of_week": dates.dayofweek + 1,
            "day_name": dates.strftime("%A"),
            "is_weekend": dates.dayofweek >= 5,
            "month_start_date": dates.to_period("M").to_timestamp().date,
        }
    )


def assign_nearest_county(points: pd.DataFrame, counties: pd.DataFrame) -> pd.Series:
    """Assign each lat/lon to the nearest Census county internal point."""
    plat = points["latitude"].to_numpy(dtype=float)
    plon = points["longitude"].to_numpy(dtype=float)
    clat = counties["latitude"].to_numpy(dtype=float)
    clon = counties["longitude"].to_numpy(dtype=float)
    fips = counties["county_fips"].astype(str).str.zfill(5).to_numpy()
    out = np.empty(len(points), dtype=object)
    # Chunk to keep the distance matrix small.
    step = 2000
    for i in range(0, len(points), step):
        sl = slice(i, min(i + step, len(points)))
        dlat = plat[sl, None] - clat[None, :]
        # Equirectangular approximation is enough for county assignment.
        dlon = (plon[sl, None] - clon[None, :]) * np.cos(np.radians(plat[sl, None]))
        idx = np.argmin(dlat * dlat + dlon * dlon, axis=1)
        out[sl] = fips[idx]
    return pd.Series(out, index=points.index)


def build_markets(census: pd.DataFrame) -> pd.DataFrame:
    pop = census["population_2024"].fillna(0).astype(int)
    tier = np.where(pop >= 500_000, "Tier 1 Metro", np.where(pop >= 100_000, "Tier 2 Suburban", "Tier 3 Rural"))
    # Synthetic advertised-speed overlay. Not FCC BDC measurements.
    dl = np.where(tier == "Tier 1 Metro", 1000, np.where(tier == "Tier 2 Suburban", 300, 100))
    ul = np.where(tier == "Tier 1 Metro", 200, np.where(tier == "Tier 2 Suburban", 50, 20))
    markets = census[["state_code", "county_fips", "county_name", "population_2024"]].copy()
    markets.insert(0, "market_key", np.arange(1, len(markets) + 1))
    markets["technology_code"] = "SYN-MOBILE"
    markets["max_download_mbps"] = dl
    markets["max_upload_mbps"] = ul
    markets["market_tier"] = tier
    markets["low_latency_flag"] = markets["market_tier"] != "Tier 3 Rural"
    markets["data_source"] = (
        "County geography and population: US Census Bureau. "
        "Speed tier overlay: synthetic practice values, not FCC BDC."
    )
    return markets[
        [
            "market_key",
            "state_code",
            "county_fips",
            "county_name",
            "technology_code",
            "max_download_mbps",
            "max_upload_mbps",
            "low_latency_flag",
            "market_tier",
            "population_2024",
            "data_source",
        ]
    ]


def build_vendors() -> pd.DataFrame:
    rows = [
        ("VND-101", "Lone Star Tower & Civil LLC", "Full Turnkey GC", "TX / OK", 45, 5.00),
        ("VND-102", "Red River Rigging & Crane", "Heavy Lift Aggregator", "Multi-State", 30, 5.00),
        ("VND-103", "Bayou Wireless Infrastructure", "Full Turnkey GC", "LA / AR / TX", 50, 5.00),
        ("VND-104", "Apex RAN Field Services", "Tiger Team / Modernization", "Multi-State", 35, 5.00),
        ("VND-105", "Heartland Site Acquisitions", "Civil & Backhaul", "OK / AR", 60, 5.00),
        ("VND-106", "Prairie Fiber & Power", "Power and Fiber", "TX / OK / AR", 40, 4.50),
        ("VND-107", "Gulf Coast Commissioning", "Integration", "LA / TX", 28, 5.00),
        ("VND-108", "Metroplex Maintenance Co", "Break-Fix", "TX", 14, 3.00),
    ]
    return pd.DataFrame(
        rows,
        columns=[
            "vendor_id",
            "vendor_name",
            "specialty_tier",
            "region_coverage",
            "contract_sla_days",
            "pass_through_cap_pct",
        ],
    ).assign(record_class="synthetic")


def build_technologies() -> pd.DataFrame:
    rows = [
        (1, "LTE Band 12", "LTE", "B12", "FDD"),
        (2, "LTE Band 66", "LTE", "B66", "FDD"),
        (3, "LTE Band 2", "LTE", "B2", "FDD"),
        (4, "5G NR n71", "5G", "n71", "FDD"),
        (5, "5G NR n41", "5G", "n41", "TDD"),
        (6, "5G NR n77", "5G", "n77", "TDD"),
    ]
    return pd.DataFrame(
        rows,
        columns=["technology_key", "technology_name", "radio_generation", "band_label", "duplex"],
    ).assign(record_class="synthetic")


def build_ticket_types() -> pd.DataFrame:
    rows = [
        (1, "Sector Down", "Critical", 4),
        (2, "High Drop Rate", "Major", 8),
        (3, "VSWR / Antenna", "Major", 24),
        (4, "Backhaul Degraded", "Major", 12),
        (5, "Power Alarm", "Critical", 6),
        (6, "Performance Review", "Minor", 72),
    ]
    return pd.DataFrame(
        rows,
        columns=["ticket_type_key", "ticket_type", "default_severity", "sla_hours"],
    ).assign(record_class="synthetic")


def _nearest_oas(sites: pd.DataFrame, towers: pd.DataFrame) -> pd.Series:
    """Attach the nearest FAA obstacle id within the same state."""
    result = pd.Series(index=sites.index, dtype=object)
    for state, site_grp in sites.groupby("state_code"):
        tower_grp = towers[towers["state_code"] == state]
        if tower_grp.empty:
            tower_grp = towers
        tlat = tower_grp["latitude"].to_numpy(float)
        tlon = tower_grp["longitude"].to_numpy(float)
        oas = tower_grp["oas_code"].astype(str).to_numpy()
        slat = site_grp["latitude"].to_numpy(float)
        slon = site_grp["longitude"].to_numpy(float)
        chosen = []
        step = 400
        for i in range(0, len(site_grp), step):
            sl = slice(i, min(i + step, len(site_grp)))
            dlat = slat[sl, None] - tlat[None, :]
            dlon = (slon[sl, None] - tlon[None, :]) * np.cos(np.radians(slat[sl, None]))
            idx = np.argmin(dlat * dlat + dlon * dlon, axis=1)
            chosen.extend(oas[idx].tolist())
        result.loc[site_grp.index] = chosen
    return result


def build_sites_and_sectors(
    asr: pd.DataFrame,
    towers: pd.DataFrame,
    markets: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    rng = np.random.default_rng(RANDOM_SEED)
    constructed = asr[asr["status_code"].astype(str).str.strip() == "C"].copy()
    if constructed.empty:
        constructed = asr.copy()
    constructed = constructed.dropna(subset=["latitude", "longitude", "county_fips"])
    constructed["county_fips"] = constructed["county_fips"].astype(str).str.zfill(5)
    valid_fips = set(markets["county_fips"].astype(str).str.zfill(5))
    constructed = constructed[constructed["county_fips"].isin(valid_fips)]
    n = min(SITE_COUNT, len(constructed))
    sample = constructed.sample(n=n, random_state=RANDOM_SEED).reset_index(drop=True)

    market_by_fips = markets.set_index(markets["county_fips"].astype(str).str.zfill(5))["market_key"]
    sites = pd.DataFrame(
        {
            "site_id": [f"SYN-SITE-{i:06d}" for i in range(1, n + 1)],
            "site_name": [f"Practice Site {i:04d}" for i in range(1, n + 1)],
            "registration_number": sample["registration_number"].astype(str),
            "county_fips": sample["county_fips"],
            "state_code": sample["state_code"],
            "latitude": sample["latitude"].astype(float).round(6),
            "longitude": sample["longitude"].astype(float).round(6),
            "site_type": rng.choice(["Macro", "Macro", "Macro", "Small Cell"], size=n),
            "landlord_category": rng.choice(
                ["Tower company", "Municipal", "Utility", "Private land"],
                size=n,
                p=[0.55, 0.10, 0.15, 0.20],
            ),
            "on_air_year": rng.integers(2016, 2026, size=n),
            "record_class": "synthetic",
        }
    )
    sites["market_key"] = sites["county_fips"].map(market_by_fips).astype(int)
    sites["oas_code"] = _nearest_oas(sites, towers)

    tech = build_technologies()
    sector_rows = []
    sid = 1
    for site in sites.itertuples(index=False):
        n_sectors = 1 if site.site_type == "Small Cell" else 3
        base_az = int(rng.integers(0, 120))
        for k in range(n_sectors):
            tech_key = int(rng.choice(tech["technology_key"], p=[0.12, 0.16, 0.12, 0.22, 0.20, 0.18]))
            height = int(rng.integers(40, 180))
            sector_rows.append(
                {
                    "sector_id": f"SYN-SEC-{sid:07d}",
                    "site_id": site.site_id,
                    "sector_number": k + 1,
                    "azimuth_deg": (base_az + k * (360 // n_sectors)) % 360,
                    "technology_key": tech_key,
                    "antenna_height_ft": height,
                    "electrical_tilt_deg": round(float(rng.uniform(0, 8)), 1),
                    "record_class": "synthetic",
                }
            )
            sid += 1
    return sites, pd.DataFrame(sector_rows)


def build_milestones_and_costs(
    sites: pd.DataFrame,
    towers: pd.DataFrame,
    vendors: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    rng = np.random.default_rng(RANDOM_SEED)
    n = min(PROJECT_COUNT, len(sites))
    chosen = sites.sample(n=n, random_state=RANDOM_SEED).reset_index(drop=True)
    tower_height = towers.set_index("oas_code")["agl_height_ft"]

    scopes = ["5G Macro Upgrade", "New Collocation", "RAN Modernization", "Microwave Backhaul"]
    equip_base_cost = {
        "Basic Manlift": 1800.0,
        "100-ft Manlift": 3400.0,
        "125-ft Manlift": 5200.0,
        "40-Ton Crane": 8500.0,
        "80-Ton Crane": 14500.0,
    }
    delays = [
        "Jurisdiction Permitting",
        "Weather / High Wind",
        "Crane Mobilization",
        "Material Backorder",
        "COP Revision",
    ]
    gc_pool = vendors[vendors["specialty_tier"] != "Heavy Lift Aggregator"].reset_index(drop=True)

    milestones = []
    costs = []
    cost_id = 1
    base_start = datetime(2024, 6, 1)

    for i, row in chosen.iterrows():
        proj_id = f"SYN-PRJ-{row['state_code']}-{20000 + i}"
        gc = gc_pool.sample(1, random_state=RANDOM_SEED + i).iloc[0]
        scope = str(rng.choice(scopes, p=[0.45, 0.25, 0.20, 0.10]))
        height = int(tower_height.get(row["oas_code"], 150) or 150)
        if height >= 280:
            equip = str(rng.choice(["125-ft Manlift", "40-Ton Crane", "80-Ton Crane"], p=[0.25, 0.45, 0.30]))
        elif height >= 160:
            equip = str(rng.choice(["100-ft Manlift", "125-ft Manlift", "40-Ton Crane"], p=[0.45, 0.35, 0.20]))
        else:
            equip = str(rng.choice(["Basic Manlift", "100-ft Manlift"], p=[0.60, 0.40]))

        ntp_dt = base_start + timedelta(days=int(rng.integers(0, 900)))
        cx_start_dt = ntp_dt + timedelta(days=int(rng.integers(5, 22)))
        planned_days = int(gc["contract_sla_days"])
        variance_days = int(rng.normal(loc=-2, scale=12))
        actual_days = max(14, planned_days + variance_days)
        on_air_dt = ntp_dt + timedelta(days=actual_days)
        cop_dt = on_air_dt + timedelta(days=int(rng.integers(3, 14)))

        if on_air_dt > AS_OF:
            sla_status = "In Progress"
            on_air_val = None
            cop_val = None
            actual_val = None
            delay_reason = None
        else:
            on_air_val = on_air_dt.date()
            cop_val = cop_dt.date()
            actual_val = actual_days
            if actual_days > planned_days:
                sla_status = "SLA Breach"
                delay_reason = str(rng.choice(delays, p=[0.30, 0.20, 0.25, 0.15, 0.10]))
            else:
                sla_status = "On Track"
                delay_reason = None

        milestones.append(
            {
                "project_id": proj_id,
                "site_id": row["site_id"],
                "oas_code": row["oas_code"],
                "market_key": int(row["market_key"]),
                "gc_vendor_id": gc["vendor_id"],
                "project_scope": scope,
                "equipment_tier": equip,
                "ntp_date": ntp_dt.date(),
                "cx_start_date": cx_start_dt.date(),
                "on_air_date": on_air_val,
                "closeout_approved_date": cop_val,
                "planned_cycle_days": planned_days,
                "actual_cycle_days": actual_val,
                "sla_status": sla_status,
                "delay_reason_category": delay_reason,
                "record_class": "synthetic",
            }
        )

        base_budget = round(float(rng.uniform(18000, 42000)), 2)
        base_actual = round(base_budget * float(rng.uniform(0.95, 1.08)), 2)
        crane_budget = equip_base_cost[equip]
        crane_actual = round(crane_budget * float(rng.uniform(0.90, 1.25)), 2)
        cap_pct = float(gc["pass_through_cap_pct"]) / 100.0
        lines = [
            (gc["vendor_id"], "Base Civil & Tower Labor", base_budget, base_actual, cx_start_dt + timedelta(days=15)),
            ("VND-102", f"Equipment Actual ({equip})", crane_budget, crane_actual, cx_start_dt + timedelta(days=18)),
            (
                gc["vendor_id"],
                "Pass-Through Fee (5% Cap)",
                round(crane_budget * cap_pct, 2),
                round(crane_actual * cap_pct, 2),
                cx_start_dt + timedelta(days=18),
            ),
        ]
        for vendor_id, category, budget, actual, invoice_dt in lines:
            costs.append(
                {
                    "cost_id": cost_id,
                    "project_id": proj_id,
                    "vendor_id": vendor_id,
                    "cost_category": category,
                    "budgeted_amount": budget,
                    "actual_billed_amount": actual,
                    "variance_amount": round(actual - budget, 2),
                    "invoice_date": invoice_dt.date(),
                    "record_class": "synthetic",
                }
            )
            cost_id += 1

    return pd.DataFrame(milestones), pd.DataFrame(costs)


def build_weekly_performance(sectors: pd.DataFrame, sites: pd.DataFrame) -> pd.DataFrame:
    rng = np.random.default_rng(RANDOM_SEED + 11)
    weeks = pd.date_range("2025-12-22", "2026-12-14", freq="W-MON")
    site_tier = sites.set_index("site_id")["site_type"]
    rows = []
    perf_id = 1
    # Pre-draw site quality so weekly series are correlated.
    site_quality = {
        site_id: float(rng.normal(0, 1))
        for site_id in sectors["site_id"].unique()
    }
    for sector in sectors.itertuples(index=False):
        quality = site_quality[sector.site_id]
        small = site_tier.get(sector.site_id) == "Small Cell"
        for week in weeks:
            seasonal = 1.0 + 0.08 * np.sin(2 * np.pi * week.dayofyear / 365.0)
            availability = float(np.clip(rng.normal(99.55 + 0.15 * quality, 0.25), 96.5, 100.0))
            dl = float(np.clip(rng.normal((45 if small else 85) + 8 * quality, 12) * seasonal, 5, 400))
            ul = float(np.clip(dl * rng.uniform(0.12, 0.28), 1, 80))
            util = float(np.clip(rng.normal(48 + 6 * seasonal, 10), 5, 95))
            rrc = float(np.clip(rng.normal(99.2, 0.3), 95, 100))
            drop = float(np.clip(rng.normal(0.45 - 0.05 * quality, 0.12), 0.05, 3.5))
            users = int(max(5, rng.normal(40 if small else 90, 20) * seasonal))
            traffic = round(float(max(1.0, users * dl * rng.uniform(0.04, 0.09))), 2)
            rows.append(
                {
                    "performance_id": perf_id,
                    "sector_id": sector.sector_id,
                    "site_id": sector.site_id,
                    "week_start_date": week.date(),
                    "date_key": int(week.strftime("%Y%m%d")),
                    "availability_pct": round(availability, 3),
                    "dl_throughput_mbps": round(dl, 2),
                    "ul_throughput_mbps": round(ul, 2),
                    "prb_utilization_pct": round(util, 2),
                    "rrc_setup_success_pct": round(rrc, 3),
                    "drop_rate_pct": round(drop, 3),
                    "avg_connected_users": users,
                    "traffic_gb": traffic,
                    "record_class": "synthetic",
                }
            )
            perf_id += 1
    return pd.DataFrame(rows)


def build_monthly_usage(markets: pd.DataFrame) -> pd.DataFrame:
    rng = np.random.default_rng(RANDOM_SEED + 21)
    months = pd.date_range("2024-01-01", "2026-11-01", freq="MS")
    rows = []
    usage_id = 1
    for market in markets.itertuples(index=False):
        pop = int(market.population_2024 or 0)
        # Synthetic penetration, not a real carrier share.
        base_subs = max(200, int(pop * float(rng.uniform(0.18, 0.34))))
        prepaid = round(float(rng.uniform(0.12, 0.38)), 3)
        for i, month in enumerate(months):
            growth = 1.0 + 0.004 * i
            season = 1.0 + 0.05 * np.sin(2 * np.pi * month.month / 12.0)
            subs = int(base_subs * growth * float(rng.uniform(0.98, 1.02)))
            gb = float(np.clip(rng.normal(18.5, 2.0) * season, 8, 40))
            traffic_tb = round(subs * gb / 1024.0, 3)
            mou = round(subs * float(rng.uniform(180, 320)) / 1_000_000.0, 3)
            rows.append(
                {
                    "usage_id": usage_id,
                    "county_fips": str(market.county_fips).zfill(5),
                    "market_key": int(market.market_key),
                    "month_start_date": month.date(),
                    "date_key": int(month.strftime("%Y%m%d")),
                    "synthetic_subscribers": subs,
                    "synthetic_prepaid_share": prepaid,
                    "traffic_tb": traffic_tb,
                    "avg_gb_per_subscriber": round(gb, 2),
                    "voice_mou_millions": mou,
                    "record_class": "synthetic",
                }
            )
            usage_id += 1
    return pd.DataFrame(rows)


def build_tickets(sites: pd.DataFrame, sectors: pd.DataFrame, vendors: pd.DataFrame, ticket_types: pd.DataFrame) -> pd.DataFrame:
    rng = np.random.default_rng(RANDOM_SEED + 31)
    n = 18000
    site_sample = sites.sample(n=n, replace=True, random_state=RANDOM_SEED).reset_index(drop=True)
    sectors_by_site = sectors.groupby("site_id")["sector_id"].apply(list).to_dict()
    type_rows = ticket_types.to_dict("records")
    vendor_ids = vendors["vendor_id"].tolist()
    start = datetime(2025, 1, 1)
    rows = []
    for i in range(n):
        site = site_sample.iloc[i]
        ttype = type_rows[int(rng.integers(0, len(type_rows)))]
        opened = start + timedelta(hours=int(rng.integers(0, 24 * 700)))
        sector_ids = sectors_by_site.get(site["site_id"], [None])
        sector_id = sector_ids[int(rng.integers(0, len(sector_ids)))]
        # Recent tickets may still be open; older tickets are closed.
        age_days = (AS_OF - opened).days
        if age_days <= 14 and rng.random() < 0.35:
            status = "Open" if rng.random() < 0.6 else "In Progress"
            closed = None
            resolve = None
            sla_met = None
        else:
            status = "Closed"
            resolve = float(max(0.4, rng.lognormal(mean=1.6, sigma=0.7)))
            closed = opened + timedelta(hours=resolve)
            sla_met = resolve <= float(ttype["sla_hours"])
        rows.append(
            {
                "ticket_id": f"SYN-TKT-{i+1:06d}",
                "site_id": site["site_id"],
                "sector_id": sector_id,
                "county_fips": site["county_fips"],
                "ticket_type_key": int(ttype["ticket_type_key"]),
                "vendor_id": vendor_ids[int(rng.integers(0, len(vendor_ids)))],
                "opened_at": opened,
                "closed_at": closed,
                "severity": ttype["default_severity"],
                "status": status,
                "sla_hours": int(ttype["sla_hours"]),
                "resolve_hours": None if resolve is None else round(resolve, 2),
                "sla_met": sla_met,
                "record_class": "synthetic",
            }
        )
    return pd.DataFrame(rows)


def build_outages(sites: pd.DataFrame) -> pd.DataFrame:
    rng = np.random.default_rng(RANDOM_SEED + 41)
    n = 2400
    sample = sites.sample(n=n, replace=True, random_state=99).reset_index(drop=True)
    causes = ["Power", "Fiber cut", "Radio hardware", "Weather", "Planned maintenance", "Unknown"]
    start = datetime(2025, 1, 1)
    rows = []
    for i, site in sample.iterrows():
        started = start + timedelta(minutes=int(rng.integers(0, 60 * 24 * 700)))
        duration = int(max(8, rng.lognormal(mean=4.2, sigma=0.7)))
        ended = started + timedelta(minutes=duration)
        if ended > AS_OF:
            ended_val = None
            duration_val = None
        else:
            ended_val = ended
            duration_val = duration
        rows.append(
            {
                "outage_id": f"SYN-OUT-{i+1:06d}",
                "site_id": site["site_id"],
                "county_fips": site["county_fips"],
                "started_at": started,
                "ended_at": ended_val,
                "duration_minutes": duration_val,
                "cause_category": str(rng.choice(causes, p=[0.28, 0.18, 0.22, 0.14, 0.10, 0.08])),
                "customers_affected_synthetic": int(max(0, rng.normal(400, 180))),
                "record_class": "synthetic",
            }
        )
    return pd.DataFrame(rows)


def table_source_catalog() -> pd.DataFrame:
    rows = [
        ("dim_date", "1 row per calendar day", "synthetic", "Generated calendar", "Practice date dimension covering 2023-2027."),
        ("dim_geography", "1 row per county", "public", "US Census Bureau 2024 county gazetteer and 2024 population estimates", "TX, OK, LA, and AR counties."),
        ("dim_tower_structure", "1 row per FAA obstacle", "public", "FAA Daily Digital Obstacle File", "Tower-like obstacle types in the four-state practice region. County is derived from the nearest Census county internal point."),
        ("dim_asr_structure", "1 row per ASR registration", "public", "FCC Antenna Structure Registration complete file r_tower.zip", "Coordinates from CO.dat. Contact names, phones, emails, and street addresses are omitted."),
        ("dim_market_coverage", "1 row per county", "mixed", "Census geography plus synthetic speed overlay", "FCC BDC and Form 477 county files returned HTTP 403 during the build, so advertised speeds are labeled synthetic."),
        ("dim_vendor", "1 row per vendor", "synthetic", "Generated vendor roster", "Fictional vendors for SLA and cost practice."),
        ("dim_technology", "1 row per radio technology", "synthetic", "Generated technology list", "Public 3GPP band labels used as practice attributes."),
        ("dim_site", "1 row per practice site", "synthetic", "Synthetic sites placed on public ASR coordinates", "Site identifiers and names are synthetic. registration_number points at a public ASR structure."),
        ("dim_sector", "1 row per sector", "synthetic", "Generated sectors", "Typically 3 sectors per macro site."),
        ("dim_ticket_type", "1 row per ticket type", "synthetic", "Generated ticket taxonomy", "NOC practice categories."),
        ("fact_site_milestones", "1 row per project", "synthetic", "Generated rollout milestones", "Schedule, SLA, and delay reason are synthetic."),
        ("fact_vendor_costs", "1 row per cost line", "synthetic", "Generated vendor invoices", "Budget, billed amount, and crane pass-through are synthetic."),
        ("fact_sector_performance_weekly", "1 row per sector per week", "synthetic", "Generated radio KPIs", "Availability, throughput, drop rate, and traffic are synthetic."),
        ("fact_market_usage_monthly", "1 row per county per month", "synthetic", "Generated usage aggregates", "Subscriber counts are synthetic aggregates, not customer records."),
        ("fact_noc_ticket", "1 row per ticket", "synthetic", "Generated NOC tickets", "No customer identifiers."),
        ("fact_site_outage", "1 row per outage", "synthetic", "Generated outages", "Affected-customer counts are synthetic aggregates."),
        ("meta_table_source", "1 row per table", "mixed", "Loader catalog", "Documents the source of every table."),
        ("meta_load_run", "1 row per load", "mixed", "Loader run log", "Records whether public files were downloaded, vendored, or replaced by fallback."),
    ]
    return pd.DataFrame(rows, columns=["table_name", "grain", "record_class", "source_name", "notes"])
