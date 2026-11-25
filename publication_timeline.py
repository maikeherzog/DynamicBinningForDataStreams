import os
import random
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import clusterCreation as cc
from load_london import load_london

THRESHOLDS = [0.0, 0.05, 0.1, 0.15, 0.2, 0.25, 0.3]
RUNS = 10
COMPARE_RUN = 0                      # Durchgang für das Vergleichsdiagramm
OUTFILE = "results2/publication_timeline.csv"


def run_experiment():
    data, first_date = load_london(return_start=True)
    cc.wholeDomain = (0, 17)

    rows = []
    for threshold in THRESHOLDS:
        for run in range(RUNS):
            random.seed(run)
            np.random.seed(run)
            records = cc.process_window(data, 1, 0, threshold, 8)

            count = 0
            for r in records:
                if r["recalculated"]:        # nur bei neuem Histogramm hochzählen
                    count += 1
                rows.append({"threshold": threshold, "run": run, "day": r["day"],
                             "date": first_date + pd.Timedelta(days=r["day"] - 1),
                             "recalculated": r["recalculated"], "publications": count})
            print(f"threshold={threshold}, Durchgang {run}: {count} Veröffentlichungen")

    os.makedirs("results2", exist_ok=True)
    pd.DataFrame(rows).to_csv(OUTFILE, index=False)


def plot_per_threshold(df):
    for threshold, group in df.groupby("threshold"):
        fig, ax = plt.subplots(figsize=(10, 5))
        for run, g in group.groupby("run"):
            ax.step(g["date"], g["publications"], where="post",
                    color="#2a6fdb", linewidth=1.5, alpha=0.4)
        ax.set_xlabel("Datum")
        ax.set_ylabel("Anzahl veröffentlichter Histogramme")
        ax.set_title(f"Veröffentlichungen über die Zeit – Threshold {threshold} ({RUNS} Durchgänge)")
        ax.grid(True, color="#e5e5e5", linewidth=0.8)
        ax.spines[["top", "right"]].set_visible(False)
        fig.autofmt_xdate()
        plt.tight_layout()
        plt.savefig(f"results2/timeline_threshold_{threshold}.png", dpi=150)
        plt.close(fig)


def plot_compare_thresholds(df):
    one_run = df[df["run"] == COMPARE_RUN]
    colors = plt.cm.Blues(np.linspace(0.4, 0.95, len(THRESHOLDS)))   # hell = niedrig, dunkel = hoch

    fig, ax = plt.subplots(figsize=(10, 5))
    for color, (threshold, g) in zip(colors, one_run.groupby("threshold")):
        ax.step(g["date"], g["publications"], where="post",
                color=color, linewidth=2, label=f"Threshold {threshold}")
    ax.set_xlabel("Datum")
    ax.set_ylabel("Anzahl veröffentlichter Histogramme")
    ax.set_title(f"Vergleich der Thresholds – Durchgang {COMPARE_RUN}")
    ax.legend()
    ax.grid(True, color="#e5e5e5", linewidth=0.8)
    ax.spines[["top", "right"]].set_visible(False)
    fig.autofmt_xdate()
    plt.tight_layout()
    plt.savefig("results2/timeline_compare_thresholds.png", dpi=150)
    plt.show()


if __name__ == "__main__":
    if not os.path.exists(OUTFILE):      # nur rechnen, wenn es die Datei noch nicht gibt
        run_experiment()
    df = pd.read_csv(OUTFILE, parse_dates=["date"])
    plot_per_threshold(df)
    plot_compare_thresholds(df)