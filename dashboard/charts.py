"""Charts. Colours follow the series, and were checked for colour blindness in both themes."""

from datetime import date
from html import escape

import altair as alt
import pandas as pd
import texts
from feed import PARIS

# Series -> (light theme, dark theme).
COLOURS = {
    "demand": ("#191919", "#efefef"),
    "model": ("#257de0", "#338ced"),
    "rte": ("#f47230", "#e76624"),
    "rte_corrected": ("#f47230", "#e76624"),
    "baseline": ("#00b894", "#00a888"),
    # Stacked in this order, which keeps neighbours easy to tell apart.
    "nuclear": ("#6a4ce2", "#9887ef"),
    "wind": ("#00b894", "#00a888"),
    "solar": ("#f2a600", "#d28e05"),
    "hydro": ("#257de0", "#338ced"),
    "bioenergy": ("#008a17", "#0aac23"),
    "fossil": ("#ee7fac", "#e24d8b"),
}
INK = ("#191919", "#efefef")
MUTED = ("#666666", "#9c9c9c")
GRID = ("#e7e7e7", "#303030")
SURFACE = ("#ffffff", "#191919")

COLUMNS = {
    "demand": "demand_mw",
    "model": "forecast_mw",
    "rte": "rte_forecast_mw",
    "baseline": "baseline_mw",
}


def colour(name: str, dark: bool) -> str:
    return COLOURS[name][dark]


def legend(names: list[str], lang: str, dark: bool) -> str:
    """HTML legend: it wraps on a phone, which a chart legend does not."""
    items = "".join(
        f'<span style="white-space:nowrap"><span aria-hidden="true" style="display:inline-block;'
        f"width:12px;height:12px;border-radius:3px;margin-right:6px;vertical-align:-1px;"
        f'background:{colour(name, dark)}"></span>{escape(texts.TEXTS[lang][name])}</span>'
        for name in names
    )
    return f'<div style="display:flex;flex-wrap:wrap;gap:4px 18px;font-size:14px">{items}</div>'


def error_bars(scores: pd.DataFrame, names: list[str], lang: str, dark: bool, top: float) -> str:
    """HTML bars, sorted from best to worst. Each label sits above its bar, so it never wraps."""
    rows = ""
    for name, row in scores.loc[names].sort_values("mae_mw").iterrows():
        weight = 600 if name == "model" else 400
        rows += (
            f'<div style="display:flex;justify-content:space-between;gap:12px;font-size:15px;'
            f'font-weight:{weight}"><span>{escape(texts.TEXTS[lang][name])}</span>'
            f'<span style="white-space:nowrap">{texts.mw(row["mae_mw"], lang)} · '
            f"{texts.percent(row['mape_pct'], 2, lang)}</span></div>"
            f'<div aria-hidden="true" style="height:12px;margin:4px 0 14px;'
            f"width:{row['mae_mw'] / top * 100:.1f}%;border-radius:0 4px 4px 0;"
            f'background:{colour(name, dark)}"></div>'
        )
    return f"<div>{rows}</div>"


def _style(chart: alt.LayerChart, dark: bool, height: int) -> alt.LayerChart:
    font = "Source Sans, system-ui, sans-serif"
    return (
        chart.properties(height=height, background="transparent")
        .configure_view(stroke=None)
        .configure_axis(
            labelColor=MUTED[dark],
            labelFontSize=12,
            labelFont=font,
            gridColor=GRID[dark],
            domainColor=GRID[dark],
            tickColor=GRID[dark],
            title=None,
        )
        .configure_text(font=font)
    )


def _milliseconds(hours: pd.Series) -> pd.Series:
    return hours.astype("datetime64[ms, UTC]").astype("int64")


