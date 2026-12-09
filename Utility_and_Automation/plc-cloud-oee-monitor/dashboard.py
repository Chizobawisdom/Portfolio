"""Auto-refreshing production dashboard for the SQLite log from logger.py."""

import sqlite3
from pathlib import Path

import plotly.graph_objects as go
from dash import Dash, dcc, html
from dash.dependencies import Input, Output

from oee_calculate import compute_oee, load_readings

DB_PATH = "oee_data.db"
IDEAL_CYCLE_TIME_SECONDS = 2.0
REFRESH_INTERVAL_MS = 3000

COLORS = {
    "cycles": "#4f46e5",
    "good": "#07806d",
    "reject": "#c04359",
    "downtime": "#ffe1e6",
    "ink": "#14223b",
    "muted": "#52627a",
    "grid": "#e6ebf4",
}
GRAPH_CONFIG = {"displaylogo": False}


def find_fault_episodes(readings):
    """Return the timestamp range of each logged fault."""
    episodes = []
    fault_start = None

    for reading in readings:
        if reading["faulted"] and fault_start is None:
            fault_start = reading["timestamp"]
        elif not reading["faulted"] and fault_start is not None:
            episodes.append((fault_start, reading["timestamp"]))
            fault_start = None

    if fault_start is not None:
        episodes.append((fault_start, readings[-1]["timestamp"]))

    return episodes


def build_kpi_cards(result=None):
    metrics = [
        ("oee", "Overall effectiveness", "Availability × Performance × Quality"),
        ("availability", "Availability", "Uptime over the logged period"),
        ("performance", "Performance", f"Against a {IDEAL_CYCLE_TIME_SECONDS:g} s ideal cycle"),
        ("quality", "Quality", "Good parts per production cycle"),
    ]
    cards = []
    for key, label, description in metrics:
        value = result[key] * 100 if result is not None else None
        display_value = (
            [f"{value:.1f}", html.Span("%", className="kpi-unit")] if value is not None else "—"
        )
        fill_width = min(100, max(0, value)) if value is not None else 0
        cards.append(html.Div([
            html.H2(label, className="kpi-label"),
            html.Div(display_value, className="kpi-value"),
            html.Div(
                html.Div(className="kpi-fill", style={"width": f"{fill_width}%"}),
                className="kpi-track",
                **{"aria-hidden": "true"},
            ),
            html.P(description, className="kpi-description"),
        ], className=f"kpi-card kpi-{key}"))

    return cards


def chart_figure():
    return go.Figure(layout={
        "template": "plotly_white",
        "paper_bgcolor": "rgba(0,0,0,0)",
        "plot_bgcolor": "rgba(0,0,0,0)",
        "font": {"family": "Inter, Segoe UI, sans-serif", "color": COLORS["muted"], "size": 12},
    })


def empty_figure(message):
    fig = chart_figure()
    fig.update_xaxes(visible=False)
    fig.update_yaxes(visible=False)
    fig.update_layout(margin=dict(l=0, r=0, t=0, b=0))
    fig.add_annotation(text=message, x=0.5, y=0.5, xref="paper", yref="paper", showarrow=False)
    return fig


def build_timeline_figure(readings):
    fig = chart_figure()
    timestamps = [reading["timestamp"] for reading in readings]
    series = [
        ("cycle_count", "Cycles", COLORS["cycles"], "solid"),
        ("good_count", "Good parts", COLORS["good"], "solid"),
        ("reject_count", "Rejects", COLORS["reject"], "dot"),
    ]

    for key, label, color, dash in series:
        fig.add_trace(go.Scatter(
            x=timestamps,
            y=[reading[key] for reading in readings],
            name=label,
            mode="lines" if len(readings) > 1 else "markers",
            line=dict(color=color, width=2.5, shape="hv", dash=dash),
            marker=dict(color=color, size=7),
            hovertemplate="%{y:,}",
        ))

    for start, end in find_fault_episodes(readings):
        if start == end:
            fig.add_vline(x=start, line=dict(color=COLORS["reject"], width=2, dash="dot"))
        else:
            fig.add_vrect(
                x0=start,
                x1=end,
                fillcolor=COLORS["downtime"],
                line_width=0,
                layer="below",
            )

    fig.update_layout(
        uirevision="production-timeline",
        margin=dict(l=43, r=17, t=48, b=39),
        hovermode="x unified",
        hoverlabel=dict(bgcolor="white", bordercolor=COLORS["grid"]),
        legend=dict(orientation="h", x=0, y=1, yanchor="bottom", font=dict(size=11)),
    )
    fig.update_xaxes(
        type="date", nticks=6, hoverformat="%d %b %Y · %H:%M:%S UTC",
        showgrid=False, showline=True, linecolor=COLORS["grid"], automargin=True,
    )
    fig.update_yaxes(
        gridcolor=COLORS["grid"], zeroline=False, rangemode="tozero",
        tickformat="~s", nticks=6, automargin=True,
    )
    return fig


def build_quality_figure(good_count, reject_count):
    total = good_count + reject_count
    fig = chart_figure()
    fig.add_trace(go.Pie(
        labels=["Good parts", "Rejects"] if total else ["No parts counted"],
        values=[good_count, reject_count] if total else [1],
        marker=dict(colors=[COLORS["good"], COLORS["reject"]] if total else [COLORS["grid"]]),
        hole=0.78,
        sort=False,
        direction="clockwise",
        textinfo="none",
        hovertemplate="%{label}<br>%{value:,} (%{percent})<extra></extra>" if total else None,
        hoverinfo=None if total else "skip",
    ))
    fig.update_layout(margin=dict(l=12, r=12, t=9, b=9), showlegend=False)
    fig.add_annotation(
        text=f"<b>{total:,}</b><br><span style='font-size:12px'>Counted parts</span>",
        x=0.5, y=0.5, showarrow=False, font=dict(size=31, color=COLORS["ink"]),
    )
    return fig


