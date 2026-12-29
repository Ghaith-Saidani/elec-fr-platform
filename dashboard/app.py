"""Public dashboard. Run it with: streamlit run dashboard/app.py"""

from datetime import date, datetime, timedelta

import charts
import feed
import pandas as pd
import streamlit as st
import texts

LIVE_SERIES = ["demand", "model", "rte", "baseline"]
ENOUGH_HOURS = 14 * 24  # Below two weeks, a live score says little.


@st.cache_data(ttl=600, max_entries=2, show_spinner=False)
def load(today: date) -> feed.Snapshot:
    return feed.load(today)


def table_view(table: pd.DataFrame, lang: str) -> None:
    with st.expander(texts.TEXTS[lang]["table"]):
        st.dataframe(table, hide_index=True)


def hourly_table(table: pd.DataFrame, names: list[str], lang: str) -> pd.DataFrame:
    t = texts.TEXTS[lang]
    paris = table["hour_utc"].dt.tz_convert(feed.PARIS)
    shown = {t["time"]: paris.dt.strftime("%Y-%m-%d %H:%M")}
    for name in names:
        shown[f"{t[name]} (MW)"] = table[charts.COLUMNS[name]].astype(float).round()
    return pd.DataFrame(shown)


def show_status(snapshot: feed.Snapshot, now: datetime, lang: str) -> None:
    t = texts.TEXTS[lang]
    if snapshot.failed:
        st.error(t["failed"], icon=":material/cloud_off:")
    if not snapshot.status:
        st.warning(t["no_status"], icon=":material/schedule:")
        return
    times = {
        "updated": snapshot.status["updated_at_utc"],
        "measured": snapshot.status["last_demand_hour_utc"],
    }
    times = {k: texts.moment(v.tz_convert(feed.PARIS), lang) for k, v in times.items()}
    if feed.is_stale(snapshot.status, now):
        st.warning(t["stale"].format(**times), icon=":material/warning:")
    else:
        st.caption(t["updated"].format(**times))


def show_next(snapshot: feed.Snapshot, today: date, lang: str, dark: bool) -> None:
    t = texts.TEXTS[lang]
    found = feed.next_forecast(snapshot)
    if found is None:
        st.subheader(t["next_title"], anchor=False)
        st.info(t["next_missing"])
        return
    target, table = found
    kind = {today + timedelta(days=1): "tomorrow", today: "today"}.get(target, "next")
    st.subheader(t[kind].format(day=texts.long_date(target, lang)), anchor=False)
    st.badge(t["live"], icon=":material/bolt:", color="blue")
    if target == today:
        st.caption(t["next_old"])
    elif target < today:
        st.warning(t["next_late"], icon=":material/warning:")

    forecast = table.dropna(subset=["forecast_mw"])
    peak = forecast.loc[forecast["forecast_mw"].idxmax()]
    with st.container(horizontal=True):
        st.metric(
            t["peak"].format(hour=texts.clock(peak["hour_utc"].tz_convert(feed.PARIS), lang)),
            texts.gw(peak["forecast_mw"], lang),
        )
        st.metric(t["average"], texts.gw(forecast["forecast_mw"].mean(), lang))
        both = forecast.dropna(subset=["baseline_mw"])
        if len(both):
            change = (both["forecast_mw"].mean() / both["baseline_mw"].mean() - 1) * 100
            sign = "+" if change > 0 else ""
            st.metric(t["versus"], sign + texts.percent(change, 1, lang).replace("-", "−"))

    names = ["demand", "model", "rte", "baseline"]
    names = [name for name in names if table[charts.COLUMNS[name]].notna().any()]
    st.html(charts.legend(names, lang, dark))
    st.caption(t["gw"])
    st.altair_chart(
        charts.hourly_lines(table, names, lang, dark, label_peak=True),
        theme=None,
        alt=t[kind].format(day=texts.long_date(target, lang)),
    )
    made = snapshot.forecast.loc[
        feed.paris_day(snapshot.forecast["hour_utc"]) == target, "made_at_utc"
    ].max()
    notes = [
        t["made_at"].format(
            made=texts.moment(made.tz_convert(feed.PARIS), lang),
            cutoff=texts.short_date(target - timedelta(days=1), lang),
        )
    ]
    if "rte" not in names:
        notes.append(t["no_rte"])
    if "demand" not in names:
        notes.append(t["no_day_before"])
    st.caption(" ".join(notes))
    table_view(hourly_table(table, names, lang), lang)


def show_live(snapshot: feed.Snapshot, today: date, lang: str, dark: bool) -> None:
    t = texts.TEXTS[lang]
    st.subheader(t["live_title"], anchor=False)
    st.badge(t["live"], icon=":material/bolt:", color="blue")
    results = feed.live_results(snapshot)
    scores = feed.score(results)
    hours = int(scores["hours"].iloc[0])
    if not hours:
        first = (
            feed.paris_day(snapshot.forecast["hour_utc"]).min() if len(snapshot.forecast) else None
        )
        if first and first >= today:
            st.info(t["live_waiting"].format(day=texts.long_date(first, lang)))
        else:
            st.info(t["live_empty"])
        return
    since = feed.paris_day(results["hour_utc"]).min()
    note = t["live_hours"].format(hours=hours, day=texts.long_date(since, lang))
    st.markdown(note + (f" {t['live_few']}" if hours < ENOUGH_HOURS else ""))
    scores = scores.set_index("forecast")
    st.html(charts.error_bars(scores, list(scores.index), lang, dark, scores["mae_mw"].max()))
    last = feed.paris_day(results["hour_utc"]).max()
    week = feed.last_days(results, last, min(7, (last - since).days + 1))
    st.markdown(f"**{t['live_chart']}**")
    st.html(charts.legend(LIVE_SERIES, lang, dark))
    st.caption(t["gw"])
    st.altair_chart(
        charts.hourly_lines(week, LIVE_SERIES, lang, dark), theme=None, alt=t["live_chart"]
    )
    table_view(hourly_table(week, LIVE_SERIES, lang), lang)


