from __future__ import annotations

import json
import random
import sqlite3
import uuid
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

ROOT_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT_DIR / "data"
DB_PATH = DATA_DIR / "pulseiq.db"

EVENT_NAMES = [
    "user_signed_up",
    "onboarding_completed",
    "prompt_suggestion_clicked",
    "document_uploaded",
    "query_submitted",
    "answer_generated",
    "citation_clicked",
    "feedback_submitted",
    "export_clicked",
    "error_occurred",
]

FEATURE_BY_EVENT = {
    "user_signed_up": "Acquisition",
    "onboarding_completed": "Onboarding",
    "prompt_suggestion_clicked": "AI Assistant",
    "document_uploaded": "Document Intelligence",
    "query_submitted": "AI Assistant",
    "answer_generated": "AI Assistant",
    "citation_clicked": "Citations & Sources",
    "feedback_submitted": "Feedback",
    "export_clicked": "Export & Sharing",
    "error_occurred": "Reliability",
}


def get_connection(db_path: Path | str = DB_PATH) -> sqlite3.Connection:
    """Return a configured SQLite connection."""
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path, timeout=30)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def create_schema(connection: sqlite3.Connection) -> None:
    connection.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            user_id TEXT PRIMARY KEY,
            signup_date TEXT NOT NULL,
            country TEXT NOT NULL,
            plan TEXT NOT NULL,
            acquisition_channel TEXT NOT NULL,
            persona TEXT NOT NULL,
            device TEXT NOT NULL,
            experiment_variant TEXT NOT NULL CHECK (experiment_variant IN ('A', 'B'))
        );

        CREATE TABLE IF NOT EXISTS events (
            event_id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            session_id TEXT NOT NULL,
            event_name TEXT NOT NULL,
            event_timestamp TEXT NOT NULL,
            feature TEXT NOT NULL,
            duration_ms INTEGER,
            success INTEGER NOT NULL DEFAULT 1 CHECK (success IN (0, 1)),
            feedback_score INTEGER,
            platform TEXT NOT NULL,
            app_version TEXT NOT NULL,
            properties_json TEXT NOT NULL DEFAULT '{}',
            FOREIGN KEY (user_id) REFERENCES users(user_id)
        );

        CREATE TABLE IF NOT EXISTS competitor_benchmarks (
            benchmark_id INTEGER PRIMARY KEY AUTOINCREMENT,
            competitor TEXT NOT NULL,
            workflow TEXT NOT NULL,
            dimension TEXT NOT NULL,
            score INTEGER NOT NULL CHECK (score BETWEEN 1 AND 5),
            evidence_note TEXT NOT NULL,
            source_url TEXT,
            observed_on TEXT NOT NULL,
            reviewer TEXT NOT NULL,
            is_demo INTEGER NOT NULL DEFAULT 0 CHECK (is_demo IN (0, 1))
        );

        CREATE INDEX IF NOT EXISTS idx_events_timestamp ON events(event_timestamp);
        CREATE INDEX IF NOT EXISTS idx_events_user ON events(user_id);
        CREATE INDEX IF NOT EXISTS idx_events_name ON events(event_name);
        CREATE INDEX IF NOT EXISTS idx_users_signup ON users(signup_date);
        CREATE INDEX IF NOT EXISTS idx_users_variant ON users(experiment_variant);
        """
    )
    connection.commit()


def _add_event(
    records: list[dict[str, Any]],
    *,
    user_id: str,
    session_id: str,
    event_name: str,
    timestamp: datetime,
    device: str,
    rng: np.random.Generator,
    duration_ms: int | None = None,
    success: bool = True,
    feedback_score: int | None = None,
    properties: dict[str, Any] | None = None,
) -> None:
    records.append(
        {
            "event_id": f"E{len(records) + 1:08d}",
            "user_id": user_id,
            "session_id": session_id,
            "event_name": event_name,
            "event_timestamp": timestamp.isoformat(timespec="seconds"),
            "feature": FEATURE_BY_EVENT[event_name],
            "duration_ms": duration_ms,
            "success": int(success),
            "feedback_score": feedback_score,
            "platform": device,
            "app_version": str(rng.choice(["2.4.0", "2.4.1", "2.5.0"])),
            "properties_json": json.dumps(properties or {}, ensure_ascii=True),
        }
    )


def seed_database(force: bool = False, n_users: int = 1_100, db_path: Path | str = DB_PATH) -> dict[str, int]:
    """Create a deterministic, realistic synthetic product telemetry dataset."""
    connection = get_connection(db_path)
    create_schema(connection)

    user_count = connection.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    event_count = connection.execute("SELECT COUNT(*) FROM events").fetchone()[0]
    if user_count and event_count and not force:
        connection.close()
        return {"users": int(user_count), "events": int(event_count)}

    if force:
        connection.execute("DELETE FROM events")
        connection.execute("DELETE FROM users")
        connection.execute("DELETE FROM competitor_benchmarks")
        connection.commit()

    rng = np.random.default_rng(20261205)
    py_rng = random.Random(20261205)
    today = date.today()
    countries = ["India", "United States", "United Kingdom", "Canada", "Germany", "Australia", "Singapore"]
    country_probs = [0.36, 0.22, 0.12, 0.10, 0.08, 0.07, 0.05]
    plans = ["Free", "Pro", "Team"]
    plan_probs = [0.68, 0.24, 0.08]
    channels = ["Organic search", "Referral", "LinkedIn", "Product Hunt", "Direct", "Partner"]
    channel_probs = [0.28, 0.18, 0.15, 0.10, 0.19, 0.10]
    personas = ["Student / Researcher", "Analyst", "Product Manager", "Engineer", "Consultant"]
    persona_probs = [0.20, 0.20, 0.20, 0.20, 0.20]
    devices = ["Web desktop", "Web mobile", "Tablet"]
    device_probs = [0.73, 0.22, 0.05]

    user_records: list[tuple[Any, ...]] = []
    event_records: list[dict[str, Any]] = []
    users_meta: list[dict[str, Any]] = []

    for index in range(1, n_users + 1):
        user_id = f"U{index:05d}"
        age_days = int(rng.integers(8, 91))  # 8-90 days old; mature enough for retention analysis.
        signup_day = today - timedelta(days=age_days)
        signup_time = datetime.combine(signup_day, datetime.min.time()) + timedelta(
            hours=int(rng.integers(7, 22)), minutes=int(rng.integers(0, 60))
        )
        country = str(rng.choice(countries, p=country_probs))
        plan = str(rng.choice(plans, p=plan_probs))
        channel = str(rng.choice(channels, p=channel_probs))
        persona = str(rng.choice(personas, p=persona_probs))
        device = str(rng.choice(devices, p=device_probs))
        variant = str(rng.choice(["A", "B"]))
        user_records.append(
            (user_id, signup_day.isoformat(), country, plan, channel, persona, device, variant)
        )
        users_meta.append(
            {
                "user_id": user_id,
                "signup_time": signup_time,
                "age_days": age_days,
                "device": device,
                "variant": variant,
            }
        )

        signup_session = f"S{index:05d}-01"
        _add_event(
            event_records,
            user_id=user_id,
            session_id=signup_session,
            event_name="user_signed_up",
            timestamp=signup_time,
            device=device,
            rng=rng,
            duration_ms=int(rng.integers(400, 1_800)),
            properties={"source": channel},
        )

        onboarding_probability = 0.75 if variant == "A" else 0.83
        onboarded = bool(rng.random() < onboarding_probability)
        current_time = signup_time + timedelta(minutes=int(rng.integers(2, 35)))
        if onboarded:
            _add_event(
                event_records,
                user_id=user_id,
                session_id=signup_session,
                event_name="onboarding_completed",
                timestamp=current_time,
                device=device,
                rng=rng,
                duration_ms=int(rng.integers(8_000, 75_000)),
            )
            if rng.random() < 0.43:
                _add_event(
                    event_records,
                    user_id=user_id,
                    session_id=signup_session,
                    event_name="prompt_suggestion_clicked",
                    timestamp=current_time + timedelta(seconds=int(rng.integers(20, 180))),
                    device=device,
                    rng=rng,
                    duration_ms=int(rng.integers(300, 1_500)),
                    properties={"prompt_category": str(rng.choice(["Summarise", "Compare", "Extract", "Explain"]))},
                )

        # A more effective guided onboarding variant improves early activation.
        upload_probability = (0.69 if variant == "A" else 0.76) if onboarded else 0.08
        uploaded = bool(rng.random() < upload_probability)
        if uploaded:
            upload_time = current_time + timedelta(minutes=int(rng.integers(1, 22)))
            _add_event(
                event_records,
                user_id=user_id,
                session_id=signup_session,
                event_name="document_uploaded",
                timestamp=upload_time,
                device=device,
                rng=rng,
                duration_ms=int(rng.integers(1_500, 12_000)),
                properties={"file_type": str(rng.choice(["PDF", "DOCX", "PPTX"])), "file_size_mb": round(float(rng.uniform(0.2, 18)), 2)},
            )
        else:
            upload_time = current_time + timedelta(minutes=5)

        query_probability = (0.82 if variant == "A" else 0.88) if uploaded else (0.22 if onboarded else 0.05)
        queried = bool(rng.random() < query_probability)
        if queried:
            query_time = upload_time + timedelta(minutes=int(rng.integers(1, 18)))
            _add_event(
                event_records,
                user_id=user_id,
                session_id=signup_session,
                event_name="query_submitted",
                timestamp=query_time,
                device=device,
                rng=rng,
                duration_ms=int(rng.integers(250, 1_300)),
                properties={"query_type": str(rng.choice(["Summary", "Fact lookup", "Comparison", "Reasoning"]))},
            )
            answer_time = query_time + timedelta(seconds=int(rng.integers(3, 18)))
            answer_success = bool(rng.random() > 0.025)
            _add_event(
                event_records,
                user_id=user_id,
                session_id=signup_session,
                event_name="answer_generated",
                timestamp=answer_time,
                device=device,
                rng=rng,
                duration_ms=int(rng.lognormal(mean=8.45, sigma=0.38)),
                success=answer_success,
                properties={"model_family": str(rng.choice(["General", "Reasoning", "Fast"]))},
            )
            if answer_success and rng.random() < 0.54:
                _add_event(
                    event_records,
                    user_id=user_id,
                    session_id=signup_session,
                    event_name="citation_clicked",
                    timestamp=answer_time + timedelta(seconds=int(rng.integers(5, 100))),
                    device=device,
                    rng=rng,
                    duration_ms=int(rng.integers(500, 2_500)),
                )
            if rng.random() < 0.32:
                rating = int(rng.choice([1, 2, 3, 4, 5], p=[0.04, 0.06, 0.18, 0.40, 0.32]))
                _add_event(
                    event_records,
                    user_id=user_id,
                    session_id=signup_session,
                    event_name="feedback_submitted",
                    timestamp=answer_time + timedelta(minutes=int(rng.integers(1, 8))),
                    device=device,
                    rng=rng,
                    duration_ms=int(rng.integers(1_000, 5_000)),
                    feedback_score=rating,
                    properties={"feedback_channel": "In-app thumbs and rating"},
                )
            if rng.random() < 0.16:
                _add_event(
                    event_records,
                    user_id=user_id,
                    session_id=signup_session,
                    event_name="export_clicked",
                    timestamp=answer_time + timedelta(minutes=int(rng.integers(1, 12))),
                    device=device,
                    rng=rng,
                    duration_ms=int(rng.integers(400, 2_500)),
                    properties={"format": str(rng.choice(["PDF", "DOCX", "Markdown"]))},
                )

        # Return visits with a decaying probability, creating realistic retention curves.
        possible_days = np.arange(1, age_days + 1)
        if len(possible_days):
            expected_sessions = min(10, max(0.5, age_days * (0.075 if variant == "A" else 0.088)))
            return_count = min(len(possible_days), int(rng.poisson(expected_sessions)))
            if return_count > 0:
                weights = 1 / np.sqrt(possible_days + 1)
                weights = weights / weights.sum()
                return_days = sorted(rng.choice(possible_days, size=return_count, replace=False, p=weights).tolist())
            else:
                return_days = []
            for session_number, day_offset in enumerate(return_days, start=2):
                session_id = f"S{index:05d}-{session_number:02d}"
                session_time = signup_time + timedelta(days=int(day_offset), hours=int(rng.integers(7, 23)))
                _add_event(
                    event_records,
                    user_id=user_id,
                    session_id=session_id,
                    event_name="query_submitted",
                    timestamp=session_time,
                    device=device,
                    rng=rng,
                    duration_ms=int(rng.integers(250, 1_200)),
                    properties={"query_type": str(rng.choice(["Summary", "Fact lookup", "Comparison", "Reasoning"]))},
                )
                _add_event(
                    event_records,
                    user_id=user_id,
                    session_id=session_id,
                    event_name="answer_generated",
                    timestamp=session_time + timedelta(seconds=int(rng.integers(3, 15))),
                    device=device,
                    rng=rng,
                    duration_ms=int(rng.lognormal(mean=8.45, sigma=0.4)),
                    success=bool(rng.random() > 0.025),
                )
                if rng.random() < 0.38:
                    _add_event(
                        event_records,
                        user_id=user_id,
                        session_id=session_id,
                        event_name="citation_clicked",
                        timestamp=session_time + timedelta(minutes=int(rng.integers(1, 5))),
                        device=device,
                        rng=rng,
                        duration_ms=int(rng.integers(450, 2_300)),
                    )
                if rng.random() < 0.09:
                    _add_event(
                        event_records,
                        user_id=user_id,
                        session_id=session_id,
                        event_name="feedback_submitted",
                        timestamp=session_time + timedelta(minutes=int(rng.integers(1, 7))),
                        device=device,
                        rng=rng,
                        duration_ms=int(rng.integers(1_000, 4_000)),
                        feedback_score=int(rng.choice([2, 3, 4, 5], p=[0.05, 0.2, 0.43, 0.32])),
                    )

        if rng.random() < 0.045:
            error_session = signup_session if not queried else f"S{index:05d}-ERR"
            _add_event(
                event_records,
                user_id=user_id,
                session_id=error_session,
                event_name="error_occurred",
                timestamp=signup_time + timedelta(hours=int(rng.integers(1, max(2, age_days * 12)))),
                device=device,
                rng=rng,
                duration_ms=int(rng.integers(100, 1_000)),
                success=False,
                properties={"error_type": str(rng.choice(["Upload timeout", "Generation timeout", "Network error"]))},
            )

    # Keep the demo dataset bounded by the current clock so timestamp QA is clean on first launch.
    now = datetime.now()
    for row in event_records:
        parsed_time = datetime.fromisoformat(row["event_timestamp"])
        if parsed_time > now:
            row["event_timestamp"] = now.isoformat(timespec="seconds")
    event_records.sort(key=lambda row: row["event_timestamp"])
    # Re-assign IDs after sorting so IDs correspond to stable chronological insertion order.
    for event_index, row in enumerate(event_records, start=1):
        row["event_id"] = f"E{event_index:08d}"

    connection.executemany(
        """INSERT INTO users
        (user_id, signup_date, country, plan, acquisition_channel, persona, device, experiment_variant)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        user_records,
    )
    connection.executemany(
        """INSERT INTO events
        (event_id, user_id, session_id, event_name, event_timestamp, feature, duration_ms,
         success, feedback_score, platform, app_version, properties_json)
        VALUES (:event_id, :user_id, :session_id, :event_name, :event_timestamp, :feature,
                :duration_ms, :success, :feedback_score, :platform, :app_version, :properties_json)""",
        event_records,
    )
    connection.commit()

    counts = {
        "users": int(connection.execute("SELECT COUNT(*) FROM users").fetchone()[0]),
        "events": int(connection.execute("SELECT COUNT(*) FROM events").fetchone()[0]),
    }
    connection.close()
    return counts


