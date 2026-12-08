from datetime import timedelta
from decimal import Decimal

import numpy as np
import pandas as pd
from pydantic_extra_types.coordinate import Coordinate, Latitude, Longitude

from openstef_core.datasets import TimeSeriesDataset
from openstef_core.types import LeadTime, Q
from openstef_models.presets import ForecastingWorkflowConfig, create_forecasting_workflow
from openstef_models.presets.forecasting_workflow import LocationConfig

INTERVAL = timedelta(minutes=15) # alle 15min gibt es einen Messwert
HISTORY = timedelta(days=21)        # für jede Prognose werden die letzten 21 Tage als Input verwendet


def create_workflow(model_name: str):
    # aus der config wird das Midell gebaut, auf dem dann später trainiert wird
    config = ForecastingWorkflowConfig(
        model_id=model_name,
        model="xgboost",
        quantiles=[Q(0.1), Q(0.3), Q(0.5), Q(0.7), Q(0.9)], # Quantile die Vorhergesagt werden
        horizons=[LeadTime.from_string("P1D")],     # Wie weit im Vorraus wird vorhergesagt P... Period, 1D... 1 Day
        sample_interval=INTERVAL, # Abstand der Messwerte
        location=LocationConfig( # Location um Feiertage, Licht, ... zu berücksichtigen
            name="Hameln",
            coordinate=Coordinate(latitude=Latitude(Decimal("52.10")),
                                  longitude=Longitude(Decimal("9.36"))),
            country_code="DE",                       # German holidays
        ),
        flatliner_threshold=timedelta(days=7), # Nach 7 Tagen konstanter Last gilt Zähler als defekt
        mlflow_storage=None,                         # kein speichern in MLflow server 
    )
    return create_forecasting_workflow(config)


def train(workflow, data: pd.DataFrame, train_end: pd.Timestamp) -> None:
    train_data = data[data.index < train_end] # alle Daten auf den trainiert werden soll abzüglich der Testdaten
    print("Training rows:", len(train_data))
    # das Training
    workflow.fit(TimeSeriesDataset(train_data, sample_interval=INTERVAL))
    print("Training finished")


def forecast_day(workflow, data: pd.DataFrame, day_start: pd.Timestamp) -> pd.DataFrame:
    # erstellung der Prognose für einen Tag
    day_end = day_start + timedelta(days=1)

    # Vorbereitung der Eingabedaten für die Prognose
    history_start = day_start - HISTORY                                   
    in_window = (data.index >= history_start) & (data.index < day_end)    
    model_input = data[in_window].copy()
    # die Lastwerte für den Tag, der vorhergesagt werden soll, werden auf NaN gesetzt
    model_input.loc[model_input.index >= day_start, "load"] = np.nan

    # erstellung der Vorhersage
    forecast = workflow.predict(
        TimeSeriesDataset(model_input, sample_interval=INTERVAL),
        forecast_start=day_start.to_pydatetime(),
    )
    result = forecast.data
    return result[(result.index >= day_start) & (result.index < day_end)]



def forecast_period(workflow, data: pd.DataFrame, start: pd.Timestamp, end: pd.Timestamp) -> pd.DataFrame:
    # erstellung der Prognose für einen Zeitraum
    days = pd.date_range(start, end, freq="D", inclusive="left") # erstellt eine Liste aller Tage im Zeitraum, freq="D" ... ein Eintrag pro Tag, inclusive="left" ... Startdatum wird mit aufgenommen, Enddatum nicht
    daily_forecasts = [] # Prognosen der einzelnen Tage weren gesammelt
    for day in days:
        daily_forecasts.append(forecast_day(workflow, data, day))
    return pd.concat(daily_forecasts)


def naive_baselines(data: pd.DataFrame) -> dict[str, pd.Series]:
    load = data["load"]
    return {
        "Yesterday (lag 1 day)": load.shift(freq=timedelta(days=1)),
        "Last week (lag 7 days)": load.shift(freq=timedelta(days=7)),
        "Mean of last 7 days": sum(load.shift(freq=timedelta(days=d)) for d in range(1, 8)) / 7,
    }