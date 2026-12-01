import getpass
import os, io
from pathlib import Path

import pandas as pd
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL

CLEAN_FILE = Path("data/processed/clean_trips.parquet")
ZONES_FILE = Path("data/raw/taxi_zone_lookup.csv")

DRIVER = "postgresql+psycopg2"  # use "postgresql+psycopg" if you installed psycopg 3
DB_USER = "postgres"
DB_NAME = "nyc_taxi"

TABLES = ["fact_trips", "dim_vendor", "dim_rate_code", "dim_payment", "dim_location", "dim_datetime"]

def get_engine():
    #password comes from PGPASSWORD variable or is typed in
    password = os.environ.get("PGPASSWORD") or getpass.getpass("Postgres Password:")
    url = URL.create(DRIVER, username=DB_USER, password=password, host="localhost", port=5432, database=DB_NAME)
    return create_engine(url)

def check_tables_empty(conn):
    #Stop if anything is already loaded
    for table in TABLES:
        if conn.execute(text(f"SELECT COUNT(*) FROM {table}")).scalar() > 0:
            raise SystemExit(f"Table {table} is not empty. Empty the tables first")

def load_small_dimensions(conn):
    #Values Comes from TLC Data dictionary
    dim_vendor = pd.DataFrame({
        "vendorid": [1, 2, 6, 7],
        "vendor_name": ["Creative Mobile Technologies, LLC", "Curb Mobility, LLC", "Myle Technologies Inc", "Helix"],
    })
    dim_rate_code = pd.DataFrame({
        "ratecodeid": [1, 2, 3, 4, 5, 6, 99],
        "rate_code_name": ["Standard rate", "JFK", "Newark", "Nassau or Westchester", "Negotiated fare", "Group ride", "Null/unknown"],
    })
    dim_payment = pd.DataFrame({
        "payment_type": [0, 1, 2, 3, 4, 5, 6],
        "payment_type_name": ["Flex Fare trip", "Credit card", "Cash", "No charge", "Dispute", "Unknown", "Voided trip"],
    })

    dim_vendor.to_sql("dim_vendor", conn, if_exists="append", index=False)
    dim_rate_code.to_sql("dim_rate_code", conn, if_exists="append", index=False)
    dim_payment.to_sql("dim_payment", conn, if_exists="append", index=False)


def load_location(conn):
    #Keep_default_na = False, keeps the text N/A as in the source file
    zones = pd.read_csv(ZONES_FILE, keep_default_na=False)
    zones.columns = zones.columns.str.lower()
    zones.to_sql("dim_location", conn, if_exists="append", index=False)


def load_datetime(conn, t_min, t_max):
    #One row per minute from the first to the last timestamp in the data
    minutes = pd.date_range(t_min, t_max, freq="min")
    dim_datetime = pd.DataFrame({
        "datetime_id": range(1, len(minutes) + 1),
        "full_datetime": minutes,
        "date": minutes.date,
        "year": minutes.year,
        "month": minutes.month,
        "day": minutes.day,
        "hour": minutes.hour,
        "minute": minutes.minute,
        "day_of_week": minutes.day_of_week, # Monday = 0
        "day_name": minutes.day_name(),
        "is_weekend":minutes.dayofweek >= 5
    })
    dim_datetime.to_sql("dim_datetime", conn, if_exists="append", index=False, method="multi",chunksize=2000)


def load_fact(conn, df, t_min):
    fact = df.copy()
    fact.columns = fact.columns.str.lower()

    # Replace timestamps with the datetime_id of the matching minute (NULL stays NULL)
    for col in ["tpep_pickup_datetime", "tpep_dropoff_datetime"]:
        minutes_from_start = (fact[col].dt.floor("min") - t_min) // pd.Timedelta(minutes=1)
        fact[col] = (minutes_from_start + 1).astype("Int64")

    fact["passenger_count"] = fact["passenger_count"].astype("Int64")
    fact.insert(0, "trip_id", range(1, len(fact) + 1))

    columns = ", ".join(fact.columns)
    raw = conn.connection  # the plain database connection, still inside the same transaction

    step = 500_000
    with raw.cursor() as cur:
        for start in range(0, len(fact), step):
            buffer = io.StringIO()
            # missing values are written as empty fields, which COPY reads as NULL
            fact.iloc[start:start + step].to_csv(buffer, index=False, header=False)
            buffer.seek(0)
            cur.copy_expert(f"COPY fact_trips ({columns}) FROM STDIN WITH (FORMAT csv)", buffer)
            print(f"loaded {min(start + step, len(fact))} / {len(fact)} rows")

if __name__ == "__main__":
    df = pd.read_parquet(CLEAN_FILE)

    t_min = min(df["tpep_pickup_datetime"].min(), df["tpep_dropoff_datetime"].min()).floor("min")
    t_max = max(df["tpep_pickup_datetime"].max(), df["tpep_dropoff_datetime"].max()).floor("min")

    engine = get_engine()
    # engine.begin() = one transaction: if anything fails, nothing is saved
    with engine.begin() as conn:
        check_tables_empty(conn)
        load_small_dimensions(conn)
        load_location(conn)
        load_datetime(conn, t_min, t_max)
        load_fact(conn, df, t_min)

    with engine.connect() as conn:
        for table in TABLES:
            print(table, conn.execute(text(f"SELECT COUNT(*) FROM {table}")).scalar())