def load_events(db_path: Path | str = DB_PATH) -> pd.DataFrame:
    connection = get_connection(db_path)
    frame = pd.read_sql_query(
        """SELECT e.*, u.signup_date, u.country, u.plan, u.acquisition_channel,
                  u.persona, u.device AS user_device, u.experiment_variant
           FROM events e JOIN users u ON e.user_id = u.user_id
           ORDER BY e.event_timestamp""",
        connection,
    )
    connection.close()
    if not frame.empty:
        frame["event_timestamp"] = pd.to_datetime(frame["event_timestamp"], errors="coerce", format="mixed")
        frame["signup_date"] = pd.to_datetime(frame["signup_date"], errors="coerce")
        frame["event_date"] = frame["event_timestamp"].dt.date
    return frame


def load_users(db_path: Path | str = DB_PATH) -> pd.DataFrame:
    connection = get_connection(db_path)
    frame = pd.read_sql_query("SELECT * FROM users ORDER BY signup_date", connection)
    connection.close()
    if not frame.empty:
        frame["signup_date"] = pd.to_datetime(frame["signup_date"], errors="coerce")
    return frame


def load_benchmarks(db_path: Path | str = DB_PATH) -> pd.DataFrame:
    connection = get_connection(db_path)
    frame = pd.read_sql_query(
        """SELECT benchmark_id, competitor, workflow, dimension, score, evidence_note,
                  source_url, observed_on, reviewer, is_demo
           FROM competitor_benchmarks ORDER BY workflow, competitor, dimension""",
        connection,
    )
    connection.close()
    return frame


