"""The demand model: one ridge regression per hour of the day.

A ridge regression is a linear regression with a small penalty on large coefficients. The
penalty keeps it stable when features look alike, such as the demand of two and seven days ago.
One model per hour lets 03:00 and 19:00 react differently to cold weather or to a weekend.
"""

from collections.abc import Callable
from typing import Protocol, Self

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

NAME = "ridge-v1"  # stored with each live forecast: change it when the model or features change


class Model(Protocol):
    def fit(self, features: pd.DataFrame, local_hour: pd.Series, demand: pd.Series) -> Self: ...
    def predict(self, features: pd.DataFrame, local_hour: pd.Series) -> np.ndarray: ...


class HourlyRidge:
    """One ridge regression per local hour, on standardised features."""

    def __init__(self, without: tuple[str, ...] = ()) -> None:
        self.without = without  # leave out the features whose name contains one of these words

    def _values(self, features: pd.DataFrame) -> np.ndarray:
        kept = [name for name in features if not any(word in name for word in self.without)]
        return features[kept].to_numpy()

    def fit(self, features: pd.DataFrame, local_hour: pd.Series, demand: pd.Series) -> Self:
        values, hour, target = self._values(features), local_hour.to_numpy(), demand.to_numpy()
        self.models = {
            h: make_pipeline(StandardScaler(), Ridge(alpha=1.0)).fit(
                values[hour == h], target[hour == h]
            )
            for h in np.unique(hour)
        }
        return self

    def predict(self, features: pd.DataFrame, local_hour: pd.Series) -> np.ndarray:
        values, hour = self._values(features), local_hour.to_numpy()
        result = np.empty(len(values))
        for h in np.unique(hour):
            result[hour == h] = self.models[h].predict(values[hour == h])
        return result


class BoostedTrees:
    """Gradient boosting: many small decision trees, with the hour as one more feature."""

    def fit(self, features: pd.DataFrame, local_hour: pd.Series, demand: pd.Series) -> Self:
        self.model = HistGradientBoostingRegressor(random_state=0)
        self.model.fit(features.assign(local_hour=local_hour), demand)
        return self

    def predict(self, features: pd.DataFrame, local_hour: pd.Series) -> np.ndarray:
        return self.model.predict(features.assign(local_hour=local_hour))


WEATHER = ("temperature", "heating", "cooling")

# Compared on 2025 only. The first one is used everywhere else.
CANDIDATES: dict[str, Callable[[], Model]] = {
    "One ridge per hour": HourlyRidge,
    "Same, without the weather": lambda: HourlyRidge(without=WEATHER),
    "Boosted trees": BoostedTrees,
}
