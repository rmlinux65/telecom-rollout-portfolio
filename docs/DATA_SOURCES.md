# Data sources

This dataset is a practice platform. It contains no carrier customer records, no internal carrier identifiers, and no proprietary network data.

## Public sources used

| Source | What was loaded | URL |
| --- | --- | --- |
| FAA Daily Digital Obstacle File | Tower-like obstacles (`TOWER`, `T-L TWR`, `POLE`, `UTILITY POLE`, and related types) in TX, OK, LA, and AR | https://aeronav.faa.gov/Obst_Data/DAILY_DOF_CSV.ZIP |
| FCC Antenna Structure Registration | Registration number, status, city, state, county FIPS, structure type, heights, construction date, and coordinates | https://data.fcc.gov/download/pub/uls/complete/r_tower.zip |
| US Census Bureau county gazetteer | County FIPS, name, land area, and internal point | https://www2.census.gov/geo/docs/maps-data/data/gazetteer/2024_Gazetteer/2024_Gaz_counties_national.zip |
| US Census Bureau population estimates | County population estimate for 2024 | https://www2.census.gov/programs-surveys/popest/datasets/2020-2024/counties/totals/co-est2024-alldata.csv |

FAA county assignment is derived: each obstacle is matched to the nearest Census county internal point. That assignment is a practice join key, not an FAA-published county field.

FCC ASR heights are published in meters and stored in feet. ASR signature names, contact phones, emails, and street addresses are omitted on purpose.

## Public sources not loaded

The FCC National Broadband Map and FCC Form 477 county pages returned HTTP 403 from the build environment. Those files were not scraped around the block. `dim_market_coverage` therefore keeps county geography and population from the Census Bureau, and the advertised-speed fields are a labeled synthetic overlay.

## Synthetic records

Everything operational is generated with a fixed random seed:

- vendors, sites, sectors, technologies, and ticket types
- rollout milestones and vendor cost lines
- weekly sector KPIs
- monthly county usage aggregates
- NOC tickets and site outages

Synthetic identifiers use the `SYN-` prefix. Usage and outage "subscriber" or "customer" counts are aggregates, not people.

## Table source catalog

Query the catalog after a load:

```sql
SELECT table_name, record_class, source_name, grain
FROM meta_table_source
ORDER BY table_name;
```

## Rebuild modes

1. `downloaded_public` — the loader fetched the public files and refreshed `data/public/`.
2. `vendored_public` — download was disabled or failed, and the committed extracts in `data/public/` were used.
3. `synthetic_fallback` — neither download nor vendored extracts were available. Fallback rows are labeled in `data_source` and are not public extracts.

Set `ALLOW_PUBLIC_DOWNLOAD=0` to force the vendored path.
