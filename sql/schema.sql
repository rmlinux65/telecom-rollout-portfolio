-- Synthetic wireless infrastructure practice database.
-- Public dimensions keep their published identifiers.
-- Operational facts are synthetic and labeled as such.

DROP VIEW IF EXISTS vw_ticket_sla CASCADE;
DROP VIEW IF EXISTS vw_market_rollout_and_usage CASCADE;
DROP VIEW IF EXISTS vw_site_performance_monthly CASCADE;
DROP VIEW IF EXISTS vw_executive_rollout_summary CASCADE;
DROP VIEW IF EXISTS vw_vendor_sla_and_crane_variance CASCADE;

DROP TABLE IF EXISTS fact_site_outage CASCADE;
DROP TABLE IF EXISTS fact_noc_ticket CASCADE;
DROP TABLE IF EXISTS fact_market_usage_monthly CASCADE;
DROP TABLE IF EXISTS fact_sector_performance_weekly CASCADE;
DROP TABLE IF EXISTS fact_vendor_costs CASCADE;
DROP TABLE IF EXISTS fact_site_milestones CASCADE;
DROP TABLE IF EXISTS dim_sector CASCADE;
DROP TABLE IF EXISTS dim_site CASCADE;
DROP TABLE IF EXISTS dim_ticket_type CASCADE;
DROP TABLE IF EXISTS dim_technology CASCADE;
DROP TABLE IF EXISTS dim_vendor CASCADE;
DROP TABLE IF EXISTS dim_market_coverage CASCADE;
DROP TABLE IF EXISTS dim_asr_structure CASCADE;
DROP TABLE IF EXISTS dim_tower_structure CASCADE;
DROP TABLE IF EXISTS dim_geography CASCADE;
DROP TABLE IF EXISTS dim_date CASCADE;
DROP TABLE IF EXISTS meta_table_source CASCADE;
DROP TABLE IF EXISTS meta_load_run CASCADE;

CREATE TABLE meta_load_run (
    load_id SERIAL PRIMARY KEY,
    loaded_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    source_mode VARCHAR(40) NOT NULL,
    notes TEXT NOT NULL
);

CREATE TABLE meta_table_source (
    table_name VARCHAR(80) PRIMARY KEY,
    grain VARCHAR(120) NOT NULL,
    record_class VARCHAR(20) NOT NULL, -- public | synthetic | mixed
    source_name TEXT NOT NULL,
    notes TEXT NOT NULL
);

CREATE TABLE dim_date (
    date_key INTEGER PRIMARY KEY,          -- YYYYMMDD
    full_date DATE NOT NULL UNIQUE,
    year INTEGER NOT NULL,
    quarter INTEGER NOT NULL,
    month INTEGER NOT NULL,
    month_name VARCHAR(12) NOT NULL,
    week_of_year INTEGER NOT NULL,
    day_of_month INTEGER NOT NULL,
    day_of_week INTEGER NOT NULL,          -- 1=Monday .. 7=Sunday
    day_name VARCHAR(12) NOT NULL,
    is_weekend BOOLEAN NOT NULL,
    month_start_date DATE NOT NULL
);

CREATE TABLE dim_geography (
    county_fips CHAR(5) PRIMARY KEY,
    state_code CHAR(2) NOT NULL,
    county_name VARCHAR(80) NOT NULL,
    land_sq_mi NUMERIC(12,3),
    latitude NUMERIC(9,6),
    longitude NUMERIC(9,6),
    population_2024 INTEGER,
    data_source TEXT NOT NULL
);

-- Real public FAA Digital Obstacle File structures (tower-like types).
CREATE TABLE dim_tower_structure (
    oas_code VARCHAR(30) PRIMARY KEY,
    state_code CHAR(2) NOT NULL,
    city_name VARCHAR(100),
    county_fips CHAR(5) REFERENCES dim_geography(county_fips),
    latitude DECIMAL(9,6) NOT NULL,
    longitude DECIMAL(9,6) NOT NULL,
    structure_type VARCHAR(50),
    agl_height_ft INTEGER,
    amsl_height_ft INTEGER,
    lighting_code VARCHAR(20),
    verification_status VARCHAR(30),
    faa_action VARCHAR(10),
    data_source VARCHAR(80) DEFAULT 'FAA Digital Obstacle File (Public Domain)'
);

-- Real public FCC Antenna Structure Registration records.
-- Contact names, phone numbers, emails, and street addresses are intentionally omitted.
CREATE TABLE dim_asr_structure (
    registration_number VARCHAR(12) PRIMARY KEY,
    unique_system_identifier VARCHAR(20),
    state_code CHAR(2) NOT NULL,
    city_name VARCHAR(80),
    county_fips CHAR(5) REFERENCES dim_geography(county_fips),
    latitude DECIMAL(9,6) NOT NULL,
    longitude DECIMAL(9,6) NOT NULL,
    structure_type VARCHAR(20),
    status_code CHAR(1),
    height_agl_ft INTEGER,
    ground_elevation_ft INTEGER,
    overall_agl_ft INTEGER,
    overall_amsl_ft INTEGER,
    date_constructed DATE,
    data_source TEXT NOT NULL
);