def add_benchmark(
    competitor: str,
    workflow: str,
    dimension: str,
    score: int,
    evidence_note: str,
    source_url: str = "",
    reviewer: str = "Analyst",
    db_path: Path | str = DB_PATH,
) -> None:
    connection = get_connection(db_path)
    connection.execute(
        """INSERT INTO competitor_benchmarks
        (competitor, workflow, dimension, score, evidence_note, source_url, observed_on, reviewer, is_demo)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)""",
        (
            competitor.strip(),
            workflow.strip(),
            dimension.strip(),
            int(score),
            evidence_note.strip(),
            source_url.strip() or None,
            date.today().isoformat(),
            reviewer.strip() or "Analyst",
        ),
    )
    connection.commit()
    connection.close()



def create_sandbox_user(
    *,
    country: str = "India",
    plan: str = "Free",
    acquisition_channel: str = "Direct",
    persona: str = "Analyst",
    device: str = "Web desktop",
    experiment_variant: str = "A",
    db_path: Path | str = DB_PATH,
) -> tuple[str, str]:
    """Create a user in the local product simulator and record the signup event.

    Unlike the seeded sample population, this user is created from an actual
    Streamlit form submission and is persisted to SQLite immediately.
    """
    if experiment_variant not in {"A", "B"}:
        raise ValueError("Experiment variant must be A or B.")
    user_id = f"LIVE-{uuid.uuid4().hex[:10].upper()}"
    session_id = f"SES-{uuid.uuid4().hex[:10].upper()}"
    now = datetime.now()
    connection = get_connection(db_path)
    create_schema(connection)
    try:
        connection.execute(
            """INSERT INTO users
            (user_id, signup_date, country, plan, acquisition_channel, persona, device, experiment_variant)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (user_id, now.date().isoformat(), country, plan, acquisition_channel, persona, device, experiment_variant),
        )
        _insert_product_event(
            connection,
            user_id=user_id,
            session_id=session_id,
            event_name="user_signed_up",
            timestamp=now,
            device=device,
            duration_ms=650,
            success=True,
            properties={"source": acquisition_channel, "origin": "interactive_product_sandbox"},
        )
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()
    return user_id, session_id


def _insert_product_event(
    connection: sqlite3.Connection,
    *,
    user_id: str,
    session_id: str,
    event_name: str,
    timestamp: datetime,
    device: str,
    duration_ms: int | None = None,
    success: bool = True,
    feedback_score: int | None = None,
    properties: dict[str, Any] | None = None,
) -> str:
    """Insert one telemetry event. Caller owns the transaction."""
    if event_name not in EVENT_NAMES:
        raise ValueError(f"Unsupported event name: {event_name}")
    if duration_ms is not None and duration_ms < 0:
        raise ValueError("duration_ms cannot be negative")
    if feedback_score is not None and not 1 <= int(feedback_score) <= 5:
        raise ValueError("feedback_score must be between 1 and 5")
    event_id = f"EVT-{uuid.uuid4().hex[:14].upper()}"
    connection.execute(
        """INSERT INTO events
        (event_id, user_id, session_id, event_name, event_timestamp, feature, duration_ms,
         success, feedback_score, platform, app_version, properties_json)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            event_id, user_id, session_id, event_name, timestamp.isoformat(timespec="milliseconds"),
            FEATURE_BY_EVENT[event_name], duration_ms, int(bool(success)), feedback_score,
            device, "sandbox-1.0.0", json.dumps(properties or {}, ensure_ascii=False),
        ),
    )
    return event_id