def show_backtest(snapshot: feed.Snapshot, lang: str, dark: bool) -> None:
    t = texts.TEXTS[lang]
    st.subheader(t["backtest_title"], anchor=False)
    st.badge(t["replay"], icon=":material/history:", color="gray")
    if snapshot.scores.empty:
        st.info(t["backtest_missing"])
    else:
        st.markdown(t["backtest_intro"])
        everything = feed.published_scores(snapshot.scores, "all", "all")
        real_time = feed.published_scores(snapshot.scores, "data_status", "real_time")
        consolidated = feed.published_scores(snapshot.scores, "data_status", "consolidated")
        names = ["model", "rte_corrected", "rte", "baseline"]
        top = max(everything["mae_mw"].max(), real_time["mae_mw"].max())
        for column, title, scores in zip(
            st.columns(2, gap="large"),
            ("all_year", "real_time"),
            (everything, real_time),
            strict=True,
        ):
            with column:
                hours = texts.number(scores["hours"].iloc[0], 0, lang)
                st.markdown(f"**{t[title]}** ({hours} h)")
                st.caption(t["error_unit"])
                st.html(charts.error_bars(scores, names, lang, dark, top))
        ratio = everything.loc["baseline", "mae_mw"] / everything.loc["model", "mae_mw"]
        st.markdown(
            t["honest"].format(
                ratio=texts.number(ratio, 1, lang),
                offset=texts.gw(-consolidated.loc["rte", "bias_mw"], lang),
            )
        )
        st.markdown(f"{t['metrics']} [{t['report']}]({texts.REPORT})")
    if snapshot.backtest.empty:
        return

    st.markdown(f"**{t['replay_chart']}**")
    days = feed.paris_day(snapshot.backtest["hour_utc"])
    last = st.date_input(
        t["replay_date"],
        value=days.max(),
        min_value=days.min() + timedelta(days=6),
        max_value=days.max(),
        format="DD/MM/YYYY",
        key="replay_date",
        width=200,
    )
    week = feed.last_days(snapshot.backtest, last or days.max(), 7)
    st.html(charts.legend(LIVE_SERIES, lang, dark))
    st.caption(t["gw"])
    st.altair_chart(
        charts.hourly_lines(week, LIVE_SERIES, lang, dark), theme=None, alt=t["replay_chart"]
    )
    table_view(hourly_table(week, LIVE_SERIES, lang), lang)


def show_generation(snapshot: feed.Snapshot, lang: str, dark: bool) -> None:
    t = texts.TEXTS[lang]
    st.subheader(t["generation_title"], anchor=False)
    mix = feed.generation_mix(snapshot.generation)
    if mix.empty:
        st.info(t["generation_missing"])
        return
    last = mix.iloc[-1]
    st.markdown(t["generation_day"].format(day=texts.long_date(last["local_date"], lang)))
    with st.container(horizontal=True):
        for share in ("nuclear_share", "renewable_share"):
            st.metric(t[share], texts.percent(last[share] * 100, 0, lang))
        exports = last["net_exports_mw"]
        st.metric(t["net_exports" if exports >= 0 else "net_imports"], texts.gw(abs(exports), lang))
        st.metric(t["co2"], f"{texts.number(last['co2_g_per_kwh'], 0, lang)} g")
    names = list(feed.SOURCES)
    st.markdown(f"**{t['generation_chart']}**")
    st.html(charts.legend(names, lang, dark))
    st.altair_chart(
        charts.daily_generation(mix, names, lang, dark), theme=None, alt=t["generation_chart"]
    )
    shown = {t["date"]: [day.isoformat() for day in mix["local_date"]]}
    shown |= {f"{t[name]} (MW)": mix[name].round() for name in names}
    table_view(pd.DataFrame(shown), lang)


def choose_language() -> str:
    """The language of the link (?lang=fr), else the browser's. A click updates the link."""
    if "lang" not in st.session_state:
        browser = "fr" if (st.context.locale or "").lower().startswith("fr") else "en"
        asked = st.query_params.get("lang")
        st.session_state["lang"] = asked if asked in texts.TEXTS else browser
    lang = st.segmented_control(
        "Langue / Language",
        list(texts.TEXTS),
        required=True,
        format_func={"fr": "Français", "en": "English"}.get,
        key="lang",
        label_visibility="collapsed",
    )
    st.query_params["lang"] = lang
    return lang


def main() -> None:
    st.set_page_config(page_title="elec-fr-platform", page_icon="⚡", layout="centered")
    lang = choose_language()
    t = texts.TEXTS[lang]
    dark = st.context.theme.type == "dark"
    now = feed.now()
    today = now.astimezone(feed.PARIS).date()

    st.title(t["title"], anchor=False)
    st.markdown(t["intro"])
    snapshot = load(today)
    if snapshot.failed:
        load.clear()  # Try again at the next visit instead of keeping a failure for ten minutes.
    show_status(snapshot, now, lang)
    show_next(snapshot, today, lang, dark)
    st.divider()
    show_live(snapshot, today, lang, dark)
    st.divider()
    show_backtest(snapshot, lang, dark)
    st.divider()
    show_generation(snapshot, lang, dark)
    st.divider()
    st.markdown(t["about"].format(repo=texts.REPO))
    st.caption(t["sources"])


main()
