import numpy as np
import pandas as pd
import random

import clusterCreation as cc
from load_wpuq import load_wpuq

cc.wholeDomain = (0, 35)
THRESHOLD = 0.25
MAX_CLUSTERS = 8
WINDOW_SIZE = 1

SEED = 42 # for same results in every run


def run_buckets(data: list, epsilon):
    #Run the bucket algorithm with a given epsilon
    cc.EPSILON = epsilon
    np.random.seed(SEED)             
    histograms, recalculations = cc.process_window(data, WINDOW_SIZE, 0, THRESHOLD, MAX_CLUSTERS, print_histograms=False)
    print(f"epsilon={epsilon}: {len(histograms)} histograms, {len(recalculations)} recalculations")
    return histograms

def estimate_total(histogram: dict) -> float:
    # Berechnet die geschätzte Gesamtenergie pro Tag aus dem Histogramm: Summe aus (Anzahl der Zähler in jedem Bucket * Mittelpunkt des Buckets) 
    total = 0.0
    for bucket, count in histogram.items():
        midpoint = (bucket.left + bucket.right) / 2
        total += count * midpoint
    return total


def bucket_total_series(histograms: list, dates: pd.Series) -> pd.DataFrame:
    # Estimated total energy per time step: count x bucket midpoint, summed up
    times = [time for time, _ in histograms]
    totals = [estimate_total(histogram) for _, histogram in histograms]
    return pd.DataFrame({"load": totals}, index=pd.DatetimeIndex(dates.loc[times]))


def true_total_series(data: list, dates: pd.Series) -> pd.DataFrame:
    # berechnung der wahren Gesamtenergie: Summe aus (Anzahl der Zähler in jedem Zeitstempel * Wert des Zählers) für jeden Tag
    """True total energy per time step, calculated from the raw tuples."""
    df = pd.DataFrame(data, columns=["time", "user", "value"])
    totals = df.groupby("time")["value"].sum()
    return pd.DataFrame({"load": totals.values}, index=pd.DatetimeIndex(dates.loc[totals.index]))

if __name__ == "__main__":
    # Step 1: load data (tuples for the algorithm + lookup table time step -> date)
    data, dates = load_wpuq(return_dates=True)
    print("Tuples:", len(data))

    # Step 2 + 3: run the algorithm for several epsilons and estimate the total
    true_total = true_total_series(data, dates)
    variants = {}
    for epsilon in [None, 10, 5, 2, 1]:
        name = "no noise" if epsilon is None else f"eps={epsilon}"
        histograms = run_buckets(data, epsilon)
        variants[name] = bucket_total_series(histograms, dates)

    print("\nTrue total per day: mean", round(true_total["load"].mean(), 1), "kWh")
    for name, estimate in variants.items():
        difference = estimate["load"] - true_total["load"]
        print(f"\n{name}:")
        print("  Mean per day:            ", round(estimate["load"].mean(), 1), "kWh")
        print("  Mean difference (bias):  ", round(difference.mean(), 1), "kWh")
        print("  Mean absolute difference:", round(difference.abs().mean(), 1), "kWh",
              f"({difference.abs().mean() / true_total['load'].mean():.0%} of the true total)")

    # Plot: true total and both estimates
    import plotly.graph_objects as go
    fig = go.Figure()
    fig.add_scatter(x=true_total.index, y=true_total["load"], name="True total", line=dict(color="black"))
    for name, estimate in variants.items():
        fig.add_scatter(x=estimate.index, y=estimate["load"], name=name)
    fig.update_layout(title="Total energy per day: true vs. estimated from histograms",
                      xaxis_title="Date", yaxis_title="kWh per day")
    fig.show()