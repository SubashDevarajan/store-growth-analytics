"""Store growth dashboard. Run with: streamlit run app.py"""

from __future__ import annotations

import json
from pathlib import Path

import altair as alt
import ollama
import pandas as pd
import streamlit as st

from assistant import guard
from assistant.ask import AssistantError, ask
from assistant.evaluate import load_questions
from pipeline.store import analysis, connect

BLUE, ORANGE, GREY = "#257de0", "#f47230", "#9c9c9c"
RESULTS = Path(__file__).parent / "experiment" / "results.json"

st.set_page_config(page_title="Store growth analytics", layout="wide")


@st.cache_resource
def dashboard_db():
    return connect()


@st.cache_resource
def assistant_db():
    # Separate from the dashboard's database, because locking cannot be undone.
    con = connect()
    guard.lock(con)
    return con


@st.cache_data
def query(name: str, **filters: str | None) -> pd.DataFrame:
    return analysis(dashboard_db(), name, **filters)


def show_table(frame: pd.DataFrame, **kwargs) -> None:
    with st.expander("Show the numbers"):
        st.dataframe(frame, hide_index=True, width="stretch", **kwargs)


def overview() -> None:
    drivers = query("revenue_drivers").set_index("driver")
    st.subheader("January revenue fell 63%, mostly because fewer visits turned into orders")
    st.caption(
        "1 to 25 January 2021 against 1 to 25 December 2020. "
        "Revenue after 25 January was not recorded properly."
    )

    formats = {
        "Revenue": "${:,.0f}",
        "Visits": "{:,.0f}",
        "Orders per visit": "{:.2%}",
        "Revenue per order": "${:,.2f}",
    }
    for column, (name, fmt) in zip(st.columns(4), formats.items(), strict=True):
        row = drivers.loc[name]
        column.metric(name, fmt.format(row.january), f"{row.january / row.december - 1:+.0%} vs December")

    parts = drivers.drop("Revenue").reset_index()
    base = alt.Chart(parts).encode(
        y=alt.Y("driver:N", sort="x", title=None, axis=alt.Axis(labelLimit=200)),
        x=alt.X(
            "revenue_effect:Q",
            title="Effect on revenue (USD)",
            axis=alt.Axis(format="$,.0f", tickCount=5),
            scale=alt.Scale(domain=[-80000, 0]),
        ),
        tooltip=[
            alt.Tooltip("driver:N", title="Driver"),
            alt.Tooltip("revenue_effect:Q", title="Effect on revenue", format="$,.0f"),
        ],
    )
    bars = base.mark_bar(color=BLUE, size=22, cornerRadiusTopLeft=4, cornerRadiusBottomLeft=4)
    labels = base.mark_text(align="right", dx=-6, color="#191919").encode(
        text=alt.Text("revenue_effect:Q", format="$,.0f")
    )
    st.markdown("**What the $94,818 drop is made of**")
    st.altair_chart((bars + labels).properties(height=170), width="stretch")
    st.caption(
        "December includes holiday shopping, so part of this fall is seasonal. "
        "Three months of data cannot separate the season from a real problem."
    )
    show_table(drivers.reset_index())


