from datetime import timedelta
from pathlib import Path
from openstef_training import create_workflow, train, forecast_period, naive_baselines

import pandas as pd
import numpy as np
import plotly.graph_objects as go



DATA_DIR = Path(__file__).parent.parent / "data"
DATA_FILES = [
    DATA_DIR / "2019_data_15min.hdf5",
    DATA_DIR / "2020_data_15min.hdf5",
]
INTERVAL = timedelta(minutes=15) # Abstand zwischen 2 Messungen

MIN_COMPLETENESS = 0.9  # mindestens 90% der Daten müssen vorhanden sein, sonst wird Haushalt übersprungen
MIN_SHARE_AVAILABLE = 0.8 # mindestens 80% der Haushalte müssen für einen Zeitpunkt vorhanden sein, sonst wird der Wert auf NaN gesetzt

ABNORMAL_FACTOR = 5.0   # day is abnormal if its median is > 5x the household's normal median ...
ABNORMAL_MIN_KW = 1.0   # and above 1 kW

TEST_START = pd.Timestamp("2020-02-01", tz="UTC")
TEST_END = pd.Timestamp("2020-03-01", tz="UTC")

pd.set_option("display.max_columns", None)
pd.set_option("display.width", 200)

def list_households(file: Path) -> list[str]:
    #Listet alle Haushalte in einer HDF5-Datei auf
    with pd.HDFStore(file, "r") as store:
        keys = store.keys()
    households = []
    for key in keys:
        if key.startswith("/NO_PV/") and key.endswith("/HOUSEHOLD"):
            name = key.strip("/").removesuffix("/HOUSEHOLD")
            households.append(name)
    return sorted(households)

# bekommen hier am ende ein DataFrame mit dem Index als Zeitstempel und einer Spalte "load" mit der Leistung in kW
def load_household(file: Path, house: str) -> pd.DataFrame:
    table = pd.read_hdf(file, key=f"{house}/HOUSEHOLD")
    # Index ist laut Doku Seconds since 01.01.1970 00:00:00 UTC -> wir wandeln um von UNIX in UTC-Zeit und benennen die Index Spalte
    table.index = pd.to_datetime(table.index.astype("int64"), unit="s", utc=True)  # Zeitzone UTC
    table.index.name = "timestamp"

    # P_TOT ist die Spalte mit der Gesamtleistund , das reicht für uns
    # mit der to_frame Methode wandeln wir die Series in ein DataFrame um und benennen die Spalte in "load" um
    return (table["P_TOT"] / 1000).to_frame(name="load")  # W to kW

# die Funktion lädt die Daten für einen Haushalt aus mehreren Jahren (Dateien) und gibt ein DataFrame zurück
def load_household_years(files: list[Path], household: str) -> pd.DataFrame:
    table_years = [load_household(file, household) for file in files]
    household_data = pd.concat(table_years).sort_index()
    
    household_data = household_data[~household_data.index.duplicated(keep="first")]  # doppelte Zeilen entfernen, die durch das zusammenfügen entstanden sein könnten
    return household_data.asfreq(INTERVAL)

# laden aller Haushalte aus mehreren Jahren (Dateien) und gibt ein DataFrame zurück, in dem die Spalten die Haushalte sind
def load_all_households(files: list[Path], houses: list[str]) -> pd.DataFrame:
    columns = {}
    for house in houses:
        try:
            columns[house.split("/")[-1]] = load_household_years(files, house)["load"]
        except Exception as e:
            print(f"Skipped {house} due to error: {e}")

    wide = pd.DataFrame(columns)
    """print(wide.head())
    print(wide.columns.tolist())
    print(wide.shape)"""
    return wide

# axis=1 ... über die Zeile
# axis=0 ... über die Spalte
def build_aggregate(wide: pd.DataFrame, min_share_available: float) -> pd.DataFrame:
    n_houses = wide.shape[1] # Shape sagt: (Zeilen, Spalten) ->  Anzahl der Haushalte
    n_available = wide.notna().sum(axis=1) # wie viele Haushalte haben für jeden Zeitpunkt einen Wert

    row_mean = wide.mean(axis=1) # Mittelwert über alle Haushalte für jeden Zeitpunkt

    filled = wide.copy()
    for house in filled.columns:
        filled[house] = filled[house].fillna(row_mean) # fehlende Werte mit dem Mittelwert der Zeile füllen
    
    total = filled.sum(axis=1)

    enough = n_available >= min_share_available * n_houses # haben genug Haushalte Daten für diesen Zeitpunkt? -> True/False
    
    return total.where(enough).to_frame(name="load") # timestamp als Index, Spalte "load" mit der Summe der Haushalte


