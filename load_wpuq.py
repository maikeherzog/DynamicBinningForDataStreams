import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent / "OpenSTEF"))

from wpuq_aggregate import (
    ABNORMAL_FACTOR,
    ABNORMAL_MIN_KW,
    DATA_FILES,
    INTERVAL,
    MIN_COMPLETENESS,
    list_households,
    load_all_households,
    remove_abnormal_days,
)

def load_wpuq(max_users=None, start_date=None, end_date=None, drop_zeros=True, resolution="1D", min_completeness=MIN_COMPLETENESS, return_dates=False):
    # Load all households and clean them
    houses = list_households(DATA_FILES[-1])
    loads = load_all_households(DATA_FILES, houses)
    loads = remove_abnormal_days(loads, ABNORMAL_FACTOR, ABNORMAL_MIN_KW)

    # Keep only households with enough data
    completeness = loads.notna().mean()
    loads = loads[completeness[completeness >= min_completeness].index]

    # change Household names to numbers ("SFH3" -> 3) and sort them
    loads.columns = [int(name.removeprefix("SFH")) for name in loads.columns]
    loads = loads[sorted(loads.columns)]

    if max_users is not None:
        loads = loads.iloc[:, :max_users]
    if start_date is not None:
        loads = loads[loads.index >= pd.Timestamp(start_date, tz="UTC")]
    if end_date is not None:
        # end_date is inclusive: the whole last day is kept
        loads = loads[loads.index < pd.Timestamp(end_date, tz="UTC") + pd.Timedelta(days=1)]

    # kW to kWh per 15 minutes
    energy = loads * (INTERVAL / pd.Timedelta(hours=1))      # kW * 0.25 h = kWh

    # Sum up to the requested resolution, incomplete periods become NaN
    step = pd.Timedelta(resolution)
    if step != INTERVAL:
        values_per_step = int(step / INTERVAL)              
        energy = energy.resample(step).sum(min_count=values_per_step)

    # Wide table to long table: one row per (timestamp, household)
    long = energy.stack().reset_index()
    long.columns = ["timestamp", "user", "value"]
    long = long.dropna()
    if drop_zeros:
        long = long[long["value"] > 0]

    # Time as a counter 1, 2, 3, ... (like London Dataset)
    long["time"] = (long["timestamp"] - long["timestamp"].min()) // step + 1
    long = long.sort_values(["time", "user"])

    data = [(int(t), int(u), float(v)) for t, u, v in long[["time", "user", "value"]].itertuples(index=False)]

    if return_dates:
        # Lookup table: time step -> real timestamp (e.g. 1 -> 2019-01-01 00:00 UTC)
        dates = long.drop_duplicates("time").set_index("time")["timestamp"]
        return data, dates
    return data

if __name__ == "__main__":
    data = load_wpuq()
    times = [t for t, _, _ in data]
    values = [v for _, _, v in data]
    zeros = sum(1 for _, _, v in data if v == 0)
    print(f"Nullwerte: {zeros} ({zeros / len(data):.1%})")
    print("Anzahl Tupel:", len(data))
    print("Haushalte:", len({u for _, u, _ in data}))
    print("Zeitschritte:", min(times), "bis", max(times))
    print("Werte:", min(values), "bis", max(values))
    print("Erste Tupel:", data[:5])