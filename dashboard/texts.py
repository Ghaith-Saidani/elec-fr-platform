"""Every sentence of the app, in French and in English, and number and date formats."""

from datetime import date

import pandas as pd

REPO = "https://github.com/Ghaith-Saidani/elec-fr-platform"
REPORT = f"{REPO}/blob/main/docs/reports/phase-4-forecast.md"

DAYS = {
    "fr": ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"],
    "en": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
}
MONTHS = {
    "fr": "janvier février mars avril mai juin juillet août septembre octobre novembre décembre",
    "en": "January February March April May June July August September October November December",
}
SHORT_MONTHS = {
    "fr": "janv. févr. mars avr. mai juin juil. août sept. oct. nov. déc.",
    "en": "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec",
}

TEXTS = {
    "fr": {
        "title": "Prévision de la demande d'électricité en France",
        "intro": "Chaque jour, un pipeline collecte les données de RTE et de la météo, puis un "
        "modèle prévoit la consommation de chaque heure du lendemain.",
        "updated": "Données mises à jour le {updated}. Dernière heure mesurée : {measured}. "
        "Heures de Paris.",
        "stale": "Données anciennes : dernière mise à jour le {updated}, dernière heure mesurée "
        "le {measured}. Le pipeline quotidien ou la source est en retard.",
        "no_status": "La date des données est indisponible pour le moment.",
        "failed": "Certains fichiers n'ont pas pu être lus. Une partie de la page peut manquer : "
        "réessayez dans quelques minutes.",
        "live": "En direct",
        "replay": "Simulation, pas en direct",
        "next_title": "Prochaine prévision",
        "next": "Prévision pour le {day}",
        "tomorrow": "Prévision pour demain, {day}",
        "today": "Prévision pour aujourd'hui, {day}",
        "next_missing": "Aucune prévision récente n'est disponible.",
        "next_old": "La prévision de demain n'est pas encore publiée. Le pipeline tourne chaque "
        "jour à 16 h 17 et peut démarrer en retard.",
        "next_late": "Ce jour est passé : aucune prévision plus récente n'a été publiée.",
        "made_at": "Prévision faite le {made}, avec la demande mesurée jusqu'au {cutoff} à 0 h.",
        "peak": "Pic prévu à {hour}",
        "average": "Moyenne prévue",
        "versus": "Par rapport à la semaine précédente",
        "no_rte": "La prévision de RTE pour ce jour n'est pas encore publiée dans nos données.",
        "no_day_before": "La demande de la veille n'est pas disponible.",
        "demand": "Demande mesurée",
        "model": "Notre modèle",
        "rte": "Prévision de RTE",
        "baseline": "Même heure, semaine précédente",
        "rte_corrected": "RTE, décalage habituel retiré",
        "gw": "Puissance moyenne (GW)",
        "live_title": "Résultats en direct",
        "live_waiting": "Pas encore de résultat. La première prévision en direct porte sur le "
        "{day} : son erreur apparaîtra ici dès que la demande aura été mesurée.",
        "live_empty": "Aucune prévision en direct récente n'a pu être comparée à la demande.",
        "live_hours": "Erreur moyenne sur {hours} heures mesurées depuis le {day}, les mêmes pour "
        "les trois prévisions.",
        "live_few": "C'est encore trop peu pour conclure.",
        "live_chart": "Les sept derniers jours mesurés",
        "backtest_title": "Le modèle est-il bon ? Test sur 2026",
        "backtest_intro": "Le modèle a été rejoué sur chaque jour de 2026, avec uniquement les "
        "données disponibles la veille.",
        "all_year": "Toute la période",
        "real_time": "Données en temps réel seulement (nov. et déc.)",
        "error_unit": "Erreur moyenne (MAE), plus court = mieux",
        "metrics": "**MAE** : l'écart moyen entre la prévision et la demande réelle, en mégawatts "
        "(MW) ; **MAPE** : le même écart en pourcentage de la demande.",
        "honest": "**Le modèle ne bat pas vraiment RTE.** Il divise par {ratio} l'erreur de la "
        "méthode simple « même heure, semaine précédente ». Il fait mieux que la prévision "
        "publiée par RTE, mais celle-ci est en moyenne {offset} sous la demande consolidée. "
        "Sans ce décalage, RTE est devant. Sur les données en temps réel, RTE est devant sans "
        "aucune correction.",
        "report": "Méthode et résultats détaillés",
        "backtest_missing": "Les résultats du test 2026 sont indisponibles pour le moment.",
        "replay_chart": "Sept jours du test, heure par heure",
        "replay_date": "Dernier jour affiché",
        "generation_title": "Comment cette électricité est produite",
        "generation_missing": "Les données de production sont indisponibles pour le moment.",
        "generation_day": "Le {day}, dernier jour complet :",
        "nuclear_share": "Nucléaire",
        "renewable_share": "Renouvelables",
        "net_exports": "Exportations nettes",
        "net_imports": "Importations nettes",
        "co2": "CO₂ par kWh produit",
        "generation_chart": "Production moyenne par jour, en GW",
        "nuclear": "Nucléaire",
        "wind": "Éolien",
        "solar": "Solaire",
        "hydro": "Hydraulique",
        "bioenergy": "Bioénergies",
        "fossil": "Gaz, charbon, fioul",
        "table": "Voir les chiffres",
        "time": "Heure de Paris",
        "date": "Jour",
        "forecast_name": "Prévision",
        "share_of_generation": "de la production",
        "sources": "**Sources** : éco2mix, RTE via [ODRÉ](https://odre.opendatasoft.com/) "
        "([Licence Ouverte 2.0](https://www.etalab.gouv.fr/licence-ouverte-open-licence/)). "
        "Météo : [Open-Meteo.com](https://open-meteo.com/) "
        "([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)). Données transformées : "
        "moyennes par heure et par jour.",
        "about": "**Projet de Ghaith Saidani** : Python, Airflow, dbt, BigQuery, scikit-learn, "
        "Streamlit. [Code et documentation sur GitHub]({repo}).",
    },
    "en": {
        "title": "Electricity demand forecast for France",
        "intro": "Every day, a pipeline collects data from RTE, the French grid operator, and the "
        "weather. A model then forecasts demand for each hour of the next day.",
        "updated": "Data updated on {updated}. Last measured hour: {measured}. Paris time.",
        "stale": "Old data: last updated on {updated}, last measured hour on {measured}. "
        "The daily pipeline or the source is late.",
        "no_status": "The date of the data is not available right now.",
        "failed": "Some files could not be read. Part of the page may be missing: "
        "try again in a few minutes.",
        "live": "Live",
        "replay": "Replay, not live",
        "next_title": "Next forecast",
        "next": "Forecast for {day}",
        "tomorrow": "Forecast for tomorrow, {day}",
        "today": "Forecast for today, {day}",
        "next_missing": "No recent forecast is available.",
        "next_old": "Tomorrow's forecast is not published yet. The pipeline runs every day at "
        "16:17 and may start late.",
        "next_late": "This day has passed: no newer forecast has been published.",
        "made_at": "Forecast made on {made}, using demand measured up to 00:00 on {cutoff}.",
        "peak": "Expected peak at {hour}",
        "average": "Expected average",
        "versus": "Compared with last week",
        "no_rte": "RTE's forecast for this day is not in our data yet.",
        "no_day_before": "Demand for the day before is not available.",
        "demand": "Measured demand",
        "model": "Our model",
        "rte": "RTE's forecast",
        "baseline": "Same hour last week",
        "rte_corrected": "RTE, usual offset removed",
        "gw": "Average power (GW)",
        "live_title": "Live results",
        "live_waiting": "No result yet. The first live forecast is for {day}: its error will "
        "appear here once demand has been measured.",
        "live_empty": "No recent live forecast could be compared with demand.",
        "live_hours": "Average error over {hours} hours measured since {day}, the same hours for "
        "all three forecasts.",
        "live_few": "This is still too few to draw a conclusion.",
        "live_chart": "The last seven measured days",
        "backtest_title": "Is the model any good? Test on 2026",
        "backtest_intro": "The model was replayed on every day of 2026, using only the data "
        "available the day before.",
        "all_year": "Whole period",
        "real_time": "Real-time data only (Nov and Dec)",
        "error_unit": "Average error (MAE), shorter is better",
        "metrics": "**MAE** is the average gap between the forecast and actual demand, in "
        "megawatts (MW); **MAPE** is the same gap as a percentage of demand.",
        "honest": "**The model does not really beat RTE.** It divides the error of the simple "
        "“same hour last week” method by {ratio}. It does better than the forecast RTE "
        "publishes, but that forecast sits {offset} below consolidated demand on average. "
        "Without this offset, RTE is ahead. On real-time data, RTE is ahead without any "
        "correction.",
        "report": "Method and detailed results",
        "backtest_missing": "The 2026 test results are not available right now.",
        "replay_chart": "Seven days of the test, hour by hour",
        "replay_date": "Last day shown",
        "generation_title": "How this electricity is generated",
        "generation_missing": "Generation data is not available right now.",
        "generation_day": "On {day}, the last complete day:",
        "nuclear_share": "Nuclear",
        "renewable_share": "Renewables",
        "net_exports": "Net exports",
        "net_imports": "Net imports",
        "co2": "CO₂ per kWh generated",
        "generation_chart": "Average generation per day, in GW",
        "nuclear": "Nuclear",
        "wind": "Wind",
        "solar": "Solar",
        "hydro": "Hydro",
        "bioenergy": "Bioenergy",
        "fossil": "Gas, coal, oil",
        "table": "See the numbers",
        "time": "Paris time",
        "date": "Day",
        "forecast_name": "Forecast",
        "share_of_generation": "of generation",
        "sources": "**Sources**: éco2mix, RTE through [ODRÉ](https://odre.opendatasoft.com/) "
        "([Licence Ouverte 2.0](https://www.etalab.gouv.fr/licence-ouverte-open-licence/)). "
        "Weather data by [Open-Meteo.com](https://open-meteo.com/) "
        "([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)). Data was changed: hourly "
        "and daily averages.",
        "about": "**A project by Ghaith Saidani**: Python, Airflow, dbt, BigQuery, scikit-learn, "
        "Streamlit. [Code and documentation on GitHub]({repo}).",
    },
}


