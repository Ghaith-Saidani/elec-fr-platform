import csv
from pathlib import Path

from elec_fr.open_meteo import CITIES, LATEST

DBT = Path(__file__).parents[2] / "dbt"


def test_city_weights_seed_matches_the_ingestion():
    with (DBT / "seeds" / "city_weights.csv").open(encoding="utf-8") as file:
        seed = {row["city"]: float(row["weight"]) for row in csv.DictReader(file)}
    assert seed == {name: city.weight for name, city in CITIES.items()}


def test_no_model_reads_the_latest_temperature():
    """It was not known the day before, so using it would leak the future."""
    models = list((DBT / "models").rglob("*.sql"))
    assert models
    assert not [path.name for path in models if LATEST + "_not" in path.read_text("utf-8")]