def remove_abnormal_days(household_loads: pd.DataFrame, factor: float, min_level_kw: float) -> pd.DataFrame:
    #Set whole days to NaN where a household's daily median is far above its normal level.
    cleaned = household_loads.copy()

    for house in cleaned.columns:
        # 1. Normal level of this household (median over the whole period)
        normal = cleaned[house].median()

        # 2. One median per day
        daily = cleaned[house].resample("D").median()

        # 3. Abnormal days: far above normal AND above a minimum level
        is_abnormal = (daily > factor * normal) & (daily > min_level_kw)
        bad_days = daily[is_abnormal].index

        # 4. Set all 15-min values on these days to NaN
        if len(bad_days) > 0:
            day_of_each_row = cleaned.index.floor("D")
            cleaned.loc[day_of_each_row.isin(bad_days), house] = np.nan
            print(f"{house}: removed {len(bad_days)} abnormal days "
                  f"({bad_days.min().date()} to {bad_days.max().date()}), "
                  f"normal median {normal:.3f} kW")

    return cleaned

if __name__ == "__main__":
    houses = list_households(DATA_FILES[-1]) # haben in beiden Dateien die gleichen Haushalte, daher reicht eine Datei
    loads_by_household = load_all_households(DATA_FILES, houses)
    print("Loaded table:", loads_by_household.shape, "(rows, households)")

    # entfernt abnormale Tage
    loads_by_household = remove_abnormal_days(loads_by_household, ABNORMAL_FACTOR, ABNORMAL_MIN_KW)

    # entfernt Haushalte, die nicht genug Daten haben
    completeness = loads_by_household.notna().mean().sort_values()
    print("\nCompleteness per household:")
    print(completeness.round(3))

    selected = completeness[completeness >= MIN_COMPLETENESS].index
    print(f"\nSelected {len(selected)} of {loads_by_household.shape[1]} households:", list(selected))
    loads_by_household = loads_by_household[selected]

    # summieren die Haushalte
    # MIN_SHARE_AVAILABLE ... wenn zu wenig Haushalte für einen Zeitpunkt Daten haben, wird der Wert auf NaN gesetzt
    total_load = build_aggregate(loads_by_household, MIN_SHARE_AVAILABLE)
    print("\nAggregate load [kW]:")
    print(total_load["load"].describe().round(3))
    print("Missing values in aggregate:", total_load["load"].isna().sum())

    """# Daily median of SFH34 around the suspicious period
    daily = wide["SFH34"].loc["2019-04-25":"2019-06-20"].resample("D").median()
    print("\nSFH34 daily median [kW]:")
    print(daily.round(2).to_string())"""

    # Datenplot
    """fig = df["load"].plot(backend="plotly", title=f"Sum of {len(selected)} households")
    fig.update_layout(yaxis_title="kW")
    fig.show()"""

    # 5. Train OpenSTEF on the aggregate
    workflow = create_workflow("wpuq_aggregate")
    train(workflow, total_load, TEST_START)  # train on all data before June 2020

    # 6. Day-ahead forecast for every day in December
    forecasts = forecast_period(workflow, total_load, TEST_START, TEST_END)

    # 7. Evaluate OpenSTEF and baselines
    actual = total_load.loc[forecasts.index, "load"]
    predictions = {"OpenSTEF XGBoost (P50)": forecasts["quantile_P50"]}
    for name, series in naive_baselines(total_load).items():
        predictions[name] = series.reindex(forecasts.index)

    rows = []
    for name, prediction in predictions.items():
        error = prediction - actual
        rows.append({
            "method": name,
            "MAE [kW]": error.abs().mean(),
            "RMSE [kW]": np.sqrt((error ** 2).mean()),
            "relative MAE": error.abs().mean() / actual.mean(),
        })
    results = pd.DataFrame(rows).set_index("method")
    baseline_mae = results.loc["Mean of last 7 days", "MAE [kW]"]
    results["skill vs mean 7 days"] = 1 - results["MAE [kW]"] / baseline_mae
    print()
    print(results.round(3))

    # 8. Line chart: forecast vs. measured (December)
    fig = go.Figure()
    fig.add_scatter(x=actual.index, y=actual, name="Measured", line=dict(color="black"))
    fig.add_scatter(x=forecasts.index, y=forecasts["quantile_P50"], name="Forecast (P50)",
                    line=dict(color="red"))
    fig.update_layout(title=f"{TEST_START:%B %Y} – sum of {len(selected)} households",
                      xaxis_title="Time", yaxis_title="kW")
    fig.show()