def hourly_lines(
    table: pd.DataFrame, names: list[str], lang: str, dark: bool, *, label_peak: bool = False
) -> alt.LayerChart:
    """Demand and forecasts by hour, in GW, on a Paris time axis.

    The axis holds plain numbers (UTC milliseconds) with labels written here. The browser never
    converts a time, so the page is the same from any country and on clock-change days.
    """
    paris = table["hour_utc"].dt.tz_convert(PARIS)
    wide = pd.DataFrame({"x": _milliseconds(table["hour_utc"])})
    wide["when"] = [
        f"{texts.short_date(t.date(), lang)}, {texts.clock(t, lang)}"
        + (f" ({t.strftime('UTC%z')[:-2]})" if repeated else "")
        for t, repeated in zip(
            paris, paris.dt.tz_localize(None).duplicated(keep=False), strict=True
        )
    ]
    for name in names:
        wide[name] = [texts.mw(value, lang) for value in table[COLUMNS[name]]]

    # Demand is drawn last, on top.
    order = sorted(names, key=lambda name: name == "demand")
    long = pd.concat(
        pd.DataFrame(
            {"x": wide["x"], "series": name, "gw": table[COLUMNS[name]].astype(float) / 1000}
        )
        for name in order
    )

    days = paris.dt.date.nunique()
    midnights = paris.dt.hour == 0
    chosen = midnights if days > 2 else paris.dt.hour % 6 == 0
    labels = {
        str(x): texts.short_date(t.date(), lang) if t.hour == 0 else texts.clock(t, lang)
        for x, t in zip(wide["x"][chosen], paris[chosen], strict=True)
    }
    x = alt.X(
        "x:Q",
        scale=alt.Scale(domain=[int(wide["x"].min()), int(wide["x"].max())], nice=False),
        axis=alt.Axis(
            values=[int(value) for value in labels],
            labelExpr=f"{labels}[toString(datum.value)]",
            grid=False,
            labelOverlap="greedy",
            labelFlush=False,
        ),
    )
    y = alt.Y("gw:Q", scale=alt.Scale(zero=False), axis=alt.Axis(tickCount=5, domain=False))
    colours = alt.Color(
        "series:N",
        scale=alt.Scale(domain=order, range=[colour(name, dark) for name in order]),
        legend=None,
    )
    nearest = alt.selection_point(
        nearest=True, on="pointerover", fields=["x"], empty=False, clear="pointerout"
    )
    lines = (
        alt.Chart(long)
        .mark_line(strokeWidth=2, strokeJoin="round", strokeCap="round")
        .encode(x=x, y=y, color=colours, detail="series:N")
    )
    dots = (
        alt.Chart(long.dropna())
        .mark_point(size=64, filled=True, stroke=SURFACE[dark], strokeWidth=2)
        .encode(
            x=x,
            y=y,
            color=colours,
            opacity=alt.condition(nearest, alt.value(1), alt.value(0)),
        )
    )
    crosshair = (
        alt.Chart(wide)
        .mark_rule(color=MUTED[dark], strokeWidth=1)
        .encode(
            x=x,
            opacity=alt.condition(nearest, alt.value(1), alt.value(0)),
            tooltip=[
                alt.Tooltip("when:N", title=texts.TEXTS[lang]["time"]),
                *(alt.Tooltip(f"{name}:N", title=texts.TEXTS[lang][name]) for name in names),
            ],
        )
        .add_params(nearest)
    )
    separators = alt.Chart(wide[midnights]).mark_rule(color=GRID[dark], strokeWidth=1).encode(x=x)
    layers = [separators, lines, crosshair, dots]
    if label_peak and table["forecast_mw"].notna().any():
        peak = table["forecast_mw"].idxmax()
        point = pd.DataFrame(
            {
                "x": [wide.loc[peak, "x"]],
                "gw": [table.loc[peak, "forecast_mw"] / 1000],
                "label": [texts.gw(table.loc[peak, "forecast_mw"], lang)],
            }
        )
        marked = alt.Chart(point).encode(x=x, y=y)
        layers += [
            marked.mark_point(
                size=64,
                filled=True,
                opacity=1,
                color=colour("model", dark),
                stroke=SURFACE[dark],
                strokeWidth=2,
            ),
            # A halo first, so that the label stays readable over another line.
            *(
                marked.mark_text(
                    dy=-14, fontSize=13, fontWeight=600, color=INK[dark], **halo
                ).encode(text="label:N")
                for halo in ({"stroke": SURFACE[dark], "strokeWidth": 5}, {})
            ),
        ]
    return _style(alt.layer(*layers), dark, 300)


def daily_generation(mix: pd.DataFrame, names: list[str], lang: str, dark: bool) -> alt.LayerChart:
    """Stacked bars, one per day. The tooltip gives every source of the day."""
    days: list[date] = list(mix["local_date"])
    order = [day.isoformat() for day in days]
    labels = {day.isoformat(): texts.short_date(day, lang) for day in days[::-1][::5]}
    x = alt.X(
        "day:O",
        sort=order,
        scale=alt.Scale(paddingInner=0.25),
        axis=alt.Axis(
            values=[value for value in order if value in labels],
            labelExpr=f"{labels}[datum.value]",
            labelAngle=0,
            labelOverlap="greedy",
            ticks=False,
        ),
    )
    long = pd.concat(
        pd.DataFrame({"day": order, "source": name, "rank": rank, "gw": mix[name] / 1000})
        for rank, name in enumerate(names)
    )
    wide = pd.DataFrame({"day": order, "when": [texts.long_date(day, lang) for day in days]})
    for name in names:
        wide[name] = [texts.gw(value, lang) for value in mix[name]]
    bars = (
        alt.Chart(long)
        .mark_bar(stroke=SURFACE[dark], strokeWidth=1)
        .encode(
            x=x,
            y=alt.Y("gw:Q", stack="zero", axis=alt.Axis(tickCount=5, domain=False)),
            order=alt.Order("rank:Q"),
            color=alt.Color(
                "source:N",
                scale=alt.Scale(domain=names, range=[colour(name, dark) for name in names]),
                legend=None,
            ),
        )
    )
    # Transparent bars over the full height: easy to hit, even on a phone.
    hover = (
        alt.Chart(wide)
        .mark_rect(color=INK[dark])
        .encode(
            x=x,
            opacity=alt.condition(
                alt.selection_point(
                    name="day", on="pointerover", fields=["day"], empty=False, clear="pointerout"
                ),
                alt.value(0.08),
                alt.value(0),
            ),
            tooltip=[
                alt.Tooltip("when:N", title=texts.TEXTS[lang]["date"]),
                *(alt.Tooltip(f"{name}:N", title=texts.TEXTS[lang][name]) for name in names[::-1]),
            ],
        )
        .add_params(
            alt.selection_point(
                name="day", on="pointerover", fields=["day"], empty=False, clear="pointerout"
            )
        )
    )
    return _style(alt.layer(bars, hover), dark, 320)
