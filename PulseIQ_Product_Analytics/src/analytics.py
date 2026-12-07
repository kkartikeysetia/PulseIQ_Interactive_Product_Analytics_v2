from __future__ import annotations

import math
from typing import Any

import numpy as np
import pandas as pd

FUNNEL_STEPS = [
    ("user_signed_up", "Signed up"),
    ("onboarding_completed", "Completed onboarding"),
    ("document_uploaded", "Uploaded a document"),
    ("query_submitted", "Asked the AI"),
    ("answer_generated", "Received an answer"),
    ("citation_clicked", "Opened a citation"),
]

ACTIVITY_EVENTS = {"query_submitted", "document_uploaded", "answer_generated", "citation_clicked", "export_clicked"}


def rate(numerator: float, denominator: float) -> float:
    return float(numerator / denominator) if denominator else 0.0


def overview_metrics(events: pd.DataFrame) -> dict[str, Any]:
    if events.empty:
        return {"total_users": 0, "active_users": 0, "sessions": 0, "activation_rate": 0.0, "avg_response_seconds": 0.0, "feedback_score": 0.0, "error_rate": 0.0}

    signup_rows = events.loc[events.event_name.eq("user_signed_up")].groupby("user_id")["event_timestamp"].min()
    signup_users = int(len(signup_rows))
    active_users = events.loc[events.event_name.eq("query_submitted"), "user_id"].nunique()
    # A valid 7-day activation denominator excludes sign-ups without a complete observation window.
    observation_end = events.event_timestamp.max()
    mature_signups = signup_rows.loc[signup_rows <= observation_end - pd.Timedelta(days=7)]
    first_queries = events.loc[events.event_name.eq("query_submitted")].groupby("user_id")["event_timestamp"].min()
    activated_7d = 0
    for user_id, signup_time in mature_signups.items():
        if user_id in first_queries.index:
            first_query = first_queries.loc[user_id]
            if signup_time <= first_query <= signup_time + pd.Timedelta(days=7):
                activated_7d += 1
    activation_rate = rate(activated_7d, len(mature_signups))
    answer_times = events.loc[events.event_name.eq("answer_generated"), "duration_ms"].dropna()
    feedback = events.loc[events.feedback_score.notna(), "feedback_score"]
    answer_rows = events.loc[events.event_name.eq("answer_generated")]
    error_rows = events.loc[events.event_name.eq("error_occurred")]
    event_total = len(events)
    sessions = events.session_id.nunique()
    return {
        "total_users": int(signup_users),
        "active_users": int(active_users),
        "sessions": int(sessions),
        "activation_rate": activation_rate,
        "eligible_activation_users": int(len(mature_signups)),
        "activated_within_7d": int(activated_7d),
        "avg_response_seconds": float(answer_times.mean() / 1_000) if not answer_times.empty else 0.0,
        "feedback_score": float(feedback.mean()) if not feedback.empty else 0.0,
        "error_rate": rate(len(error_rows), event_total),
        "answer_success_rate": rate(answer_rows.success.sum(), len(answer_rows)) if len(answer_rows) else 0.0,
        "events": int(event_total),
    }


def daily_active_users(events: pd.DataFrame) -> pd.DataFrame:
    if events.empty:
        return pd.DataFrame(columns=["date", "active_users", "queries"])
    active = events.loc[events.event_name.eq("query_submitted")].copy()
    if active.empty:
        return pd.DataFrame(columns=["date", "active_users", "queries"])
    result = (
        active.groupby(active.event_timestamp.dt.date)
        .agg(active_users=("user_id", "nunique"), queries=("event_id", "count"))
        .reset_index()
        .rename(columns={"event_timestamp": "date"})
    )
    result.columns = ["date", "active_users", "queries"]
    result["date"] = pd.to_datetime(result["date"])
    return result


def feature_metrics(events: pd.DataFrame) -> pd.DataFrame:
    if events.empty:
        return pd.DataFrame(columns=["feature", "users", "events", "events_per_user", "success_rate", "avg_duration_ms"])
    grouped = events.groupby("feature").agg(
        users=("user_id", "nunique"),
        events=("event_id", "count"),
        success_rate=("success", "mean"),
        avg_duration_ms=("duration_ms", "mean"),
    ).reset_index()
    grouped["events_per_user"] = grouped.apply(lambda row: rate(row.events, row.users), axis=1)
    return grouped.sort_values("users", ascending=False)


