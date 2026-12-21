# Schema

The practice database is a star schema for a fictional wireless operator working in Texas, Oklahoma, Louisiana, and Arkansas. Public structure and geography identifiers come from FAA, FCC, and Census files. Sites, sectors, projects, costs, tickets, outages, radio KPIs, and usage aggregates are synthetic.

## Dimensions

| Table | Grain | Key | Class |
| --- | --- | --- | --- |
| `dim_date` | One calendar day | `date_key` | Synthetic calendar |
| `dim_geography` | One county | `county_fips` | Public Census |
| `dim_tower_structure` | One FAA obstacle | `oas_code` | Public FAA DOF |
| `dim_asr_structure` | One ASR registration | `registration_number` | Public FCC ASR |
| `dim_market_coverage` | One county market | `market_key` | Mixed |
| `dim_vendor` | One vendor | `vendor_id` | Synthetic |
| `dim_technology` | One radio technology | `technology_key` | Synthetic |
| `dim_site` | One practice site | `site_id` | Synthetic, placed on a public ASR structure |
| `dim_sector` | One sector | `sector_id` | Synthetic |
| `dim_ticket_type` | One ticket type | `ticket_type_key` | Synthetic |

## Facts

| Table | Grain | Class |
| --- | --- | --- |
| `fact_site_milestones` | One rollout project | Synthetic |
| `fact_vendor_costs` | One cost line per project | Synthetic |
| `fact_sector_performance_weekly` | One sector per week | Synthetic |
| `fact_market_usage_monthly` | One county per month | Synthetic aggregates |
| `fact_noc_ticket` | One ticket | Synthetic |
| `fact_site_outage` | One outage | Synthetic |

## Useful join paths

- Project to tower to county: `fact_site_milestones.oas_code` → `dim_tower_structure` → `dim_geography`
- Project to site to ASR structure: `fact_site_milestones.site_id` → `dim_site.registration_number` → `dim_asr_structure`
- Sector KPI to site to market: `fact_sector_performance_weekly` → `dim_site` → `dim_market_coverage`
- Usage to population: `fact_market_usage_monthly.county_fips` → `dim_geography.population_2024`
- Ticket SLA: `fact_noc_ticket.ticket_type_key` → `dim_ticket_type`

## Views

- `vw_executive_rollout_summary` — original cycle-time view, including a rolling 3-month average
- `vw_vendor_sla_and_crane_variance` — original vendor SLA and cost audit
- `vw_site_performance_monthly` — monthly site KPIs with a rolling availability average
- `vw_market_rollout_and_usage` — county rollout, population, and synthetic usage
- `vw_ticket_sla` — ticket SLA by state, type, and severity

`meta_table_source` records the source and grain of every table. `meta_load_run` records whether the load used downloaded public files, vendored extracts, or the labeled fallback.
