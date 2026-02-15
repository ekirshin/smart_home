#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Created on Mon Dec 15 18:39:14 2025

@author: ek
"""

import sqlite3
import pandas as pd
from datetime import datetime, timedelta
import matplotlib.pyplot as plt

# Path to HA DB (copied or mounted from Pi)
DB_PATH = "home-assistant_v2.db" 

#%% 
def list_sensor_entities(db_path):
    # Connect to the SQLite database
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    # Query distinct sensor entity IDs
    cursor.execute("""
        SELECT DISTINCT entity_id
        FROM states
        WHERE entity_id LIKE 'sensor.%'
        ORDER BY entity_id;
    """)

    # Fetch results
    entities = cursor.fetchall()

    # Print them
    print("Sensor entities found in DB:")
    for (entity,) in entities:
        print(entity)
        
 
    # 1. List distinct entity IDs from states
    print("\n--- Distinct entity IDs from states ---")
    query_states = """
        SELECT DISTINCT entity_id
        FROM states
        ORDER BY entity_id
        LIMIT 50;
    """
    states_entities = pd.read_sql_query(query_states, conn)
    print(states_entities)

    # 2. Sample rows from statistics
    print("\n--- Sample rows from statistics ---")
    query_stats = """
        SELECT id, metadata_id, start_ts, mean, sum
        FROM statistics
        LIMIT 10;
    """
    stats_sample = pd.read_sql_query(query_stats, conn)
    print(stats_sample)

    # 3. All entries from statistics_meta
    print("\n--- Entries from statistics_meta ---")
    query_meta = "SELECT * FROM statistics_meta;"
    meta_entries = pd.read_sql_query(query_meta, conn)
    print(meta_entries)

    # Close connection
    conn.close()

list_sensor_entities(DB_PATH)


#%%
# Metadata ID for realtime power (from statistics_meta)
METADATA_ID = 6   # adjust if different in your DB

conn = sqlite3.connect(DB_PATH)

# Define time window: past 7 days
end = datetime.now()
start = end - timedelta(days=7)

# Query statistics table for this entity
query = """
    SELECT start_ts, mean
    FROM statistics
    WHERE metadata_id = ?
    AND start_ts BETWEEN ? AND ?
    ORDER BY start_ts ASC;
"""
df = pd.read_sql_query(query, conn, params=[METADATA_ID, start.timestamp(), end.timestamp()])
conn.close()

# Convert timestamps
df["start_ts"] = pd.to_datetime(df["start_ts"], unit="s")

# Resample to hourly bins
df.set_index("start_ts", inplace=True)
hourly_power = df["mean"].resample("1H").mean()

# Calculate energy (Wh = W * h)
hourly_energy = hourly_power * 1  # since each bin is 1 hour

# Fill missing hours
full_index = pd.date_range(start=start, end=end, freq="1H")
hourly_energy = hourly_energy.reindex(full_index)

# Mark missing values
results = []
for ts, val in hourly_energy.items():
    if pd.isna(val):
        results.append((ts, "MISSING"))
    else:
        results.append((ts, f"{val:.2f} Wh"))

# Print results
print("Hourly energy consumption (past 7 days):")
for ts, val in results:
    print(f"{ts}: {val}")

#%%
plt.figure(figsize=(12,6))
plt.plot(hourly_energy.index, hourly_energy.values, marker='o', linestyle='-')

plt.title("Hourly Energy Consumption (Past Week)")
plt.xlabel("Time")
plt.ylabel("Energy (Wh)")
plt.grid(True)
plt.tight_layout()
plt.show()

#%% 
from datetime import datetime, timedelta

METADATA_ID = 6   # realtime_power sensor metadata_id

# Hydro-Québec Rate D constants (CAD)
RATE_FIRST_TIER = 0.06905   # CAD/kWh for first 40 kWh/day
RATE_SECOND_TIER = 0.10652  # CAD/kWh above 40 kWh/day
DAILY_FIXED = 0.46154         # CAD/day fixed charge
DAILY_TIER_LIMIT_KWH = 40  # kWh/day

conn = sqlite3.connect(DB_PATH)

# Past 7 days
end = datetime.now()
start = end - timedelta(days=7)

# Query statistics table
query = """
    SELECT start_ts, mean
    FROM statistics
    WHERE metadata_id = ?
    AND start_ts BETWEEN ? AND ?
    ORDER BY start_ts ASC;
"""
df = pd.read_sql_query(query, conn, params=[METADATA_ID, start.timestamp(), end.timestamp()])
conn.close()

# Convert timestamps and values
df["start_ts"] = pd.to_datetime(df["start_ts"], unit="s")
df.set_index("start_ts", inplace=True)

# Hourly average power (W → kWh)
hourly_kwh = df["mean"].resample("1h").mean() / 1000.0

# Daily totals
daily_kwh = hourly_kwh.resample("D").sum()

# Apply tiered pricing
first_tier_kwh = daily_kwh.clip(upper=DAILY_TIER_LIMIT_KWH)
second_tier_kwh = (daily_kwh - DAILY_TIER_LIMIT_KWH).clip(lower=0)

energy_cost = (first_tier_kwh * RATE_FIRST_TIER) + (second_tier_kwh * RATE_SECOND_TIER)
daily_total_cad = energy_cost + DAILY_FIXED

# Results DataFrame
result = pd.DataFrame({
    "daily_kwh": daily_kwh,
    "first_tier_kwh": first_tier_kwh,
    "second_tier_kwh": second_tier_kwh,
    "energy_cost_cad": energy_cost,
    "fixed_charge_cad": DAILY_FIXED,
    "daily_total_cad": daily_total_cad
})

# Print daily summary
print("Daily summary (CAD):")
for day, row in result.iterrows():
    print(
        f"{day.date()}: {row['daily_kwh']:.2f} kWh | "
        f"${row['energy_cost_cad']:.2f} + ${row['fixed_charge_cad']:.2f} = "
        f"${row['daily_total_cad']:.2f} CAD"
    )

# Weekly total
weekly_total = result["daily_total_cad"].sum()
print("\nWeekly total cost (CAD):", round(weekly_total, 2))