def funnel_metrics(events: pd.DataFrame) -> pd.DataFrame:
    if events.empty:
        return pd.DataFrame(columns=["stage", "users", "conversion_from_previous", "drop_off_from_previous"])

    first_times: dict[str, pd.Series] = {}
    for event_name, label in FUNNEL_STEPS:
        subset = events.loc[events.event_name.eq(event_name)].groupby("user_id")["event_timestamp"].min()
        first_times[event_name] = subset

    rows = []
    previous_users: set[str] | None = None
    previous_times: dict[str, pd.Timestamp] = {}
    for event_name, label in FUNNEL_STEPS:
        current = first_times[event_name]
        if previous_users is None:
            qualified = set(current.index)
            current_times = current.to_dict()
            start_count = max(len(qualified), 0)
            conversion = 1.0 if start_count else 0.0
        else:
            qualified = set()
            current_times = {}
            for user_id in previous_users:
                if user_id in current.index and current.loc[user_id] >= previous_times[user_id]:
                    qualified.add(user_id)
                    current_times[user_id] = current.loc[user_id]
            conversion = rate(len(qualified), len(previous_users))
        rows.append(
            {
                "stage": label,
                "event_name": event_name,
                "users": len(qualified),
                "conversion_from_previous": conversion,
                "drop_off_from_previous": 1 - conversion if rows else 0.0,
            }
        )
        previous_users = qualified
        previous_times = current_times
    return pd.DataFrame(rows)


