"""Published files made in memory, in the same format as the `data` branch."""

import json
from datetime import date, timedelta
from io import BytesIO

import feed
import pandas as pd
import requests


class Publisher:
    """The files as they are on the afternoon of `today`, with demand measured up to noon.

    `live_days` is the number of days forecast live, tomorrow included.
    """

    def __init__(self, today: date, live_days: int = 1):
        self.today = today
        self.live_days = live_days
        self.rte_published = False
        self.last_demand = pd.Timestamp(f"{today} 11:00", tz=feed.PARIS).tz_convert("UTC")
        self.replaced: dict[str, bytes] = {}
        self.down: set[str] = set()

    def fetch(self, path: str) -> bytes | None:
        if path in self.down:
            raise requests.ConnectionError(path)
        if path in self.replaced:
            return self.replaced[path]
        if path == "status.json":
            updated = pd.Timestamp(f"{self.today} 16:30", tz=feed.PARIS).tz_convert("UTC")
            return json.dumps(
                {
                    "updated_at_utc": f"{updated:%Y-%m-%dT%H:%M:%SZ}",
                    "last_demand_hour_utc": f"{self.last_demand:%Y-%m-%dT%H:%M:%SZ}",
                }
            ).encode()
        folder, name = path.split("/")
        table = getattr(self, "_" + folder)(name)
        if table.empty:
            return None
        buffer = BytesIO()
        if path.endswith(".csv"):
            table.to_csv(buffer, index=False, date_format="%Y-%m-%dT%H:%M:%S")
        else:
            table.to_parquet(buffer)
        return buffer.getvalue()

    def _demand(self, name: str) -> pd.DataFrame:
        tomorrow = self.today + timedelta(days=1)
        hours = feed.day_hours(self.today - timedelta(days=40), tomorrow)
        table = pd.DataFrame({"hour_utc": hours})
        hour = table["hour_utc"].dt.hour
        table["demand_mw"] = (50_000.0 + 500 * hour).where(table["hour_utc"] <= self.last_demand)
        table["baseline_mw"] = 53_000.0 + 500 * hour
        known = table["hour_utc"] < pd.Timestamp(tomorrow, tz=feed.PARIS)
        table["rte_forecast_mw"] = (49_000.0 + 500 * hour).where(known | self.rte_published)
        return table[table["hour_utc"].dt.strftime("%Y-%m") == name[:7]]

    def _forecast(self, name: str) -> pd.DataFrame:
        tomorrow = self.today + timedelta(days=1)
        hours = feed.day_hours(tomorrow - timedelta(days=self.live_days - 1), tomorrow)
        table = pd.DataFrame({"hour_utc": hours})
        table["forecast_mw"] = 51_000 + 500 * table["hour_utc"].dt.hour
        table["rte_forecast_mw"] = None
        table["made_at_utc"] = pd.Timestamp(f"{self.today} 15:30", tz="UTC")
        months = feed.paris_day(table["hour_utc"]).astype(str).str[:7]
        return table[months == name[:7]]

    def _generation(self, name: str) -> pd.DataFrame:
        days = [self.today - timedelta(days=back) for back in range(40, 0, -1)]
        table = pd.DataFrame({"local_date": days})
        gigawatts = {
            "nuclear": 40,
            "gas": 1,
            "coal": 1,
            "oil": 1,
            "wind": 8,
            "solar": 2,
            "hydro": 5,
            "bioenergy": 2,
        }
        for source, value in gigawatts.items():
            table[f"{source}_mw"] = value * 1_000.0
        table["net_imports_mw"] = -7_000.0
        table["co2_g_per_kwh"] = 15.0
        return table[table["local_date"].astype(str).str[:7] == name[:7]]

    def _backtest(self, name: str) -> pd.DataFrame:
        if name.endswith(".csv"):
            errors = {"model": 941, "baseline": 3375, "rte": 1316, "rte_corrected": 769}
            groups = [("all", "all"), ("data_status", "consolidated"), ("data_status", "real_time")]
            rows = [
                (*group, forecast, 8685, mae, mae / 510, -1000)
                for group in groups
                for forecast, mae in errors.items()
            ]
            return pd.DataFrame(rows, columns=feed.SCORES)
        table = pd.DataFrame({"hour_utc": feed.day_hours(date(2026, 1, 1), date(2026, 1, 20))})
        for column in feed.BACKTEST[1:]:
            table[column] = 60_000.0
        return table