def number(value: float, decimals: int, lang: str) -> str:
    """1,234.5 in English and 1 234,5 in French. A dash if there is no value."""
    if pd.isna(value):
        return "–"
    text = f"{value:,.{decimals}f}"
    if lang == "fr":
        text = text.replace(",", "\u202f").replace(".", ",")
    return text


def mw(value: float, lang: str) -> str:
    return f"{number(value, 0, lang)} MW" if pd.notna(value) else "–"


def gw(value_mw: float, lang: str) -> str:
    return f"{number(value_mw / 1000, 1, lang)} GW" if pd.notna(value_mw) else "–"


def percent(value: float, decimals: int, lang: str) -> str:
    return number(value, decimals, lang) + (" %" if lang == "fr" else "%")


def long_date(day: date, lang: str) -> str:
    """Wednesday 30 December, or mercredi 30 décembre."""
    number = "1er" if lang == "fr" and day.day == 1 else day.day
    return f"{DAYS[lang][day.weekday()]} {number} {MONTHS[lang].split()[day.month - 1]}"


def short_date(day: date, lang: str) -> str:
    return f"{day.day} {SHORT_MONTHS[lang].split()[day.month - 1]}"


def clock(moment: pd.Timestamp, lang: str) -> str:
    """14:00 in English and 14 h in French."""
    if lang == "en":
        return f"{moment:%H:%M}"
    return f"{moment.hour} h" + (f" {moment.minute:02}" if moment.minute else "")


def moment(paris_time: pd.Timestamp, lang: str) -> str:
    """29 Dec 2026, 16:30. The year is needed when the data is old."""
    day = f"{short_date(paris_time.date(), lang)} {paris_time.year}"
    return f"{day}{' à ' if lang == 'fr' else ', '}{clock(paris_time, lang)}"