def retention_cohorts(users: pd.DataFrame, events: pd.DataFrame, max_weeks: int = 8) -> pd.DataFrame:
    if users.empty or events.empty:
        return pd.DataFrame()
    cohort_users = users.dropna(subset=["signup_date"]).copy()
    cohort_users["cohort_week"] = cohort_users["signup_date"].dt.to_period("W-SUN").dt.start_time.dt.date
    active = events.loc[events.event_name.isin(ACTIVITY_EVENTS), ["user_id", "event_timestamp"]].copy()
    active["activity_date"] = active.event_timestamp.dt.date
    signup_lookup = cohort_users.set_index("user_id")["signup_date"].dt.date.to_dict()
    active["signup_date"] = active.user_id.map(signup_lookup)
    active = active.dropna(subset=["signup_date"])
    active["week_number"] = ((pd.to_datetime(active.activity_date) - pd.to_datetime(active.signup_date)).dt.days // 7).astype(int)
    active = active.loc[active.week_number.ge(0) & active.week_number.lt(max_weeks)]
    active_users = active[["user_id", "week_number"]].drop_duplicates()
    cohort_sizes = cohort_users.groupby("cohort_week").user_id.nunique()
    cohort_map = cohort_users.set_index("user_id").cohort_week.to_dict()
    active_users["cohort_week"] = active_users.user_id.map(cohort_map)
    counts = active_users.groupby(["cohort_week", "week_number"]).user_id.nunique()
    matrix = counts.unstack(fill_value=0).reindex(columns=range(max_weeks), fill_value=0)
    matrix = matrix.div(cohort_sizes, axis=0).fillna(0)
    # Week 0 is the acquisition cohort baseline; subsequent weeks require a return activity.
    if 0 in matrix.columns:
        matrix[0] = 1.0
    # Suppress future, incomplete cohort ages instead of displaying misleading zero retention.
    for cohort in matrix.index:
        cohort_end = pd.Timestamp(cohort) + pd.Timedelta(days=6)
        age_weeks = max(0, int((events.event_timestamp.max().normalize() - cohort_end).days // 7))
        for week in range(age_weeks + 1, max_weeks):
            matrix.loc[cohort, week] = np.nan
    matrix = matrix.sort_index(ascending=False)
    matrix.index = [pd.Timestamp(value).strftime("%d %b %Y") for value in matrix.index]
    matrix.columns = [f"Week {column}" for column in matrix.columns]
    return matrix


def experiment_analysis(users: pd.DataFrame, events: pd.DataFrame, start_date: Any, end_date: Any) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Compare 7-day activation by assigned onboarding variant using a two-proportion z-test."""
    if users.empty or events.empty:
        return pd.DataFrame(), {"available": False, "message": "No user data is available for this date range."}

    eligible = users.copy()
    eligible["signup_day"] = eligible.signup_date.dt.date
    start = pd.Timestamp(start_date).date()
    end = (pd.Timestamp(end_date) - pd.Timedelta(days=7)).date()
    eligible = eligible.loc[eligible.signup_day.between(start, end)]
    if eligible.empty:
        return pd.DataFrame(), {"available": False, "message": "Select a wider date range. The experiment needs users with a complete 7-day observation window."}

    signup_lookup = eligible.set_index("user_id").signup_date.to_dict()
    relevant = events.loc[events.event_name.eq("query_submitted"), ["user_id", "event_timestamp"]].copy()
    relevant["signup_timestamp"] = relevant.user_id.map(signup_lookup)
    relevant = relevant.dropna(subset=["signup_timestamp"])
    relevant["within_7d"] = (
        relevant.event_timestamp.ge(relevant.signup_timestamp)
        & relevant.event_timestamp.le(relevant.signup_timestamp + pd.Timedelta(days=7))
    )
    activated_ids = set(relevant.loc[relevant.within_7d, "user_id"].unique())
    eligible["activated_7d"] = eligible.user_id.isin(activated_ids)

    summary = eligible.groupby("experiment_variant").agg(
        users=("user_id", "nunique"),
        activated=("activated_7d", "sum"),
        activation_rate=("activated_7d", "mean"),
    ).reset_index()
    summary["not_activated"] = summary.users - summary.activated
    values = {row.experiment_variant: row for row in summary.itertuples(index=False)}
    a = values.get("A")
    b = values.get("B")
    if a is None or b is None or a.users == 0 or b.users == 0:
        return summary, {"available": False, "message": "Both variants need eligible users to calculate the experiment result."}

    p_a = float(a.activation_rate)
    p_b = float(b.activation_rate)
    pooled = (a.activated + b.activated) / (a.users + b.users)
    standard_error = math.sqrt(max(pooled * (1 - pooled) * (1 / a.users + 1 / b.users), 1e-12))
    z_score = (p_b - p_a) / standard_error
    p_value = math.erfc(abs(z_score) / math.sqrt(2))
    diff = p_b - p_a
    ci_se = math.sqrt(max(p_a * (1 - p_a) / a.users + p_b * (1 - p_b) / b.users, 0))
    ci_low = diff - 1.96 * ci_se
    ci_high = diff + 1.96 * ci_se
    lift = (p_b / p_a - 1) if p_a else 0.0
    return summary, {
        "available": True,
        "variant_a_rate": p_a,
        "variant_b_rate": p_b,
        "absolute_lift": diff,
        "relative_lift": lift,
        "p_value": p_value,
        "z_score": z_score,
        "ci_low": ci_low,
        "ci_high": ci_high,
        "significant": p_value < 0.05,
        "users": int(a.users + b.users),
        "message": "Statistical significance is assessed at a two-sided 5% threshold. This is synthetic demonstration data, not a real product experiment.",
    }


def segment_metrics(events: pd.DataFrame, dimension: str) -> pd.DataFrame:
    if events.empty or dimension not in events.columns:
        return pd.DataFrame()
    base_users = events.loc[events.event_name.eq("user_signed_up"), ["user_id", dimension, "event_timestamp"]].drop_duplicates("user_id").rename(columns={"event_timestamp": "signup_timestamp"})
    observation_end = events.event_timestamp.max()
    base_users = base_users.loc[base_users.signup_timestamp <= observation_end - pd.Timedelta(days=7)].copy()
    query_events = events.loc[events.event_name.eq("query_submitted"), ["user_id", "event_timestamp"]].groupby("user_id")["event_timestamp"].min()
    activated_ids = set()
    for row in base_users.itertuples(index=False):
        if row.user_id in query_events.index:
            query_time = query_events.loc[row.user_id]
            if row.signup_timestamp <= query_time <= row.signup_timestamp + pd.Timedelta(days=7):
                activated_ids.add(row.user_id)
    base_users["activated"] = base_users.user_id.isin(activated_ids)
    result = base_users.groupby(dimension).agg(
        users=("user_id", "nunique"),
        activated_users=("activated", "sum"),
        activation_rate=("activated", "mean"),
    ).reset_index()
    return result.sort_values("users", ascending=False)


def quality_checks(events: pd.DataFrame, users: pd.DataFrame) -> pd.DataFrame:
    checks: list[dict[str, Any]] = []
    def add(name: str, issue_count: int, inspected: int, severity: str, note: str) -> None:
        checks.append({"check": name, "issues": int(issue_count), "records_checked": int(inspected), "status": "PASS" if issue_count == 0 else "REVIEW", "severity": severity, "what_it_checks": note})

    if events.empty:
        add("Event data available", 1, 0, "Critical", "The events table should contain telemetry records.")
        return pd.DataFrame(checks)
    add("Unique event IDs", events.event_id.duplicated().sum(), len(events), "Critical", "Every event must have a unique identifier.")
    add("Required event fields", events[["user_id", "event_name", "event_timestamp", "feature"]].isna().any(axis=1).sum(), len(events), "Critical", "User, event, timestamp and feature fields must be populated.")
    add("Valid event taxonomy", (~events.event_name.isin({"user_signed_up", "onboarding_completed", "prompt_suggestion_clicked", "document_uploaded", "query_submitted", "answer_generated", "citation_clicked", "feedback_submitted", "export_clicked", "error_occurred"})).sum(), len(events), "High", "Event names should match the documented tracking plan.")
    add("Non-negative durations", (events.duration_ms.dropna() < 0).sum(), events.duration_ms.notna().sum(), "Medium", "Event duration cannot be negative.")
    feedback_values = events.feedback_score.dropna()
    add("Feedback score range (1-5)", ((feedback_values < 1) | (feedback_values > 5)).sum(), len(feedback_values), "Medium", "Ratings must remain within the 1-5 scale.")
    user_ids = set(users.user_id.astype(str)) if not users.empty else set()
    add("Valid user references", (~events.user_id.astype(str).isin(user_ids)).sum(), len(events), "Critical", "Every event must map to a known user.")
    timestamps = pd.to_datetime(events.event_timestamp, errors="coerce")
    add("Parseable timestamps", timestamps.isna().sum(), len(events), "High", "Timestamps must use a consistent, parseable format.")
    future_count = int((timestamps.dropna() > pd.Timestamp.now() + pd.Timedelta(days=1)).sum())
    add("No unexpected future events", future_count, len(events), "Medium", "Event timestamps should not be materially in the future.")
    return pd.DataFrame(checks)


def build_insights(events: pd.DataFrame, overview: dict[str, Any], funnel: pd.DataFrame, features: pd.DataFrame) -> list[str]:
    insights: list[str] = []
    if events.empty:
        return ["No telemetry is available for the selected filters. Expand the date range or remove filters."]
    if not funnel.empty and len(funnel) > 1:
        biggest = funnel.iloc[1:].sort_values("drop_off_from_previous", ascending=False).iloc[0]
        insights.append(
            f"Largest journey drop-off: **{biggest['stage']}** has a {biggest['drop_off_from_previous']:.1%} drop from the previous step. Review the preceding screen, error states and next-step guidance."
        )
    if not features.empty:
        top = features.iloc[0]
        insights.append(
            f"Most-used feature by reach: **{top['feature']}** touched {int(top['users']):,} users and generated {int(top['events']):,} events. Protect this workflow while prioritising improvements elsewhere."
        )
    if overview.get("answer_success_rate", 0) < 0.97:
        insights.append("Answer generation success is below the 97% reference threshold. Segment failures by app version, device and model path before changing the UX.")
    else:
        insights.append("Answer generation reliability is above the 97% reference threshold in this sample. Continue monitoring latency and error segments as usage scales.")
    if overview.get("feedback_score", 0) and overview["feedback_score"] < 3.8:
        insights.append("Average submitted feedback is below 3.8/5. Review low-score comments and compare satisfaction by persona and feature.")
    else:
        insights.append("Submitted feedback is healthy in this sample; increase feedback coverage to reduce the risk of a response-only view of satisfaction.")
    return insights[:4]