def funnel() -> None:
    left, right, _ = st.columns([1, 1, 2])
    visitor = left.selectbox("Visitor type", ["All", "New", "Returning"])
    device = right.selectbox("Device", ["All", "desktop", "mobile", "tablet"])
    steps = query(
        "funnel",
        visitor_type=None if visitor == "All" else visitor,
        device=None if device == "All" else device,
    )

    st.subheader("Where visits drop out")
    st.caption("Visits from 26 November 2020 to 31 January 2021. Cart tracking was broken before that.")
    order = steps["step"].tolist()
    steps["label"] = [
        f"{v:,.0f}" if pd.isna(r) else f"{v:,.0f}  ({r:.0%} of the step before)"
        for v, r in zip(steps["visits"], steps["rate_from_previous"], strict=True)
    ]
    base = alt.Chart(steps).encode(
        y=alt.Y("step:N", sort=order, title=None, axis=alt.Axis(labelLimit=200)),
        x=alt.X(
            "visits:Q",
            title="Visits",
            axis=alt.Axis(tickCount=5),
            scale=alt.Scale(domain=[0, float(steps.visits.max()) * 1.2]),
        ),
        tooltip=[
            alt.Tooltip("step:N", title="Step"),
            alt.Tooltip("visits:Q", title="Visits", format=","),
            alt.Tooltip("rate_from_previous:Q", title="From the step before", format=".1%"),
            alt.Tooltip("rate_from_start:Q", title="Of all visits", format=".2%"),
        ],
    )
    bars = base.mark_bar(color=BLUE, size=24, cornerRadiusTopRight=4, cornerRadiusBottomRight=4)
    labels = base.mark_text(align="left", dx=6, color="#191919").encode(text="label:N")
    st.altair_chart((bars + labels).properties(height=290), width="stretch")
    show_table(steps.drop(columns="label"))

    st.subheader("Returning visitors buy about 4.5 times as often as new ones. Device barely matters.")
    segments = query("conversion_by_segment")
    for column, dimension in zip(st.columns(3), ["Visitor type", "Device", "First channel"], strict=True):
        part = segments[segments.dimension == dimension]
        base = alt.Chart(part).encode(
            y=alt.Y("segment:N", sort="-x", title=None),
            x=alt.X(
                "conversion_rate:Q",
                title="Share of visits that bought",
                axis=alt.Axis(format=".0%", tickCount=4),
                scale=alt.Scale(domain=[0, 0.04]),
            ),
            tooltip=[
                alt.Tooltip("segment:N", title=dimension),
                alt.Tooltip("conversion_rate:Q", title="Conversion", format=".2%"),
                alt.Tooltip("visits:Q", title="Visits", format=","),
            ],
        )
        bars = base.mark_bar(color=BLUE, size=16, cornerRadiusTopRight=4, cornerRadiusBottomRight=4)
        labels = base.mark_text(align="left", dx=5, color="#191919").encode(
            text=alt.Text("conversion_rate:Q", format=".2%")
        )
        column.markdown(f"**{dimension}**")
        column.altair_chart((bars + labels).properties(height=200), width="stretch")
    show_table(segments)


def retention() -> None:
    cells = query("retention")
    week_one = cells[cells.week_number == 1]
    average = week_one.active_users.sum() / week_one.cohort_size.sum()
    st.subheader(f"Only {average:.1%} of new visitors come back in their second week")
    st.caption(
        "Each row is the group of visitors who first came in that week. Week 1 means 7 to 13 days "
        "after the first visit. Blank cells have not finished yet, so they are left out. "
        "The first row holds a single day, because the data starts on Sunday 1 November."
    )
    shown = cells[cells.week_number > 0].copy()
    shown["cohort"] = pd.to_datetime(shown.cohort_week).dt.strftime("%d %b %Y")
    base = alt.Chart(shown).encode(
        x=alt.X("week_number:O", title="Weeks since first visit", axis=alt.Axis(labelAngle=0, orient="top")),
        y=alt.Y("cohort:O", sort=alt.SortField("cohort_week"), title="First visit in the week of"),
        tooltip=[
            alt.Tooltip("cohort:N", title="First visit week"),
            alt.Tooltip("week_number:O", title="Week"),
            alt.Tooltip("retention_rate:Q", title="Came back", format=".2%"),
            alt.Tooltip("active_users:Q", title="Visitors who came back", format=","),
            alt.Tooltip("cohort_size:Q", title="Visitors in group", format=","),
        ],
    )
    heat = base.mark_rect(stroke="white", strokeWidth=2).encode(
        color=alt.Color(
            "retention_rate:Q",
            title="Came back",
            scale=alt.Scale(range=["#e4f0fd", "#0d4f9e"]),
            legend=alt.Legend(format=".0%"),
        )
    )
    text = base.mark_text(fontSize=12).encode(
        text=alt.Text("retention_rate:Q", format=".1%"),
        color=alt.condition("datum.retention_rate > 0.023", alt.value("white"), alt.value("#191919")),
    )
    st.altair_chart((heat + text).properties(height=440), width="stretch")
    show_table(cells)