-- County market dimension. Geography and population are public.
-- Advertised-speed fields are a labeled synthetic overlay because FCC BDC
-- downloads were not reachable from the build environment.
CREATE TABLE dim_market_coverage (
    market_key INTEGER PRIMARY KEY,
    state_code CHAR(2) NOT NULL,
    county_fips CHAR(5) NOT NULL UNIQUE REFERENCES dim_geography(county_fips),
    county_name VARCHAR(80),
    technology_code VARCHAR(20),
    max_download_mbps INTEGER,
    max_upload_mbps INTEGER,
    low_latency_flag BOOLEAN,
    market_tier VARCHAR(20),
    population_2024 INTEGER,
    data_source TEXT NOT NULL
);

CREATE TABLE dim_vendor (
    vendor_id VARCHAR(15) PRIMARY KEY,
    vendor_name VARCHAR(100) NOT NULL,
    specialty_tier VARCHAR(50) NOT NULL,
    region_coverage VARCHAR(50) NOT NULL,
    contract_sla_days INTEGER NOT NULL,
    pass_through_cap_pct DECIMAL(5,2) NOT NULL,
    record_class VARCHAR(20) NOT NULL DEFAULT 'synthetic'
);

CREATE TABLE dim_technology (
    technology_key INTEGER PRIMARY KEY,
    technology_name VARCHAR(40) NOT NULL,
    radio_generation VARCHAR(10) NOT NULL,
    band_label VARCHAR(20) NOT NULL,
    duplex VARCHAR(10) NOT NULL,
    record_class VARCHAR(20) NOT NULL DEFAULT 'synthetic'
);

CREATE TABLE dim_site (
    site_id VARCHAR(20) PRIMARY KEY,
    site_name VARCHAR(80) NOT NULL,
    registration_number VARCHAR(12) REFERENCES dim_asr_structure(registration_number),
    oas_code VARCHAR(30) REFERENCES dim_tower_structure(oas_code),
    county_fips CHAR(5) REFERENCES dim_geography(county_fips),
    market_key INTEGER REFERENCES dim_market_coverage(market_key),
    state_code CHAR(2) NOT NULL,
    latitude DECIMAL(9,6) NOT NULL,
    longitude DECIMAL(9,6) NOT NULL,
    site_type VARCHAR(30) NOT NULL,
    landlord_category VARCHAR(40) NOT NULL,
    on_air_year INTEGER,
    record_class VARCHAR(20) NOT NULL DEFAULT 'synthetic'
);

CREATE TABLE dim_sector (
    sector_id VARCHAR(24) PRIMARY KEY,
    site_id VARCHAR(20) NOT NULL REFERENCES dim_site(site_id),
    sector_number INTEGER NOT NULL,
    azimuth_deg INTEGER NOT NULL,
    technology_key INTEGER NOT NULL REFERENCES dim_technology(technology_key),
    antenna_height_ft INTEGER,
    electrical_tilt_deg NUMERIC(4,1),
    record_class VARCHAR(20) NOT NULL DEFAULT 'synthetic'
);

CREATE TABLE dim_ticket_type (
    ticket_type_key INTEGER PRIMARY KEY,
    ticket_type VARCHAR(40) NOT NULL,
    default_severity VARCHAR(20) NOT NULL,
    sla_hours INTEGER NOT NULL,
    record_class VARCHAR(20) NOT NULL DEFAULT 'synthetic'
);

-- Grain: 1 row per synthetic site build or upgrade project.
CREATE TABLE fact_site_milestones (
    project_id VARCHAR(20) PRIMARY KEY,
    site_id VARCHAR(20) REFERENCES dim_site(site_id),
    oas_code VARCHAR(30) REFERENCES dim_tower_structure(oas_code),
    market_key INTEGER REFERENCES dim_market_coverage(market_key),
    gc_vendor_id VARCHAR(15) REFERENCES dim_vendor(vendor_id),
    project_scope VARCHAR(50) NOT NULL,
    equipment_tier VARCHAR(40) NOT NULL,
    ntp_date DATE NOT NULL,
    cx_start_date DATE NOT NULL,
    on_air_date DATE,
    closeout_approved_date DATE,
    planned_cycle_days INTEGER NOT NULL,
    actual_cycle_days INTEGER,
    sla_status VARCHAR(20) NOT NULL,
    delay_reason_category VARCHAR(50),
    record_class VARCHAR(20) NOT NULL DEFAULT 'synthetic'
);

-- Grain: 1 row per cost category per project.
CREATE TABLE fact_vendor_costs (
    cost_id INTEGER PRIMARY KEY,
    project_id VARCHAR(20) REFERENCES fact_site_milestones(project_id),
    vendor_id VARCHAR(15) REFERENCES dim_vendor(vendor_id),
    cost_category VARCHAR(60) NOT NULL,
    budgeted_amount DECIMAL(12,2) NOT NULL,
    actual_billed_amount DECIMAL(12,2) NOT NULL,
    variance_amount DECIMAL(12,2) NOT NULL,
    invoice_date DATE NOT NULL,
    record_class VARCHAR(20) NOT NULL DEFAULT 'synthetic'
);