def record_product_event(
    user_id: str,
    session_id: str,
    event_name: str,
    *,
    duration_ms: int | None = None,
    success: bool = True,
    feedback_score: int | None = None,
    properties: dict[str, Any] | None = None,
    db_path: Path | str = DB_PATH,
) -> str:
    """Persist a single action performed in the interactive product sandbox."""
    connection = get_connection(db_path)
    create_schema(connection)
    try:
        user = connection.execute(
            "SELECT device FROM users WHERE user_id = ?", (user_id,)
        ).fetchone()
        if user is None:
            raise ValueError(f"Unknown user_id: {user_id}")
        event_id = _insert_product_event(
            connection,
            user_id=user_id,
            session_id=session_id,
            event_name=event_name,
            timestamp=datetime.now(),
            device=str(user["device"]),
            duration_ms=duration_ms,
            success=success,
            feedback_score=feedback_score,
            properties=properties,
        )
        connection.commit()
        return event_id
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()

def run_readonly_query(query: str, db_path: Path | str = DB_PATH) -> pd.DataFrame:
    """Execute a single read-only SELECT/WITH query against the project database."""
    clean_query = query.strip().rstrip(";").strip()
    if not clean_query:
        raise ValueError("Enter a SQL query first.")
    first_word = clean_query.split(None, 1)[0].lower()
    if first_word not in {"select", "with"}:
        raise ValueError("Only read-only SELECT or WITH queries are allowed.")
    connection = get_connection(db_path)
    try:
        connection.execute("PRAGMA query_only = ON")
        cursor = connection.execute(clean_query)
        columns = [item[0] for item in cursor.description] if cursor.description else []
        rows = cursor.fetchmany(5_001)
        if len(rows) > 5_000:
            rows = rows[:5_000]
        return pd.DataFrame([tuple(row) for row in rows], columns=columns)
    finally:
        connection.close()
