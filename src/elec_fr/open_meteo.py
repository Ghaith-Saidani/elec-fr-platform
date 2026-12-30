"""Hourly temperature for large French cities (Open-Meteo previous runs API)."""

from datetime import UTC, date, datetime, timedelta
from typing import Any, NamedTuple

import pyarrow as pa

from elec_fr.api import DataError, get_json
from elec_fr.months import next_month, tomorrow_in_paris, utc_midnight

URL = "https://previous-runs-api.open-meteo.com/v1/forecast"


class City(NamedTuple):
    latitude: float
    longitude: float
    weight: float


# A city stands for the climate of the regions around it. Its weight is their
# population in millions (geo.api.gouv.fr, December 2026), so that the weights
# cover the whole of metropolitan France once.
CITIES = {
    "Paris": City(48.8534, 2.3488, 18.4),  # Île-de-France, Centre-Val de Loire, Normandie
    "Strasbourg": City(48.5839, 7.7455, 8.4),  # Grand Est, Bourgogne-Franche-Comté
    "Lyon": City(45.7485, 4.8467, 8.2),  # Auvergne-Rhône-Alpes
    "Nantes": City(47.2173, -1.5534, 7.4),  # Pays de la Loire, Bretagne
    "Bordeaux": City(44.8404, -0.5805, 6.2),  # Nouvelle-Aquitaine
    "Toulouse": City(43.6043, 1.4437, 6.1),  # Occitanie
    "Lille": City(50.6330, 3.0586, 6.0),  # Hauts-de-France
    "Marseille": City(43.2970, 5.3811, 5.6),  # Provence-Alpes-Côte d'Azur, Corse
}

# Temperature as it was forecast two days ahead: known when we predict tomorrow.
FORECAST = "temperature_2m_previous_day2"
# Latest model run. It was not known the day before, so training on it would leak the future.
LATEST = "temperature_2m"

SCHEMA = pa.schema(
    [
        pa.field("time", pa.timestamp("ms", tz="UTC"), nullable=False),
        pa.field("city", pa.string(), nullable=False),
        pa.field(FORECAST, pa.float64()),
        pa.field(f"{LATEST}_not_for_training", pa.float64(), nullable=False),
    ]
)

ARCHIVE_START = datetime(2024, 1, 20, 12, tzinfo=UTC)  # no two-day-ahead forecast before


def fetch_month(month: date, now: datetime) -> pa.Table:
    """Download and validate one UTC month, up to the end of tomorrow (Paris date).

    Later days are left out: their "two days ahead" forecast does not exist yet,
    and the API silently fills it with the latest one.
    """
    last_day = min(next_month(month) - timedelta(days=1), tomorrow_in_paris(now))
    params = {
        "latitude": ",".join(str(city.latitude) for city in CITIES.values()),
        "longitude": ",".join(str(city.longitude) for city in CITIES.values()),
        "hourly": f"{FORECAST},{LATEST}",
        "timezone": "GMT",
        "start_date": month.isoformat(),
        "end_date": last_day.isoformat(),
    }
    rows = parse(get_json(URL, params), month, last_day)
    return pa.Table.from_pylist(rows, schema=SCHEMA)


def parse(locations: list[dict[str, Any]], month: date, last_day: date) -> list[dict[str, Any]]:
    """Return one row per city and hour. Raise DataError if anything is missing."""
    if len(locations) != len(CITIES):
        raise DataError(f"Open-Meteo {month:%Y-%m}: {len(locations)} cities")
    hours = ((last_day - month).days + 1) * 24
    times = [utc_midnight(month) + timedelta(hours=i) for i in range(hours)]

    rows = []
    for name, location in zip(CITIES, locations, strict=True):  # same order as the request
        hourly = location["hourly"]
        if [datetime.fromisoformat(f"{time}+00:00") for time in hourly["time"]] != times:
            raise DataError(f"Open-Meteo {month:%Y-%m}: unexpected hours for {name}")
        for time, forecast, latest in zip(times, hourly[FORECAST], hourly[LATEST], strict=True):
            if latest is None or (forecast is None and time >= ARCHIVE_START):
                raise DataError(f"Open-Meteo: no temperature for {name} at {time}")
            rows.append(dict(zip(SCHEMA.names, (time, name, forecast, latest), strict=True)))
    return rows
