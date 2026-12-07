from __future__ import annotations

from datetime import date

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from src.analytics import (
    build_insights,
    daily_active_users,
    experiment_analysis,
    feature_metrics,
    funnel_metrics,
    overview_metrics,
    quality_checks,
    retention_cohorts,
    segment_metrics,
)
from src.database import (
    DB_PATH,
    add_benchmark,
    create_sandbox_user,
    get_connection,
    load_benchmarks,
    load_events,
    load_users,
    run_readonly_query,
    record_product_event,
    seed_database,
)
from src.reporting import create_excel_report


st.set_page_config(
    page_title="PulseIQ | AI Product Analytics",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

CUSTOM_CSS = """
<style>
    .block-container {padding-top: 1.45rem; padding-bottom: 2.5rem; max-width: 1500px;}
    [data-testid="stSidebar"] {border-right: 1px solid #e5ebf2;}
    .hero {background: linear-gradient(115deg, #17324d 0%, #245b76 65%, #2f8490 100%); padding: 1.25rem 1.45rem; border-radius: 16px; color: white; margin-bottom: 1.1rem;}
    .hero h1 {font-size: 2rem; line-height: 1.15; margin: 0 0 .35rem 0; color: white;}
    .hero p {color: #e2edf3; margin: 0; font-size: .96rem;}
    .subtle {color: #6b7e8f; font-size: .86rem;}
    .insight {background: #ffffff; border: 1px solid #e4ebf1; border-left: 4px solid #277da1; border-radius: 10px; padding: .8rem .95rem; margin: .45rem 0; color: #233b4d;}
    .demo-note {background: #fff8e8; border: 1px solid #f4dfab; color: #765314; padding: .65rem .85rem; border-radius: 9px; font-size: .88rem;}
    .section-kicker {font-size: .74rem; letter-spacing: .1em; text-transform: uppercase; font-weight: 700; color: #658095; margin-bottom: .25rem;}
    div[data-testid="stMetric"] {background: #ffffff; border: 1px solid #e7edf3; border-radius: 12px; padding: .75rem .9rem;}
    div[data-testid="stMetricLabel"] p {font-size: .82rem;}
    div[data-testid="stMetricValue"] {font-size: 1.65rem;}
    .stTabs [data-baseweb="tab-list"] {gap: 0.25rem;}
    .stTabs [data-baseweb="tab"] {padding: .65rem .85rem;}
</style>
"""
st.markdown(CUSTOM_CSS, unsafe_allow_html=True)


def pct(value: float) -> str:
    return f"{value:.1%}"


def metric_delta(current: float, previous: float) -> str | None:
    if not previous:
        return None
    return f"{(current - previous) / abs(previous):+.1%} vs prior stage"


def load_data() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    seed_database()
    return load_events(), load_users(), load_benchmarks()


@st.cache_data(ttl=45, show_spinner=False)
def cached_data() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    return load_data()


try:
    all_events, all_users, benchmarks = cached_data()
except Exception as exc:  # pragma: no cover - visible runtime guard
    st.error(f"PulseIQ could not initialise its local database: {exc}")
    st.info("Check that the project folder is writable, then restart with `streamlit run app.py`.")
    st.stop()

if all_events.empty or all_users.empty:
    st.error("The demo dataset is empty. Use the Reset demo data control in the sidebar.")
    st.stop()

min_date = all_events.event_timestamp.min().date()
max_date = all_events.event_timestamp.max().date()

with st.sidebar:
    st.markdown("## PulseIQ")
    st.caption("AI Product Experience Analytics")
    st.divider()
    st.markdown("**Global filters**")
    selected_dates = st.date_input(
        "Reporting period",
        value=(min_date, max_date),
        min_value=min_date,
        max_value=max_date,
        help="The same date window is applied across the analytics pages.",
    )
    if isinstance(selected_dates, tuple) and len(selected_dates) == 2:
        start_date, end_date = selected_dates
    elif isinstance(selected_dates, tuple) and len(selected_dates) == 1:
        start_date = end_date = selected_dates[0]
    else:
        start_date = end_date = selected_dates

    plan_options = sorted(all_users.plan.dropna().unique().tolist())
    country_options = sorted(all_users.country.dropna().unique().tolist())
    device_options = sorted(all_users.device.dropna().unique().tolist())
    selected_plans = st.multiselect("Plan", plan_options, default=plan_options)
    selected_countries = st.multiselect("Country", country_options, default=country_options)
    selected_devices = st.multiselect("Device", device_options, default=device_options)
    st.divider()
    st.markdown("**Dataset controls**")
    live_users_count = int(all_users.user_id.astype(str).str.startswith("LIVE-").sum())
    seed_users_count = len(all_users) - live_users_count
    st.caption(f"{seed_users_count:,} seeded sample users · {live_users_count:,} sandbox users · {len(all_events):,} events")
    if st.button("↻ Refresh from SQLite", use_container_width=True, help="Reload records persisted in the local database."):
        cached_data.clear()
        st.rerun()
    if st.button("Reset ALL local data", use_container_width=True, help="Delete both sample and sandbox users/events, then regenerate the sample dataset."):
        with st.spinner("Rebuilding sample telemetry…"):
            seed_database(force=True)
        st.session_state.pop("sandbox_user_id", None)
        st.session_state.pop("sandbox_session_id", None)
        st.session_state.pop("sandbox_last_answer", None)
        cached_data.clear()
        st.rerun()
    st.caption("Local SQLite database · no API key required")

start_day = pd.Timestamp(start_date).date()
end_day = pd.Timestamp(end_date).date()
if start_day > end_day:
    st.warning("The start date is after the end date. Select a valid reporting period.")
    st.stop()

# Filter events by event date and selected user dimensions.
event_days = all_events.event_timestamp.dt.date
event_mask = (
    event_days.between(start_day, end_day)
    & all_events.plan.isin(selected_plans)
    & all_events.country.isin(selected_countries)
    & all_events.user_device.isin(selected_devices)
)
events = all_events.loc[event_mask].copy()

# Cohort/experiment population: signups in the reporting window and selected user dimensions.
user_mask = (
    all_users.signup_date.dt.date.between(start_day, end_day)
    & all_users.plan.isin(selected_plans)
    & all_users.country.isin(selected_countries)
    & all_users.device.isin(selected_devices)
)
users = all_users.loc[user_mask].copy()

# User dimension lookup for data quality is intentionally not date-limited.
users_for_quality = all_users.loc[
    all_users.plan.isin(selected_plans)
    & all_users.country.isin(selected_countries)
    & all_users.device.isin(selected_devices)
].copy()

metrics = overview_metrics(events)
features = feature_metrics(events)
funnel = funnel_metrics(events)
retention = retention_cohorts(users, events)
experiment_summary, experiment_result = experiment_analysis(users, events, start_day, end_day)
quality = quality_checks(events, users_for_quality)
insights = build_insights(events, metrics, funnel, features)

st.markdown(
    """
    <div class="hero">
      <div class="section-kicker" style="color:#b7d7e3">PRODUCT INTELLIGENCE WORKSPACE</div>
      <h1>Understand the experience. Improve the product.</h1>
      <p>Explore AI feature adoption, user journeys, retention, experiment outcomes and product quality — in one analyst workbench.</p>
    </div>
    """,
    unsafe_allow_html=True,
)
st.markdown(
    '<div class="demo-note">DATA DISCLOSURE · The initial sample population is synthetic. Product Sandbox actions are genuinely written to your local SQLite database, but remain test activity, not external customer telemetry. Benchmark scores are entered by the analyst; no competitor scores are preloaded.</div>',
    unsafe_allow_html=True,
)

# Main product-analysis workspace.
tabs = st.tabs(
    [
        "Executive overview",
        "Feature analytics",
        "Journey & funnel",
        "Retention cohorts",
        "Experiment lab",
        "Segments",
        "UX benchmarking",
        "Data quality & SQL",
        "Export centre",
        "Product sandbox",
    ]
)

with tabs[0]:
    st.markdown("### Product health at a glance")
    st.caption(f"Reporting window: {start_day:%d %b %Y} – {end_day:%d %b %Y} · Filters apply across all views")
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("New users", f"{metrics['total_users']:,}")
    c2.metric("Query-active users", f"{metrics['active_users']:,}")
    c3.metric("7-day first-query activation", pct(metrics["activation_rate"]))
    c4.metric("Avg. AI response", f"{metrics['avg_response_seconds']:.1f}s")
    c5.metric("Avg. feedback", f"{metrics['feedback_score']:.2f}/5" if metrics["feedback_score"] else "N/A")

    left, right = st.columns([1.55, 1])
    with left:
        st.markdown("#### Daily product engagement")
        dau = daily_active_users(events)
        if not dau.empty:
            fig = px.area(dau, x="date", y="active_users", markers=True, labels={"date": "Date", "active_users": "Unique users", "queries": "Queries"})
            fig.update_traces(line=dict(width=2.5), fill="tozeroy", hovertemplate="%{x|%d %b}<br>Active users: %{y}<extra></extra>")
            fig.update_layout(height=330, margin=dict(l=10, r=10, t=12, b=10), hovermode="x unified")
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("No query activity in this reporting window.")
    with right:
        st.markdown("#### Feature reach")
        if not features.empty:
            top_features = features.head(7).sort_values("users")
            fig = px.bar(top_features, x="users", y="feature", orientation="h", text="users", labels={"users": "Unique users", "feature": "Feature"})
            fig.update_traces(textposition="outside", cliponaxis=False)
            fig.update_layout(height=330, margin=dict(l=5, r=25, t=12, b=10), yaxis_title=None, xaxis_title="Unique users")
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("No feature events in this reporting window.")

    st.markdown("#### Analyst readout")
    for insight in insights:
        st.markdown(f'<div class="insight">{insight}</div>', unsafe_allow_html=True)

    k1, k2, k3 = st.columns(3)
    k1.metric("Answer success", pct(metrics.get("answer_success_rate", 0)))
    k2.metric("Error events / all events", pct(metrics.get("error_rate", 0)))
    k3.metric("Tracked events", f"{metrics.get('events', 0):,}")
    st.caption("Interpretation note: engagement and conversion rates describe the selected sample and date range; they are not universal product benchmarks.")

with tabs[1]:
    st.markdown("### Feature adoption and experience health")
    st.caption("Measure reach, repeat usage, reliability and processing time for each product capability.")
    if features.empty:
        st.info("No feature events match the selected filters.")
    else:
        left, right = st.columns([1.25, 1])
        with left:
            fig = px.bar(features.sort_values("users"), x="users", y="feature", orientation="h", color="success_rate", color_continuous_scale="Tealgrn", range_color=(0, 1), labels={"users": "Unique users", "feature": "Feature", "success_rate": "Success rate"})
            fig.update_layout(height=400, margin=dict(l=5, r=10, t=10, b=10), coloraxis_colorbar=dict(title="Success"))
            st.plotly_chart(fig, use_container_width=True)
        with right:
            st.markdown("#### Adoption mix")
            pie = px.pie(features, values="events", names="feature", hole=0.58)
            pie.update_layout(height=400, margin=dict(l=5, r=5, t=10, b=10), legend_title=None)
            st.plotly_chart(pie, use_container_width=True)
        display_features = features.copy()
        display_features["success_rate"] = display_features.success_rate.map(pct)
        display_features["avg_duration_ms"] = display_features.avg_duration_ms.round(0)
        display_features["events_per_user"] = display_features.events_per_user.round(2)
        st.dataframe(display_features, use_container_width=True, hide_index=True, column_config={"success_rate": "Event success rate", "avg_duration_ms": "Avg. duration (ms)", "events_per_user": "Events per user"})
        st.markdown("#### What to investigate")
        st.write("A high-reach feature with low repeat usage may have discoverability or usefulness issues. A feature with healthy adoption but poor success rate may need reliability or workflow improvements. Always segment by user persona, plan and device before deciding on a change.")

with tabs[2]:
    st.markdown("### End-to-end user journey")
    st.caption("Sequential funnel from acquisition to evidence consumption. A user is counted at a stage only when the event occurs after the preceding stage.")
    if funnel.empty or funnel.iloc[0]["users"] == 0:
        st.info("No sign-ups match the current reporting window and filters.")
    else:
        left, right = st.columns([1.35, 1])
        with left:
            fig = px.funnel(funnel, x="users", y="stage", color="stage", labels={"users": "Unique users", "stage": "Journey stage"})
            fig.update_layout(height=420, margin=dict(l=5, r=5, t=10, b=10), showlegend=False)
            st.plotly_chart(fig, use_container_width=True)
        with right:
            st.markdown("#### Stage conversion")
            table = funnel[["stage", "users", "conversion_from_previous", "drop_off_from_previous"]].copy()
            table["conversion_from_previous"] = table.conversion_from_previous.map(pct)
            table["drop_off_from_previous"] = table.drop_off_from_previous.map(pct)
            st.dataframe(table, use_container_width=True, hide_index=True, column_config={"stage": "Stage", "users": "Users", "conversion_from_previous": "From prior", "drop_off_from_previous": "Drop-off"})
        if len(funnel) > 1:
            biggest = funnel.iloc[1:].sort_values("drop_off_from_previous", ascending=False).iloc[0]
            st.info(f"**Largest observed drop-off:** {biggest['stage']} ({biggest['drop_off_from_previous']:.1%} from the preceding stage). Treat this as an investigation lead, not proof of a UX cause.")
        st.markdown("#### Instrumentation contract")
        st.code("user_signed_up → onboarding_completed → document_uploaded → query_submitted → answer_generated → citation_clicked", language="text")
        st.caption("The tracking plan is defined in the README. Additional events include prompt suggestion clicks, feedback, exports and errors.")

with tabs[3]:
    st.markdown("### Cohort retention")
    st.caption("Weekly cohorts are grouped by sign-up week. A user is retained in a week when they return and perform a meaningful product activity.")
    if retention.empty:
        st.info("Not enough user activity to calculate cohort retention for the selected filters.")
    else:
        numeric = retention.astype(float)
        fig = px.imshow(
            numeric,
            text_auto=".0%",
            aspect="auto",
            color_continuous_scale="Blues",
            zmin=0,
            zmax=1,
            labels={"x": "Weeks since sign-up", "y": "Sign-up cohort", "color": "Retained"},
        )
        fig.update_layout(height=max(360, 28 * len(retention)), margin=dict(l=5, r=5, t=15, b=10))
        st.plotly_chart(fig, use_container_width=True)
        st.markdown("#### Retention matrix")
        st.dataframe(retention.style.format("{:.1%}"), use_container_width=True)
        st.write("**How to use this:** compare newer cohorts with older cohorts at the same cohort age. If week-one retention declines, investigate activation quality, time-to-first-value and whether users understand the product's core workflow.")

with tabs[4]:
    st.markdown("### Experiment lab — guided onboarding")
    st.caption("Example controlled experiment: Variant A uses the standard onboarding; Variant B adds guided prompts to help a new user reach their first AI query.")
    st.markdown('<div class="demo-note">The experiment assignment and outcomes are simulated to demonstrate the analysis workflow. This is not a real causal finding or production experiment.</div>', unsafe_allow_html=True)
    if not experiment_result.get("available"):
        st.warning(experiment_result.get("message", "Experiment analysis is unavailable."))
    else:
        e1, e2, e3, e4 = st.columns(4)
        e1.metric("Eligible users", f"{experiment_result['users']:,}")
        e2.metric("Variant A activation", pct(experiment_result["variant_a_rate"]))
        e3.metric("Variant B activation", pct(experiment_result["variant_b_rate"]))
        e4.metric("Relative lift (B vs A)", f"{experiment_result['relative_lift']:+.1%}")
        left, right = st.columns([1, 1])
        with left:
            fig = px.bar(experiment_summary, x="experiment_variant", y="activation_rate", text=experiment_summary.activation_rate.map(pct), color="experiment_variant", color_discrete_map={"A": "#54718a", "B": "#2a9d8f"}, labels={"experiment_variant": "Variant", "activation_rate": "7-day activation rate"})
            fig.update_traces(textposition="outside")
            fig.update_layout(height=330, yaxis_tickformat=".0%", yaxis_title="7-day activation", xaxis_title=None, showlegend=False, margin=dict(l=5, r=10, t=10, b=10))
            st.plotly_chart(fig, use_container_width=True)
        with right:
            st.markdown("#### Statistical readout")
            st.metric("Two-sided p-value", f"{experiment_result['p_value']:.4f}")
            st.metric("95% CI for absolute lift", f"[{experiment_result['ci_low']:+.1%}, {experiment_result['ci_high']:+.1%}]")
            st.metric("Z statistic", f"{experiment_result['z_score']:.2f}")
            if experiment_result["significant"]:
                st.success("The sample shows a statistically significant difference at the 5% level. In a real experiment, confirm randomisation, exposure logging, guardrail metrics and adequate sample size before rollout.")
            else:
                st.info("The sample does not show a statistically significant difference at the 5% level. Do not conclude that the variants are equivalent.")
        st.dataframe(experiment_summary[["experiment_variant", "users", "activated", "not_activated", "activation_rate"]].assign(activation_rate=lambda d: d.activation_rate.map(pct)), use_container_width=True, hide_index=True)
        st.caption(experiment_result["message"])

with tabs[5]:
    st.markdown("### Audience and behaviour segments")
    st.caption("Find where activation differs across plans, geographies, acquisition channels, personas and devices.")
    dimension_labels = {
        "plan": "Subscription plan",
        "country": "Country",
        "acquisition_channel": "Acquisition channel",
        "persona": "User persona",
        "user_device": "Device",
    }
    selected_dimension = st.selectbox("Break down by", list(dimension_labels.keys()), format_func=lambda value: dimension_labels[value])
    segment_data = segment_metrics(events, selected_dimension)
    if segment_data.empty:
        st.info("No segment data is available for the current filters.")
    else:
        left, right = st.columns([1.1, 1])
        with left:
            fig = px.bar(segment_data.sort_values("activation_rate"), x="activation_rate", y=selected_dimension, orientation="h", text=segment_data.sort_values("activation_rate").activation_rate.map(pct), color="activation_rate", color_continuous_scale="Tealgrn", range_color=(0, 1), labels={"activation_rate": "7-day activation rate", selected_dimension: dimension_labels[selected_dimension]})
            fig.update_traces(textposition="outside", cliponaxis=False)
            fig.update_layout(height=370, xaxis_tickformat=".0%", margin=dict(l=5, r=35, t=10, b=10), coloraxis_showscale=False)
            st.plotly_chart(fig, use_container_width=True)
        with right:
            view = segment_data.copy()
            view["activation_rate"] = view.activation_rate.map(pct)
            st.dataframe(view, use_container_width=True, hide_index=True)
            st.markdown("**Analyst prompt:** Is the difference driven by acquisition mix, access to a particular feature, product fit, device performance or sample size? Validate the explanation before recommending a change.")

with tabs[6]:
    st.markdown("### Competitor and UX benchmarking studio")
    st.caption("Score comparable workflows against the same rubric, preserve the evidence note and capture the source so findings can be audited.")
    if not benchmarks.empty:
        st.caption("Only analyst-entered observations are shown. Keep the task, date, scoring rubric and evidence source with every comparison.")
        workflow_options = sorted(benchmarks.workflow.dropna().unique().tolist())
        chosen_workflow = st.selectbox("Workflow", workflow_options)
        benchmark_view = benchmarks.loc[benchmarks.workflow.eq(chosen_workflow)].copy()
        pivot = benchmark_view.pivot_table(index="dimension", columns="competitor", values="score", aggfunc="mean")
        if not pivot.empty:
            fig = go.Figure()
            for competitor in pivot.columns:
                fig.add_trace(go.Scatterpolar(r=pivot[competitor].tolist(), theta=pivot.index.tolist(), fill="toself", name=competitor))
            fig.update_layout(polar=dict(radialaxis=dict(visible=True, range=[0, 5], tickvals=[1, 2, 3, 4, 5])), showlegend=True, height=440, margin=dict(l=35, r=35, t=35, b=25))
            st.plotly_chart(fig, use_container_width=True)
        display_benchmarks = benchmark_view.copy()
        display_benchmarks["evidence_status"] = display_benchmarks.is_demo.map({1: "DEMO — replace", 0: "Research entry"})
        st.dataframe(display_benchmarks[["competitor", "dimension", "score", "evidence_status", "evidence_note", "source_url", "observed_on", "reviewer"]], use_container_width=True, hide_index=True)
    else:
        st.info("No benchmark entries yet. Add your first observation below.")

    with st.expander("＋ Add a documented benchmark observation", expanded=False):
        with st.form("add_benchmark_form", clear_on_submit=True):
            b1, b2 = st.columns(2)
            competitor_name = b1.text_input("Competitor / product", placeholder="e.g. Product X")
            workflow_name = b2.text_input("Workflow", value="AI document Q&A")
            dimension_name = st.selectbox("Evaluation dimension", ["Onboarding clarity", "Feature discoverability", "Workflow efficiency", "Source transparency", "Error recovery", "Feedback experience", "Accessibility", "Other"])
            score_value = st.slider("Observed score (1 = weak, 5 = excellent)", min_value=1, max_value=5, value=3)
            evidence_note = st.text_area("Evidence / observation", placeholder="Describe the task tested, what happened and why this score was assigned.")
            source_link = st.text_input("Source URL (optional)", placeholder="https://...")
            reviewer_name = st.text_input("Reviewer", value="Analyst")
            submitted = st.form_submit_button("Save benchmark observation", type="primary")
            if submitted:
                if not competitor_name.strip() or not workflow_name.strip() or not evidence_note.strip():
                    st.error("Competitor, workflow and evidence note are required.")
                else:
                    add_benchmark(competitor_name, workflow_name, dimension_name, score_value, evidence_note, source_link, reviewer_name)
                    cached_data.clear()
                    st.success("Benchmark observation saved to the local database.")
                    st.rerun()

with tabs[7]:
    st.markdown("### Data governance, quality and SQL workspace")
    st.caption("Validate telemetry health and explore the SQLite event model using read-only SQL.")
    passed = int(quality.status.eq("PASS").sum()) if not quality.empty else 0
    total_checks = len(quality)
    flagged = total_checks - passed
    q1, q2, q3 = st.columns(3)
    q1.metric("Quality checks passed", f"{passed}/{total_checks}")
    q2.metric("Checks requiring review", f"{flagged}")
    q3.metric("Events in current view", f"{len(events):,}")
    st.dataframe(quality, use_container_width=True, hide_index=True, column_config={"what_it_checks": st.column_config.TextColumn("What it checks", width="large")})
    st.download_button("Download quality checks (CSV)", quality.to_csv(index=False).encode("utf-8"), file_name="pulseiq_data_quality.csv", mime="text/csv")

    st.markdown("#### SQL analyst console")
    st.caption("Read-only access to `events`, `users` and `competitor_benchmarks`. Results are capped at 5,000 rows.")
    default_sql = """SELECT
    feature,
    COUNT(*) AS total_events,
    COUNT(DISTINCT user_id) AS unique_users,
    ROUND(1.0 * COUNT(*) / COUNT(DISTINCT user_id), 2) AS events_per_user
FROM events
GROUP BY feature
ORDER BY unique_users DESC"""
    sql_text = st.text_area("SQL query", value=default_sql, height=180, key="sql_editor")
    if st.button("▶ Run read-only query", type="primary"):
        try:
            query_result = run_readonly_query(sql_text)
            st.success(f"Query executed. Showing {len(query_result):,} row(s).")
            st.dataframe(query_result, use_container_width=True, hide_index=True)
            st.download_button("Download query result (CSV)", query_result.to_csv(index=False).encode("utf-8"), file_name="pulseiq_sql_result.csv", mime="text/csv", key="sql_download")
        except Exception as exc:
            st.error(f"SQL could not be executed: {exc}")

    with st.expander("Data model and tracked event taxonomy"):
        st.markdown("**Tables**: `users` (one row per user), `events` (one row per product event), `competitor_benchmarks` (one row per scored observation).")
        st.markdown("**Core event names**: `user_signed_up`, `onboarding_completed`, `prompt_suggestion_clicked`, `document_uploaded`, `query_submitted`, `answer_generated`, `citation_clicked`, `feedback_submitted`, `export_clicked`, `error_occurred`.")
        st.code("""SELECT u.plan, e.event_name, COUNT(*) AS event_count
FROM events e
JOIN users u ON u.user_id = e.user_id
GROUP BY u.plan, e.event_name
ORDER BY u.plan, event_count DESC;""", language="sql")

with tabs[8]:
    st.markdown("### Stakeholder-ready reporting")
    st.caption("Export the selected reporting window into a multi-sheet Excel workbook or download the underlying filtered telemetry.")
    st.markdown("**Excel workbook includes:** executive summary, conversion funnel, feature usage, A/B experiment, cohort retention, UX benchmarks and data quality checks.")
    experiment_export = experiment_summary.copy()
    if not experiment_export.empty and "activation_rate" in experiment_export.columns:
        experiment_export["activation_rate"] = experiment_export["activation_rate"].round(4)
    report_bytes = create_excel_report(
        metrics,
        funnel,
        features,
        experiment_export,
        retention,
        benchmarks,
        quality,
        str(start_day),
        str(end_day),
        events,
        users_for_quality,
    )
    st.download_button(
        "⬇ Download stakeholder report (.xlsx)",
        data=report_bytes,
        file_name=f"PulseIQ_Product_Analytics_{start_day}_{end_day}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        type="primary",
        use_container_width=True,
    )
    c1, c2 = st.columns(2)
    with c1:
        st.download_button(
            "Download filtered event data (.csv)",
            data=events.to_csv(index=False).encode("utf-8"),
            file_name="pulseiq_filtered_events.csv",
            mime="text/csv",
            use_container_width=True,
        )
    with c2:
        st.download_button(
            "Download signup population (.csv)",
            data=users.to_csv(index=False).encode("utf-8"),
            file_name="pulseiq_signup_users.csv",
            mime="text/csv",
            use_container_width=True,
        )
    st.markdown("#### Suggested stakeholder narrative")
    st.write("1. State the reporting window, user population and data limitations.\n2. Lead with the primary KPI and the largest funnel or retention issue.\n3. Show supporting segments or experiment evidence.\n4. Recommend one product change, define its success metric and state how you would validate it.")
    st.caption("The Excel workbook is generated locally from the current filters. No information is uploaded to a server by this app.")

st.divider()
st.caption("PulseIQ · Product analytics case study · Python · SQL (SQLite) · Pandas · Plotly · Streamlit · Excel reporting")


with tabs[9]:
    st.markdown("### Product sandbox — generate real telemetry from your actions")
    st.caption("Create a test user and perform product actions. Every action below is written to the local SQLite events table and appears in the analytics views after refresh.")
    st.markdown(
        '<div class="demo-note">This is an instrumented product simulator, not a production AI assistant. Events are genuinely inserted into your local database when you click the controls, but the users and activity are test data. The sample AI response is deliberately labelled as simulated.</div>',
        unsafe_allow_html=True,
    )

    active_user_id = st.session_state.get("sandbox_user_id")
    if not active_user_id:
        st.markdown("#### 1. Create a test user")
        with st.form("sandbox_create_user", clear_on_submit=False):
            c1, c2, c3 = st.columns(3)
            sandbox_country = c1.selectbox("Country", ["India", "United States", "United Kingdom", "Canada", "Germany", "Australia", "Singapore"], index=0)
            sandbox_plan = c2.selectbox("Plan", ["Free", "Pro", "Team"], index=0)
            sandbox_device = c3.selectbox("Device", ["Web desktop", "Web mobile", "Tablet"], index=0)
            c4, c5, c6 = st.columns(3)
            sandbox_channel = c4.selectbox("Acquisition channel", ["Direct", "Organic search", "Referral", "LinkedIn", "Product Hunt", "Partner"], index=0)
            sandbox_persona = c5.selectbox("Persona", ["Student / Researcher", "Analyst", "Product Manager", "Engineer", "Consultant"], index=1)
            sandbox_variant = c6.selectbox("Experiment assignment", ["A", "B"], index=0, help="The assignment is stored on the user record for experiment analysis.")
            create_clicked = st.form_submit_button("＋ Create test user", type="primary", use_container_width=True)
            if create_clicked:
                try:
                    new_user_id, new_session_id = create_sandbox_user(
                        country=sandbox_country, plan=sandbox_plan, acquisition_channel=sandbox_channel,
                        persona=sandbox_persona, device=sandbox_device, experiment_variant=sandbox_variant,
                    )
                    st.session_state["sandbox_user_id"] = new_user_id
                    st.session_state["sandbox_session_id"] = new_session_id
                    cached_data.clear()
                    st.success(f"Created {new_user_id} and recorded user_signed_up in SQLite.")
                    st.rerun()
                except Exception as exc:
                    st.error(f"Could not create test user: {exc}")
        st.info("Create a user first. The app creates a users-table row and a corresponding user_signed_up event in one database transaction.")
    else:
        active_session_id = st.session_state.get("sandbox_session_id", "")
        active_events = all_events.loc[all_events.user_id.eq(active_user_id)].copy()
        st.markdown("#### Active test user")
        a1, a2, a3 = st.columns([1.2, 1.2, 1])
        a1.metric("User ID", active_user_id)
        a2.metric("Session ID", active_session_id)
        a3.metric("Events recorded", f"{len(active_events):,}")
        if st.button("Switch / create another test user", key="sandbox_switch_user"):
            st.session_state.pop("sandbox_user_id", None)
            st.session_state.pop("sandbox_session_id", None)
            st.session_state.pop("sandbox_last_answer", None)
            st.rerun()

        completed = set(active_events.event_name.tolist())
        st.markdown("#### 2. Perform product actions")
        left, right = st.columns(2)
        with left:
            st.markdown("**Onboarding and document workflow**")
            if st.button("Complete onboarding", disabled="onboarding_completed" in completed, use_container_width=True, key="sandbox_onboarding"):
                record_product_event(active_user_id, active_session_id, "onboarding_completed", duration_ms=18_400, properties={"checklist_items_completed": 4, "origin": "interactive_product_sandbox"})
                cached_data.clear()
                st.rerun()

            uploaded_doc = st.file_uploader("Choose a document to upload", type=["pdf", "txt", "csv", "docx"], key="sandbox_document")
            if st.button("Record document upload", disabled=uploaded_doc is None, use_container_width=True, key="sandbox_upload"):
                record_product_event(
                    active_user_id, active_session_id, "document_uploaded",
                    duration_ms=1_250, success=True,
                    properties={"file_name": uploaded_doc.name, "file_size_bytes": uploaded_doc.size, "file_type": uploaded_doc.type, "origin": "interactive_product_sandbox"},
                )
                cached_data.clear()
                st.rerun()

            if st.button("Click suggested prompt", use_container_width=True, key="sandbox_prompt_suggestion"):
                record_product_event(active_user_id, active_session_id, "prompt_suggestion_clicked", duration_ms=220, properties={"suggestion_id": "suggested_summary", "origin": "interactive_product_sandbox"})
                cached_data.clear()
                st.rerun()

        with right:
            st.markdown("**AI assistant interaction (local simulation)**")
            sandbox_question = st.text_area("Enter a question", placeholder="What are the main findings in the uploaded report?", key="sandbox_question", height=105)
            if st.button("Submit question and generate simulated answer", disabled=not bool(sandbox_question.strip()), type="primary", use_container_width=True, key="sandbox_query"):
                query_id = f"Q-{len(active_events) + 1:04d}"
                record_product_event(
                    active_user_id, active_session_id, "query_submitted", duration_ms=180,
                    properties={"query_length": len(sandbox_question.strip()), "query_id": query_id, "origin": "interactive_product_sandbox"},
                )
                simulated_latency = 1_200 + min(len(sandbox_question), 500) * 3
                record_product_event(
                    active_user_id, active_session_id, "answer_generated", duration_ms=simulated_latency,
                    success=True, properties={"query_id": query_id, "response_mode": "simulated_local_response", "origin": "interactive_product_sandbox"},
                )
                st.session_state["sandbox_last_answer"] = (
                    "SIMULATED PRODUCT RESPONSE — no LLM was called.\n\n"
                    f"Your question was accepted ({len(sandbox_question.strip())} characters). "
                    "In a production AI assistant, this step would retrieve context, call a model, and return a grounded answer. "
                    "PulseIQ records the query and answer-generation events so the workflow can be measured."
                )
                cached_data.clear()
                st.rerun()

            if st.session_state.get("sandbox_last_answer"):
                st.info(st.session_state["sandbox_last_answer"])

            if st.button("Open a citation", disabled="answer_generated" not in completed, use_container_width=True, key="sandbox_citation"):
                record_product_event(active_user_id, active_session_id, "citation_clicked", duration_ms=360, properties={"citation_id": "SRC-001", "origin": "interactive_product_sandbox"})
                cached_data.clear()
                st.rerun()

        st.markdown("#### 3. Capture feedback and reliability events")
        f1, f2, f3 = st.columns([1, 1, 1])
        feedback_value = f1.slider("Rate the simulated answer", min_value=1, max_value=5, value=4, key="sandbox_feedback_score")
        if f2.button("Submit feedback", use_container_width=True, key="sandbox_feedback"):
            record_product_event(active_user_id, active_session_id, "feedback_submitted", duration_ms=900, feedback_score=int(feedback_value), properties={"feedback_channel": "sandbox_rating", "origin": "interactive_product_sandbox"})
            cached_data.clear()
            st.rerun()
        if f3.button("Record a simulated error", use_container_width=True, key="sandbox_error"):
            record_product_event(active_user_id, active_session_id, "error_occurred", duration_ms=500, success=False, properties={"error_type": "simulated_timeout", "origin": "interactive_product_sandbox"})
            cached_data.clear()
            st.rerun()

        if st.button("Record an export action", key="sandbox_export"):
            record_product_event(active_user_id, active_session_id, "export_clicked", duration_ms=420, properties={"format": "CSV", "origin": "interactive_product_sandbox"})
            cached_data.clear()
            st.rerun()

        st.markdown("#### 4. Verify the raw event trail")
        refreshed_events = load_events()
        user_timeline = refreshed_events.loc[refreshed_events.user_id.eq(active_user_id)].sort_values("event_timestamp", ascending=False)
        timeline_columns = [column for column in ["event_timestamp", "event_name", "feature", "duration_ms", "success", "feedback_score", "properties_json"] if column in user_timeline.columns]
        st.dataframe(user_timeline[timeline_columns], use_container_width=True, hide_index=True)
        st.caption("Each row above is persisted in data/pulseiq.db. Open the Feature Analytics, Journey & Funnel, Data Quality & SQL and Export Centre tabs to analyse the same records.")

        with st.expander("What is genuinely happening behind these buttons?"):
            st.markdown(
                """1. `create_sandbox_user()` inserts a user record and a `user_signed_up` event in a SQLite transaction.
2. Each product action calls `record_product_event()`, which validates the event name, user, duration and feedback range.
3. The function generates a unique event ID and writes the event to the `events` table.
4. The app clears its cached dataset and reruns, so the analytics pages read the newly persisted records.
5. The sandbox creates telemetry; it does **not** call an external LLM or claim that simulated answers are real AI output."""
            )
