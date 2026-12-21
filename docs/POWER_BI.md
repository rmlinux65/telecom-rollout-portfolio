# Load the practice database in Power BI

Power BI Desktop can use either a live PostgreSQL connection or the exported files. The live path needs a database you control. Do not paste a hosted password into a shared report.

## Option A: PostgreSQL connector

1. Start or point at a Postgres database that has already been loaded with `scripts/build_telecom_portfolio_db.py`.
2. In Power BI Desktop, choose **Get data → PostgreSQL database**.
3. Enter the server and database. For the local practice database used in this repo:
   - Server: `localhost:5432`
   - Database: `telecom_portfolio`
   - Data connectivity mode: Import for a portable model, or DirectQuery if you want queries to stay in Postgres
4. Sign in with the local practice role, or with a read-only role you create yourself. The local example role is `portfolio`. Its password is only for a local database you created; it is not a hosted credential.
5. Select the dimension tables, fact tables, and the views you want. Prefer tables for the model and views for already-shaped checks.
6. In Model view, create relationships:
   - `dim_date[date_key]` to each fact date key
   - `dim_geography[county_fips]` to site, ticket, outage, usage, and tower county keys
   - `dim_site[site_id]` to sectors, milestones, performance, tickets, and outages
   - `dim_sector[sector_id]` to weekly performance
   - `dim_vendor[vendor_id]` to milestones and costs
   - `dim_market_coverage[market_key]` to sites, milestones, and usage
   - `dim_tower_structure[oas_code]` to milestones
   - `dim_asr_structure[registration_number]` to sites
7. Mark `dim_date` as the date table.

If the database is remote, require SSL and use a read-only user. Keep the password in the Power BI credential store, not in the repository.

## Option B: CSV or Parquet, no live database

After a successful load, the builder writes:

- `exports/csv/*.csv`
- `exports/parquet/*.parquet`
- `exports/row_counts.csv`

In Power BI Desktop:

1. **Get data → Text/CSV** and load each file in `exports/csv/`, or
2. **Get data → Parquet** and load each file in `exports/parquet/`.

Parquet keeps types better than CSV. Load dimensions first, then facts, then create the same relationships listed above.

## Suggested first report pages

- Rollout SLA by state and vendor, using `fact_site_milestones` and `dim_vendor`
- Cost variance by vendor and project scope, using `fact_vendor_costs`
- Weekly availability and traffic trend, using `fact_sector_performance_weekly` and `dim_date`
- County usage versus Census population, using `fact_market_usage_monthly` and `dim_geography`

Example SQL for those questions is in `sql/practice_queries.sql`.
