# Codebase guide — understand what each part does

This is an analyst workbench plus an instrumented local product simulator. It is intentionally split into UI, persistence, analytics, reporting and tests so the business logic is not buried in one Streamlit file.

## 1. Data flow

```text
User clicks an action in Product Sandbox
              |
              v
app.py calls create_sandbox_user() or record_product_event()
              |
              v
src/database.py validates input and writes rows to SQLite
              |
              v
app.py clears Streamlit's cached snapshot and reruns
              |
              v
load_events() joins events to user attributes
              |
              v
src/analytics.py calculates KPIs, funnels, cohorts and tests
              |
              v
Plotly charts / Streamlit tables / Excel export
```

The initial sample population is synthetic and is generated locally so the portfolio app has data on first launch. The Product Sandbox is different: each action you perform creates a new row in the database. It is still test activity, not real customer telemetry.

## 2. Main files

### `app.py` — user interface and orchestration

- Creates the Streamlit pages and global filters.
- Loads a cached snapshot from SQLite.
- Passes filtered DataFrames into functions in `src/analytics.py`.
- Renders charts, data tables, a read-only SQL console and Excel/CSV downloads.
- The Product Sandbox calls the event-writing functions after a user action, clears cached data and reruns the app so the new event appears in analytics.

The UI should not contain the underlying SQL calculations or statistical formulas. Those belong in the modules below.

### `src/database.py` — persistence and event instrumentation

- `create_schema()` creates `users`, `events` and `competitor_benchmarks` and adds indexes.
- `seed_database()` generates a repeatable synthetic population for first-run exploration.
- `create_sandbox_user()` inserts a user and a `user_signed_up` event in one transaction.
- `_insert_product_event()` validates and inserts one event. It creates a unique event ID and maps the event name to a product feature.
- `record_product_event()` checks that the user exists, wraps the write in a transaction, commits on success and rolls back on failure.
- `load_events()` joins events to user dimensions so product usage can be analysed by plan, country, persona, acquisition channel and device.
- `run_readonly_query()` executes a single `SELECT` or `WITH` query with SQLite query-only mode enabled and a 5,000-row display limit.

### `src/analytics.py` — metric definitions and calculations

- `overview_metrics()` calculates active users, mature-user 7-day activation, response time, feedback, success and error rates.
- `feature_metrics()` calculates unique reach, event volume, events per user, success rate and duration.
- `funnel_metrics()` checks chronological stage progression for each user; a later stage only counts after the previous stage.
- `retention_cohorts()` groups users by signup week and measures return activity by cohort age.
- `experiment_analysis()` compares 7-day activation for variants A and B using a two-proportion z-test and a 95% confidence interval.
- `segment_metrics()` compares activation across user attributes.
- `quality_checks()` checks duplicate IDs, required fields, event taxonomy, duration, feedback ranges, foreign-key references, timestamps and future events.
- `build_insights()` turns selected metrics into investigation prompts. These are prompts to investigate, not causal explanations.

### `src/reporting.py` — stakeholder deliverables

Builds an Excel workbook in memory. The workbook has separate tabs for summary, funnel, feature usage, experiment results, retention cohorts, benchmark observations, data-quality checks, raw event/user rows and a formula lab. The formula lab demonstrates conditional aggregation (`COUNTIF`, `COUNTIFS`, `SUMIFS`, `AVERAGEIFS`), error handling (`IFERROR`) and lookup formulas (`XLOOKUP`, `INDEX/MATCH`). It provides source data from which an analyst can create a native Excel PivotTable; OpenPyXL does not generate the PivotTable object in this app.

### `tests/test_core.py` — automated checks

Uses temporary SQLite databases, so tests do not alter your real project database. It checks the seeded data, metrics, retention, experiment outputs, quality rules, SQL read-only restriction, live sandbox writes and Excel generation.

## 3. What happens when you create a sandbox user?

1. The form collects plan, country, device, persona, acquisition channel and experiment assignment.
2. `create_sandbox_user()` generates a unique `LIVE-...` user ID and a session ID.
3. A transaction inserts one row into `users` and one `user_signed_up` event into `events`.
4. The app clears its cache and reruns. The new rows are loaded from SQLite.
5. Each subsequent action (onboarding, document upload, query, answer, citation, feedback, export or error) calls `record_product_event()` and inserts a separate event row.
6. The same rows are available in the sandbox event timeline, the dashboard, the SQL console and CSV/Excel exports.

The answer shown by the sandbox is a labelled placeholder. No model/API is called. The project is measuring the interaction workflow, not claiming to implement an AI assistant.

## 4. Core tables

- `users`: one row per user, including signup date and dimensions used for segmentation.
- `events`: one row per tracked action. `user_id` links an event to its user. `properties_json` stores event-specific attributes without adding a new database column for every event type.
- `competitor_benchmarks`: one row per analyst-entered score, with observation notes, date, reviewer and optional source URL. No competitors are pre-scored in a new database.

## 5. Important analytical cautions

- 7-day activation needs a complete seven-day observation window; very recent signups are excluded from the denominator.
- The funnel is chronological but does not currently impose a maximum time between consecutive stages.
- Retention definitions depend on the activity-event list in `src/analytics.py`.
- A p-value is not the probability that a hypothesis is true. A non-significant result does not prove equivalence.
- The synthetic experiment is only a demonstration of the method. A real experiment requires verified random assignment, exposure logging, guardrails, sample-size planning and an agreed analysis plan.
- Event actions in Product Sandbox are real database writes, but they remain local test data.