def email_test() -> None:
    results = json.loads(RESULTS.read_text())
    effects = pd.DataFrame(results["effects"])
    segments = pd.DataFrame(results["segments"])
    for frame in (effects, segments):  # rates, shown as percentage points
        for column in ("difference", "ci_low", "ci_high"):
            frame[f"{column}_points"] = frame[column] * 100
    spend = effects[effects.measure == "spend"].set_index("email")

    st.subheader("Both emails raised spend. The men's email raised it more.")
    st.caption(
        "A separate dataset: 64,000 past customers of another retailer, split at random into "
        "men's email, women's email and no email, then followed for two weeks."
    )
    for column, (email, row) in zip(st.columns(2), spend.iterrows(), strict=True):
        column.metric(
            f"{email}: extra spend per 1,000 customers",
            f"${row.difference * 1000:,.0f}",
            f"95% interval ${row.ci_low * 1000:,.0f} to ${row.ci_high * 1000:,.0f}",
            delta_color="off",
            delta_arrow="off",
        )

    names = {"visit": "Visited the site", "conversion": "Bought something"}
    rates = effects[effects.measure.isin(names)].assign(name=lambda d: d.measure.map(names))
    st.markdown("**Change against no email, in percentage points, with 95% intervals**")
    for column, (measure, title) in zip(st.columns(2), names.items(), strict=True):
        part = rates[rates.measure == measure]
        base = alt.Chart(part).encode(y=alt.Y("email:N", title=None))
        interval = base.mark_rule(color=BLUE, strokeWidth=2).encode(
            x=alt.X("ci_low_points:Q", title="Percentage points", axis=alt.Axis(format="+.1f", tickCount=5)),
            x2="ci_high_points:Q",
        )
        point = base.mark_point(color=BLUE, filled=True, size=90, opacity=1).encode(
            x="difference_points:Q",
            tooltip=[
                alt.Tooltip("email:N", title="Email"),
                alt.Tooltip("control:Q", title="No email", format=".2%"),
                alt.Tooltip("treatment:Q", title="With email", format=".2%"),
                alt.Tooltip("difference_points:Q", title="Change (points)", format="+.2f"),
                alt.Tooltip("p_value_holm:Q", title="p-value (Holm)", format=".2g"),
            ],
        )
        zero = alt.Chart(pd.DataFrame({"x": [0]})).mark_rule(color=GREY, strokeDash=[4, 3]).encode(x="x:Q")
        column.markdown(title)
        column.altair_chart((zero + interval + point).properties(height=130), width="stretch")

    st.subheader("The women's email hardly works on customers who only bought men's products")
    base = alt.Chart(segments).encode(
        y=alt.Y("history:N", title=None, axis=alt.Axis(labelLimit=200)),
        yOffset=alt.YOffset("email:N"),
        x=alt.X(
            "difference_points:Q",
            title="Extra customers who visited, in percentage points",
            axis=alt.Axis(format="+.0f", tickCount=5),
            scale=alt.Scale(domain=[0, 9]),
        ),
        tooltip=[
            alt.Tooltip("history:N", title="Past purchases"),
            alt.Tooltip("email:N", title="Email"),
            alt.Tooltip("difference_points:Q", title="Change (points)", format="+.1f"),
            alt.Tooltip("ci_low_points:Q", title="95% low", format="+.1f"),
            alt.Tooltip("ci_high_points:Q", title="95% high", format="+.1f"),
        ],
    )
    bars = base.mark_bar(size=20, cornerRadiusTopRight=4, cornerRadiusBottomRight=4).encode(
        color=alt.Color(
            "email:N",
            title=None,
            scale=alt.Scale(domain=["Men's email", "Women's email"], range=[BLUE, ORANGE]),
            legend=alt.Legend(orient="top"),
        )
    )
    labels = base.mark_text(align="left", dx=5, color="#191919").encode(
        text=alt.Text("difference_points:Q", format="+.1f")
    )
    st.altair_chart((bars + labels).properties(height=260), width="stretch")
    st.caption(
        "This cut was chosen after seeing the data, so treat it as an idea for the next test. "
        "It is a strong one: the gap is far larger than chance would explain."
    )
    show_table(effects.drop(columns=[c for c in effects if c.endswith("_points")]))