def build_quality_breakdown(good_count=None, reject_count=None):
    total = good_count + reject_count if good_count is not None else 0
    return [
        html.Div([
            html.Dt([
                html.Span(className=f"swatch swatch-{color}", **{"aria-hidden": "true"}),
                label,
            ]),
            html.Dd([
                html.Strong(f"{count:,}" if count is not None else "—"),
                html.Span(f"{count / total:.1%}" if total else "—", className="quality-share"),
            ]),
        ], className="quality-detail")
        for label, count, color in [
            ("Good parts", good_count, "good"),
            ("Rejects", reject_count, "reject"),
        ]
    ]


app = Dash(__name__, meta_tags=[{"name": "viewport", "content": "width=device-width, initial-scale=1"}])
app.title = "PLC-to-Cloud OEE Monitor"

app.layout = html.Div([
    html.Header(
        html.Div([
            html.Div([
                html.Span([html.Span(), html.Span(), html.Span()], className="brand-icon",
                          **{"aria-hidden": "true"}),
                html.Span("PLC-to-Cloud OEE Monitor"),
            ], className="brand"),
            html.Span(f"Auto-refresh · {REFRESH_INTERVAL_MS // 1000}s", className="refresh-label"),
        ], className="container topbar-inner"),
        className="topbar",
    ),
    html.Main([
        html.Div([
            html.Div([
                html.H1("Production overview"),
                html.P("Simulated OpenPLC production line", className="page-description"),
            ]),
            html.Div([
                html.Div("Latest reading", className="reading-label"),
                html.Div("Waiting for data", id="latest-reading", className="reading-value"),
            ], className="reading"),
        ], className="overview"),
        html.Section(
            build_kpi_cards(), id="kpi-row", className="kpi-grid",
            **{"aria-label": "Equipment effectiveness metrics"},
        ),
        html.Div([
            html.Section([
                html.Div([
                    html.Div([
                        html.H2("Production trend", id="timeline-heading"),
                        html.P("Cumulative part counts · UTC", className="panel-description"),
                    ]),
                    html.Span([
                        html.Span(className="swatch swatch-downtime", **{"aria-hidden": "true"}),
                        "Fault downtime",
                    ], className="downtime-key"),
                ], className="panel-header"),
                html.Div(dcc.Graph(
                    id="timeline-graph", responsive=True, style={"height": "100%"},
                    config=GRAPH_CONFIG, figure=empty_figure("Waiting for production readings"),
                ), className="timeline-graph"),
            ], className="panel", **{"aria-labelledby": "timeline-heading"}),
            html.Section([
                html.Div([
                    html.H2("Part quality", id="quality-heading"),
                    html.P("Good and rejected parts", className="panel-description"),
                ], className="panel-header"),
                html.Div(dcc.Graph(
                    id="quality-graph", responsive=True, style={"height": "100%"},
                    config=GRAPH_CONFIG, figure=empty_figure("Waiting for part counts"),
                ), className="quality-graph"),
                html.Dl(build_quality_breakdown(), id="quality-breakdown", className="quality-list"),
            ], className="panel quality-panel", **{"aria-labelledby": "quality-heading"}),
        ], className="charts"),
        html.Footer([
            html.Span("OpenPLC · SQLite historian"),
            html.Span(id="status-line"),
        ], className="status-line"),
    ], className="container dashboard"),
    dcc.Interval(id="refresh-interval", interval=REFRESH_INTERVAL_MS, n_intervals=0),
])


@app.callback(
    Output("kpi-row", "children"),
    Output("timeline-graph", "figure"),
    Output("quality-graph", "figure"),
    Output("quality-breakdown", "children"),
    Output("latest-reading", "children"),
    Output("status-line", "children"),
    Input("refresh-interval", "n_intervals"),
)
def refresh(_n_intervals):
    try:
        readings = load_readings(DB_PATH) if Path(DB_PATH).is_file() else []
    except ValueError:
        readings = []
    except sqlite3.OperationalError as error:
        if str(error) != "no such table: readings":
            raise
        readings = []

    if not readings:
        return (
            build_kpi_cards(),
            empty_figure("Waiting for production readings"),
            empty_figure("Waiting for part counts"),
            build_quality_breakdown(),
            "Waiting for data",
            "Start logger.py and simulator.py to collect readings.",
        )

    result = compute_oee(readings, IDEAL_CYCLE_TIME_SECONDS)
    good_count = result["good_count"]
    reject_count = result["reject_count"]
    latest_reading = readings[-1]["timestamp"]
    reading_count = f"{len(readings):,} {'reading' if len(readings) == 1 else 'readings'}"

    return (
        build_kpi_cards(result),
        build_timeline_figure(readings),
        build_quality_figure(good_count, reject_count),
        build_quality_breakdown(good_count, reject_count),
        html.Time(latest_reading.strftime("%d %b %Y · %H:%M:%S UTC"), dateTime=latest_reading.isoformat()),
        reading_count,
    )


if __name__ == "__main__":
    app.run(debug=False, port=8050)
