"""The whole page, with Streamlit's own test tool and files made in memory."""

from datetime import date, datetime, timedelta
from pathlib import Path
from string import Formatter

import pytest

pytest.importorskip("streamlit")

import feed
import requests
import streamlit as st
import texts
from publisher import Publisher
from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).parents[2] / "dashboard" / "app.py")
TODAY = date(2026, 12, 29)


@pytest.fixture
def run(monkeypatch):
    """Run the page at 17:00 on a given day, from given files."""

    def _run(publisher, today=TODAY, lang="en"):
        moment = datetime(today.year, today.month, today.day, 17, tzinfo=feed.PARIS)
        monkeypatch.setattr(feed, "now", lambda: moment)
        monkeypatch.setattr(feed, "download", publisher.fetch)
        app = AppTest.from_file(APP, default_timeout=30)
        app.query_params["lang"] = lang
        return app.run()

    st.cache_data.clear()
    yield _run
    st.cache_data.clear()


def charts_of(app):
    return len(app.get("vega_lite_chart"))


def words(app):
    kinds = ("subheader", "markdown", "caption", "info", "warning", "error")
    return "\n".join(element.value for kind in kinds for element in getattr(app, kind))


@pytest.mark.parametrize(
    ("lang", "title", "waiting"),
    [
        ("en", "Forecast for tomorrow, Wednesday 30 December", "No result yet"),
        ("fr", "Prévision pour demain, mercredi 30 décembre", "Pas encore de résultat"),
    ],
)
def test_page_in_both_languages(run, lang, title, waiting):
    app = run(Publisher(TODAY), lang=lang)
    assert not app.exception
    assert app.subheader[0].value == title
    assert waiting in app.info[0].value
    assert not app.warning and not app.error
    assert charts_of(app) == 3
    assert app.metric[0].value == texts.gw(62_500, lang)


def test_language_switch(run):
    app = run(Publisher(TODAY), lang="fr")
    app.segmented_control(key="lang").set_value("en").run()
    assert app.title[0].value == texts.TEXTS["en"]["title"]
    assert app.query_params["lang"] in ("en", ["en"])


def test_live_scores_replace_the_waiting_message(run):
    app = run(Publisher(TODAY, live_days=5))
    assert not app.exception and not app.info
    assert "over 84 hours measured since Saturday 26 December" in words(app)
    assert charts_of(app) == 4


@pytest.mark.parametrize(
    "today",
    [date(2026, 12, 31), date(2026, 3, 28), date(2026, 10, 24), date(2026, 10, 25)],
)
def test_calendar_edges(run, today):
    app = run(Publisher(today, live_days=3), today)
    assert not app.exception and not app.error
    assert charts_of(app) == 4


def test_old_data_shows_a_warning(run):
    app = run(Publisher(TODAY), TODAY + timedelta(days=3))
    assert not app.exception
    assert any("Old data" in warning.value for warning in app.warning)


def test_nothing_published(run):
    class Empty(Publisher):
        def fetch(self, path):
            return None

    app = run(Empty(TODAY))
    assert not app.exception
    assert charts_of(app) == 0
    assert "No recent forecast is available" in words(app)


def test_no_connection_then_recovery(run):
    class Down(Publisher):
        def fetch(self, path):
            raise requests.ConnectionError(path)

    app = run(Down(TODAY))
    assert not app.exception
    assert "Some files could not be read" in app.error[0].value
    # The failure is not kept in the cache.
    app = run(Publisher(TODAY))
    assert not app.error and charts_of(app) == 3


def test_both_languages_have_the_same_sentences():
    assert texts.TEXTS["fr"].keys() == texts.TEXTS["en"].keys()
    for key, french in texts.TEXTS["fr"].items():
        fields = [
            {field for _, field, _, _ in Formatter().parse(sentence) if field}
            for sentence in (french, texts.TEXTS["en"][key])
        ]
        assert fields[0] == fields[1], key


def test_formats():
    assert texts.mw(1234.4, "fr") == "1\u202f234 MW"
    assert texts.mw(1234.4, "en") == "1,234 MW"
    assert texts.percent(1.84, 2, "fr") == "1,84 %"
    assert texts.gw(float("nan"), "en") == "–"
    assert texts.clock(datetime(2026, 12, 29, 6, 5), "fr") == "6 h 05"
    assert texts.long_date(date(2027, 1, 1), "fr") == "vendredi 1er janvier"