-- Grain: 1 row per sector per week. Synthetic radio KPIs.
CREATE TABLE fact_sector_performance_weekly (
    performance_id BIGINT PRIMARY KEY,
    sector_id VARCHAR(24) NOT NULL REFERENCES dim_sector(sector_id),
    site_id VARCHAR(20) NOT NULL REFERENCES dim_site(site_id),
    week_start_date DATE NOT NULL,
    date_key INTEGER NOT NULL REFERENCES dim_date(date_key),
    availability_pct NUMERIC(6,3) NOT NULL,
    dl_throughput_mbps NUMERIC(8,2) NOT NULL,
    ul_throughput_mbps NUMERIC(8,2) NOT NULL,
    prb_utilization_pct NUMERIC(6,2) NOT NULL,
    rrc_setup_success_pct NUMERIC(6,3) NOT NULL,
    drop_rate_pct NUMERIC(6,3) NOT NULL,
    avg_connected_users INTEGER NOT NULL,
    traffic_gb NUMERIC(12,2) NOT NULL,
    record_class VARCHAR(20) NOT NULL DEFAULT 'synthetic'
);

-- Grain: 1 row per county per month. Synthetic usage aggregates, not subscriber records.
CREATE TABLE fact_market_usage_monthly (
    usage_id INTEGER PRIMARY KEY,
    county_fips CHAR(5) NOT NULL REFERENCES dim_geography(county_fips),
    market_key INTEGER NOT NULL REFERENCES dim_market_coverage(market_key),
    month_start_date DATE NOT NULL,
    date_key INTEGER NOT NULL REFERENCES dim_date(date_key),
    synthetic_subscribers INTEGER NOT NULL,
    synthetic_prepaid_share NUMERIC(5,3) NOT NULL,
    traffic_tb NUMERIC(12,3) NOT NULL,
    avg_gb_per_subscriber NUMERIC(8,2) NOT NULL,
    voice_mou_millions NUMERIC(10,3) NOT NULL,
    record_class VARCHAR(20) NOT NULL DEFAULT 'synthetic'
);

-- Grain: 1 row per synthetic network operations ticket.
CREATE TABLE fact_noc_ticket (
    ticket_id VARCHAR(20) PRIMARY KEY,
    site_id VARCHAR(20) REFERENCES dim_site(site_id),
    sector_id VARCHAR(24) REFERENCES dim_sector(sector_id),
    county_fips CHAR(5) REFERENCES dim_geography(county_fips),
    ticket_type_key INTEGER NOT NULL REFERENCES dim_ticket_type(ticket_type_key),
    vendor_id VARCHAR(15) REFERENCES dim_vendor(vendor_id),
    opened_at TIMESTAMP NOT NULL,
    closed_at TIMESTAMP,
    severity VARCHAR(20) NOT NULL,
    status VARCHAR(20) NOT NULL,
    sla_hours INTEGER NOT NULL,
    resolve_hours NUMERIC(8,2),
    sla_met BOOLEAN,
    record_class VARCHAR(20) NOT NULL DEFAULT 'synthetic'
);

-- Grain: 1 row per synthetic site outage.
CREATE TABLE fact_site_outage (
    outage_id VARCHAR(20) PRIMARY KEY,
    site_id VARCHAR(20) NOT NULL REFERENCES dim_site(site_id),
    county_fips CHAR(5) REFERENCES dim_geography(county_fips),
    started_at TIMESTAMP NOT NULL,
    ended_at TIMESTAMP,
    duration_minutes INTEGER,
    cause_category VARCHAR(40) NOT NULL,
    customers_affected_synthetic INTEGER NOT NULL,
    record_class VARCHAR(20) NOT NULL DEFAULT 'synthetic'
);

CREATE INDEX idx_tower_state ON dim_tower_structure(state_code);
CREATE INDEX idx_tower_county ON dim_tower_structure(county_fips);
CREATE INDEX idx_asr_state ON dim_asr_structure(state_code);
CREATE INDEX idx_asr_county ON dim_asr_structure(county_fips);
CREATE INDEX idx_site_county ON dim_site(county_fips);
CREATE INDEX idx_sector_site ON dim_sector(site_id);
CREATE INDEX idx_milestones_state_dates ON fact_site_milestones(ntp_date, sla_status);
CREATE INDEX idx_milestones_site ON fact_site_milestones(site_id);
CREATE INDEX idx_costs_project ON fact_vendor_costs(project_id);
CREATE INDEX idx_perf_week ON fact_sector_performance_weekly(week_start_date);
CREATE INDEX idx_perf_site ON fact_sector_performance_weekly(site_id);
CREATE INDEX idx_usage_month ON fact_market_usage_monthly(month_start_date);
CREATE INDEX idx_ticket_opened ON fact_noc_ticket(opened_at);
CREATE INDEX idx_outage_site ON fact_site_outage(site_id);