def data_quality() -> None:
    st.subheader("Two tracking faults would have given wrong answers")
    st.caption("Daily counts of the raw events. The shaded days are left out of the affected analysis.")
    health = query_table("tracking_health")
    faults = [
        (
            "Add-to-cart events: missing or patchy before 26 November",
            "add_to_cart_events",
            "2020-11-01",
            "2020-11-26",
        ),
        (
            "Share of purchases with zero revenue: jumps from 26 January",
            "zero_share",
            "2021-01-26",
            "2021-01-31",
        ),
    ]
    health["zero_share"] = health.zero_revenue_purchases / health.purchase_events
    for title, measure, start, end in faults:
        band = (
            alt.Chart(pd.DataFrame({"start": [pd.Timestamp(start)], "end": [pd.Timestamp(end)]}))
            .mark_rect(color=GREY, opacity=0.2)
            .encode(x="start:T", x2="end:T")
        )
        share = measure == "zero_share"
        line = (
            alt.Chart(health)
            .mark_line(color=BLUE, strokeWidth=2)
            .encode(
                x=alt.X("event_date:T", title=None, axis=alt.Axis(format="%d %b")),
                y=alt.Y(f"{measure}:Q", title=None, axis=alt.Axis(format=".0%" if share else ",.0f")),
            )
        )
        hover = (
            alt.Chart(health)
            .mark_point(size=80, opacity=0)
            .encode(
                x="event_date:T",
                y=f"{measure}:Q",
                tooltip=[
                    alt.Tooltip("event_date:T", title="Day", format="%d %b %Y"),
                    alt.Tooltip(f"{measure}:Q", title="Value", format=".0%" if share else ","),
                ],
            )
        )
        st.markdown(f"**{title}**")
        st.altair_chart((band + line + hover).properties(height=200), width="stretch")
    st.markdown(
        "Also fixed while building the tables: 31 header lines inside the data, purchase events "
        "that fired more than once for the same order, and order ids shared by two visitors."
    )
    show_table(health)


@st.cache_data
def query_table(name: str) -> pd.DataFrame:
    return dashboard_db().cursor().execute(f"SELECT * FROM {name}").df()


def ask_page() -> None:
    st.subheader("Ask a question about the store")
    st.caption(
        "A language model running on this computer writes the SQL. The app checks it, runs it on a "
        "locked copy of the data and warns you when the answer touches a known data problem. "
        "The numbers always come from "
        "the database, never from the model."
    )
    live, saved = st.tabs(["Ask your own", "Saved examples"])

    with live, st.form("ask"):
        question = st.text_input("Question", placeholder="Which countries convert best?")
        if st.form_submit_button("Ask", type="primary"):
            if not question.strip():
                st.warning("Enter a question.")
            else:
                answer_live(question.strip())

    with saved:
        examples = {q["question"]: q["sql"] for q in load_questions() if q.get("answerable", True)}
        choice = st.selectbox("Example", list(examples), index=4)
        st.caption("These use saved reference SQL. The model is not called.")
        show_answer(examples[choice], guard.run(assistant_db(), examples[choice]))


def answer_live(question: str) -> None:
    try:
        with st.spinner("Writing and checking the query"):
            answer = ask(question, assistant_db(), ollama.Client())
    except AssistantError as error:
        st.error(str(error))
        return
    st.write(answer.explanation)
    if answer.rows is None:
        st.info("The data cannot answer this question.")
        return
    if answer.assumptions:
        st.markdown("**Assumptions**\n" + "\n".join(f"- {a}" for a in answer.assumptions))
    for warning in answer.warnings:
        st.warning(warning)
    st.dataframe(answer.rows, hide_index=True, width="stretch")
    st.code(answer.sql, language="sql")


def show_answer(sql: str, result: guard.QueryResult) -> None:
    for warning in guard.review(sql, result):
        st.warning(warning)
    st.dataframe(result.rows, hide_index=True, width="stretch")
    st.code(sql, language="sql")


PAGES = {
    "Overview": overview,
    "Funnel": funnel,
    "Retention": retention,
    "Email test": email_test,
    "Data quality": data_quality,
    "Ask a question": ask_page,
}

st.title("Store growth analytics")
page = st.segmented_control("Page", list(PAGES), default="Overview", label_visibility="collapsed")
PAGES[page or "Overview"]()
