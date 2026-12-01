from pathlib import Path

import pandas as pd

RAW_FILE = Path("./data/raw/yellow_tripdata_2025-12.parquet")
OUT_FILE = Path("./data/processed/clean_trips.parquet")


def transform(df):
    df_clean = df.copy()
    log = {}  # {rule: rows_affected}

    # RatecodeID: NULL -> 99 (Null/unknown in the data dictionary)
    log["RatecodeID NULL -> 99 (Null/unknown)"] = int(df_clean["RatecodeID"].isna().sum())
    df_clean["RatecodeID"] = df_clean["RatecodeID"].fillna(99).astype("int64")

    # Log only: NULLs in these columns are kept (they all belong to payment_type 0)
    log["passenger_count, store_and_fwd_flag, congestion_surcharge, Airport_fee: NULL kept (payment_type = 0)"] = int(df_clean["passenger_count"].isna().sum())

    # trip_distance over 100 miles -> NULL (row is kept)
    mask = df_clean["trip_distance"] > 100
    log["trip_distance > 100 miles -> NULL (row kept)"] = int(mask.sum())
    df_clean.loc[mask, "trip_distance"] = pd.NA

    # trip_distance equal to 0 -> NULL (row is kept)
    mask = df_clean["trip_distance"] == 0
    log["trip_distance == 0 -> NULL (row kept)"] = int(mask.sum())
    df_clean.loc[mask, "trip_distance"] = pd.NA

    # Vendor 7: dropoff time -> NULL (dropoff equals pickup in all its rows)
    mask = df_clean["VendorID"] == 7
    log["VendorID == 7: tpep_dropoff_datetime -> NULL (dropoff == pickup in 100% of rows)"] = int(mask.sum())
    df_clean.loc[mask, "tpep_dropoff_datetime"] = pd.NaT

    # Drop trips with pickup outside December 2025 (out of scope)
    pick = df_clean["tpep_pickup_datetime"]
    mask = (pick < "2025-12-01") | (pick >= "2026-01-01")
    log["pickup outside December 2025 -> row dropped (out of scope)"] = int(mask.sum())
    df_clean = df_clean[~mask].copy()

    # Drop trips where dropoff is before pickup
    dur = (df_clean["tpep_dropoff_datetime"] - df_clean["tpep_pickup_datetime"]).dt.total_seconds() / 60
    mask = dur < 0
    log["dropoff before pickup -> row dropped"] = int(mask.sum())
    df_clean = df_clean[~mask].copy()

    # Trips longer than 180 minutes -> dropoff time NULL (row is kept)
    dur = (df_clean["tpep_dropoff_datetime"] - df_clean["tpep_pickup_datetime"]).dt.total_seconds() / 60
    mask = dur > 180
    log["duration > 180 min -> tpep_dropoff_datetime NULL (row kept)"] = int(mask.sum())
    df_clean.loc[mask, "tpep_dropoff_datetime"] = pd.NaT

    # passenger_count equal to 0 or above 5 (legal maximum) -> NULL (row is kept)
    mask = (df_clean["passenger_count"] == 0) | (df_clean["passenger_count"] > 5)
    log["passenger_count == 0 or > 5 (TLC legal max 5) -> NULL (row kept)"] = int(mask.sum())
    df_clean.loc[mask, "passenger_count"] = pd.NA

    return df_clean, log


if __name__ == "__main__":
    df = pd.read_parquet(RAW_FILE)
    df_clean, log = transform(df)

    for rule, rows in log.items():
        print(f"{rows:>10}  {rule}")
    print("rows before:", len(df))
    print("rows after: ", len(df_clean))

    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    df_clean.to_parquet(OUT_FILE, index=False)
    print("saved to", OUT_FILE)