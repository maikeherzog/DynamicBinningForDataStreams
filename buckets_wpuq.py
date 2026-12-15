import numpy as np
import pandas as pd
import random

import plotly.graph_objects as go
from plotly.subplots import make_subplots

import clusterCreation as cc
from load_wpuq import load_wpuq

cc.wholeDomain = (0, 35)
THRESHOLD = 0.25
MAX_CLUSTERS = 8
WINDOW_SIZE = 1

SEED = 42 # for same results in every run


def run_buckets(data: list, epsilon, threshold=THRESHOLD):
    #Run the bucket algorithm with a given epsilon
    cc.EPSILON = epsilon
    cc.set_seed(SEED)             
    histograms, recalculations = cc.process_window(data, WINDOW_SIZE, 0, threshold, MAX_CLUSTERS, print_histograms=False)
    #print(f"epsilon={epsilon}: {len(histograms)} histograms, {len(recalculations)} recalculations")
    return histograms, recalculations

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

def noise_name(epsilon) -> str:
    return "no noise" if epsilon is None else f"eps={epsilon}"

if __name__ == "__main__":
    # load data 
    data, dates = load_wpuq(return_dates=True)
    print("Tuples:", len(data))
    true_total = true_total_series(data, dates)

    # run the algorithm for several thresholds, with differeent noise
    variants = {}
    rows = []
    thresholds = [0.05, 0.1, 0.15, 0.2, 0.25]
    epsilons = [None, 2, 3]

    for threshold in thresholds:
        for epsilon in epsilons:
            noise = noise_name(epsilon)
            histograms, recalculations = run_buckets(data, epsilon, threshold)
            estimate = bucket_total_series(histograms, dates)
            variants[(threshold, noise)] = estimate

            difference = estimate["load"] - true_total["load"]
            rows.append({
                "threshold": threshold,
                "noise": noise,
                "recalculations": len(recalculations),
                "bias [kWh]": difference.mean(),
                "MAE [kWh]": difference.abs().mean(),
                "MAE [%]": 100 * difference.abs().mean() / true_total["load"].mean(),
            })
            print(f"done: threshold={threshold}, {noise}")

    # Results as one table
    results = pd.DataFrame(rows)
    print("\nTrue total per day: mean", round(true_total["load"].mean(), 1), "kWh\n")
    print(results.round({"bias [kWh]": 1, "MAE [kWh]": 1, "MAE [%]": 1}).to_string(index=False))

    # Plot: one subplot per threshold, all with the same y-axis scale
    palette = ["#1f77b4", "#ff7f0e", "#2ca02c", "#d62728", "#9467bd", "#8c564b"]
    colors = {"True total": "black"}
    for i, epsilon in enumerate(epsilons):
        colors[noise_name(epsilon)] = palette[i % len(palette)]

    fig = make_subplots(
        rows=len(thresholds), cols=1, shared_xaxes=True, vertical_spacing=0.05,
        subplot_titles=[f"threshold = {t}" for t in thresholds],
    )

    for row, threshold in enumerate(thresholds, start=1):
        show_legend = (row == 1)

        fig.add_scatter(x=true_total.index, y=true_total["load"], name="True total",
                        line=dict(color=colors["True total"]),
                        legendgroup="true", showlegend=show_legend, row=row, col=1)

        for epsilon in epsilons:
            noise = noise_name(epsilon)
            estimate = variants[(threshold, noise)]
            fig.add_scatter(x=estimate.index, y=estimate["load"], name=noise,
                            line=dict(color=colors[noise]),
                            legendgroup=noise, showlegend=show_legend, row=row, col=1)

    fig.update_yaxes(range=[100, 450], title_text="kWh/day")
    fig.update_layout(height=300 * len(thresholds),
                      title="Total energy per day: true vs. estimated from histograms")
    fig.show()