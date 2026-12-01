# NYC Yellow Taxi: December 2025

An end-to-end data project: raw trip records are cleaned in Python, modelled as a star schema in PostgreSQL and analysed with SQL. A Power BI dashboard on top of the same database is the next step (see [Roadmap](#roadmap)).

**Status:** cleaning, data model, loading and SQL analysis are done. The Power BI dashboard and the pipeline automation are in progress.

## Project goals

- Practise the full path from raw data to insights: clean, model, store, analyse, visualise.
- Make every cleaning decision explicit and reproducible, so that nothing in the data is changed silently.
- Answer concrete business questions about demand, locations and payments with SQL.

## Data

| Source | Description |
|---|---|
| `yellow_tripdata_2025-12.parquet` | NYC TLC Yellow Taxi trip records, December 2025 (4,305,006 rows) |
| `taxi_zone_lookup.csv` | Zone, borough and service zone for each `LocationID` (265 zones) |
| TLC data dictionary (PDF) | Column definitions, used for the payment type, rate code and vendor dimensions |

The data files are not stored in this repository (`data/` is listed in `.gitignore`). They can be downloaded from the [NYC TLC Trip Record Data](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page) page.

## Tech stack

- **Python** (pandas, SQLAlchemy, psycopg2) for cleaning and loading
- **PostgreSQL** for storage, **DataGrip** as the SQL client
- **Parquet** as the intermediate file format
- **Power BI** for the dashboard (in progress)

## Pipeline

```
raw parquet  ->  02_transform.py  ->  clean parquet  ->  03_load.py  ->  PostgreSQL (star schema)  ->  SQL analysis  ->  Power BI
```

1. `src/02_transform.py` applies the cleaning rules and saves `data/processed/clean_trips.parquet`.
2. `src/03_load.py` fills the dimension tables and bulk-loads the fact table with PostgreSQL `COPY` in chunks of 500,000 rows, inside a single transaction.
3. `sql/analysis.sql` contains the analysis queries.

## Data model

A star schema with one fact table and five dimensions (diagram: `schema.png`, source: `schema.dbml`).

![Star schema of the NYC taxi database](schema.png)

*The diagram was drawn from `schema.dbml` (written in [DBML](https://dbml.dbdiagram.io/docs/)).*

| Table | Rows | Description |
|---|---|---|
| `fact_trips` | 4,304,995 | One row per trip: amounts, distance, passenger count and foreign keys |
| `dim_datetime` | 44,775 | One row per minute (1 Dec 2025 00:00 to 1 Jan 2026 02:14) |
| `dim_location` | 265 | TLC taxi zones with borough and service zone |
| `dim_vendor` | 4 | Technology vendors |
| `dim_rate_code` | 7 | Rate codes (including 99 = unknown) |
| `dim_payment` | 7 | Payment types (including 0 = Flex Fare) |

Design decisions:

- `dim_datetime` is a **role-playing dimension**: `tpep_pickup_datetime` and `tpep_dropoff_datetime` in the fact table both hold a `datetime_id` that points to it.
- `datetime_id` is the number of minutes since the first minute in the data, plus 1. The fact table stores the key instead of a timestamp, so seconds are dropped (minute-level precision).
- Column names in `fact_trips` follow the TLC data dictionary.
- No `trip_duration` column: the duration can be derived from the pickup and dropoff keys.

## Data cleaning

Every rule is logged with the number of affected rows. The rules favour keeping the row and setting the invalid value to `NULL` over dropping rows.

| Rule | Rows affected |
|---|---:|
| `RatecodeID` NULL set to 99 (unknown) | 1,195,482 |
| `passenger_count`, `store_and_fwd_flag`, `congestion_surcharge`, `Airport_fee`: NULL kept (all are Flex Fare trips) | 1,195,482 |
| `trip_distance` > 100 miles set to NULL | 197 |
| `trip_distance` = 0 set to NULL | 152,656 |
| `VendorID` = 7: dropoff time set to NULL (dropoff equals pickup in all rows) | 57,416 |
| Pickup outside December 2025: row dropped | 9 |
| Dropoff before pickup: row dropped | 2 |
| Trip duration > 180 minutes: dropoff time set to NULL | 2,160 |
| `passenger_count` = 0 or > 5 (legal maximum in a yellow taxi is 5) set to NULL | 24,543 |

Rows before cleaning: 4,305,006. Rows after cleaning: 4,304,995.

## Analysis

All queries are in `sql/analysis.sql`.

| # | Question | Key finding |
|---|---|---|
| 1 | Trips by weekday and hour | Busiest hours are weekday evenings (17:00-19:00) |
| 2-3 | Average trips per day by weekday | Friday is the busiest day (about 152,000 trips per day), Monday the quietest (about 126,000). December has five Mondays, Tuesdays and Wednesdays but only four of the other days, so totals are compared per day |
| 4 | Average trips per hour, weekdays vs weekends | Weekdays peak at 18:00 (about 9,800 trips per hour). Weekends peak around midnight (about 7,700) and are much quieter in the morning. Total daily volume is almost the same |
| 5 | Top 10 pickup zones | They hold about 34% of all trips. Nine are in Manhattan, led by Upper East Side South (195,814); JFK Airport is third (164,487) |
| 6 | Average tip by payment type | Credit card trips average 4.43 USD. Cash tips are not recorded, so other payment types show 0 |
| 7 | Credit card trips with a zero tip | About 9.1% |
| 8 | Top 10 routes | Short hops within the Upper East Side, Upper West Side and Midtown. Together the top 10 routes make up only 3.7% of trips; airport routes are rare but expensive (JFK to outside NYC averages about 94 USD) |
| 9 | Daily trips and day-over-day change (CTE + `LAG`) | Peak on 12 December (182,484 trips), lowest on Christmas Day (68,111, which is 32% below Christmas Eve) |

Other facts: Manhattan accounts for about 86% of pickups, and credit card is the most common payment type (about 61% of trips).

## Limitations

- Only yellow taxis in one month (December 2025). Green taxis, app-based services and other months are not included, and December includes holidays.
- Negative amounts (49,035 rows, about 1.14%, mostly Dispute and No charge payments) and extreme amounts are kept in the data.
- Average tips are only meaningful for credit card payments, because cash tips are not recorded.
- Vendor 7 has no usable dropoff time, and Flex Fare trips have no passenger count, store-and-forward flag, congestion surcharge or airport fee.
- `dim_datetime` has minute precision, so seconds are not available. `is_weekend` is based on the day of the week only and does not account for holidays.
- `EWR` is treated as a regular zone. Zones 264 (Unknown) and 265 (Outside of NYC) contain the text value `N/A` in the TLC lookup and are kept as they are.
- Trips within a single zone are included in the route analysis.

## Repository structure

```
.
├── data/                 # not tracked (raw and processed files)
├── program.ipynb         # exploration and cleaning
├── sql/
│   └── analysis.sql      # analysis queries
├── src/
│   ├── 02_transform.py   # cleaning
│   └── 03_load.py        # loading into PostgreSQL
├── schema.dbml           # data model definition
├── schema.png            # data model diagram
└── README.md
```

## How to run

1. Install the dependencies: `pip install pandas pyarrow sqlalchemy psycopg2-binary`.
2. Download the files from the Data section into `data/raw/`.
3. Create a PostgreSQL database named `nyc_taxi` and create the six tables from `schema.dbml`.
4. Clean the data: `python src/02_transform.py`.
5. Set the database password in the `PGPASSWORD` environment variable (it is never stored in the code), then run `python src/03_load.py`. The script stops if the tables are not empty.
6. Run the queries from `sql/analysis.sql`.

## Roadmap

- [ ] **Power BI dashboard** on the PostgreSQL star schema, with these pages: Overview (key numbers and trips per day), Time patterns, Locations, Payments & tips, Data notes. Screenshots will be added to this README.
- [ ] `sql/` folder with the `CREATE TABLE` statements, so that the database can be created with one script.
- [ ] `src/01_extract.py` (download of the raw data) and `src/run_pipeline.py` to run all steps in order.
- [ ] Optional: orchestration with Airflow and a Docker setup.
- [ ] Optional: extend the analysis to more months and compare with December.
