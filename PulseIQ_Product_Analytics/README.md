# PulseIQ — AI Product Experience & Usage Analytics Platform

**A product analytics workbench with an interactive telemetry simulator.** PulseIQ Interactive AI product analytics workbench with SQLite event instrumentation, SQL-based adoption/funnel/retention analysis, A/B testing, UX benchmarking, data-quality checks and Excel reporting demonstrates how product actions become structured events, how those events are stored in a relational database, and how an analyst turns them into adoption, funnel, retention, experiment, reliability and stakeholder-reporting insights.

> **Data honesty:** The first-run sample population and its history are synthetic. The Product Sandbox is interactive: when you create a test user or perform an action, the application writes a new event row to the local SQLite database. Those are real database writes, but they are still local test activity—not customer telemetry. The sandbox's AI response is a labelled placeholder and does not call an LLM. No competitor scores are preloaded; benchmark observations must be entered by the analyst with evidence.


## Core Capabilities

- **Product & Experience Analytics:** Feature adoption, user engagement, product usage metrics, user journey analysis and conversion funnel tracking.
- **Behavioural Analytics:** Cohort-based retention, user segmentation, drop-off analysis and engagement trends.
- **Statistical Analysis:** A/B testing, hypothesis testing, conversion lift, statistical significance and confidence interval analysis.
- **SQL & Data Analysis:** Data extraction, filtering, joins, aggregations, CTEs and analytical queries using SQLite.
- **Spreadsheet & Reporting:** Excel formula-based analysis, lookup functions (XLOOKUP, INDEX/MATCH), conditional calculations, KPI reporting and PivotTable-ready data exports.
- **Business Intelligence & Visualization:** Interactive dashboards, KPI tracking, trend analysis and data visualization using Streamlit and Plotly.
- **Data Quality & Governance:** Event validation, duplicate detection, missing-value checks and product telemetry quality monitoring.
- **Secondary Research & Benchmarking:** Structured competitor UX benchmarking, feature comparisons and evidence-based observations.
- **Product Instrumentation:** Event tracking, event taxonomy, user activity logging and product analytics data pipelines.


## Technology stack

- **Application:** Python, Streamlit
- **Database:** SQLite, SQL, relational schema, indexes and transactions
- **Data analysis:** Pandas, NumPy
- **Visualisation:** Plotly
- **Reporting:** Excel / XLSX export with OpenPyXL; CSV export
- **Statistics:** two-proportion z-test, p-value, relative and absolute lift, 95% confidence interval
- **Testing:** Python `unittest`, temporary database integration tests

## Run in VS Code (Windows)

1. Extract the ZIP and open the `pulseiq_product_analytics` folder in VS Code.
2. Open the VS Code PowerShell terminal in that folder.
3. Run:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\run_local.ps1
```

The launcher creates `.venv` if it does not exist, installs the packages in `requirements.txt`, and starts Streamlit. On first launch the application creates `data/pulseiq.db` and seeds the sample dataset.

Open the local URL printed in the terminal, normally:

```text
http://localhost:8501
```

### Manual setup (alternative)

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
python -m streamlit run app.py
```

No API key, cloud account, Docker container or paid service is needed.

## Important: do not confuse the launcher with the project

`run_local.ps1` is a convenience launcher. It only creates the virtual environment, installs dependencies and starts the app. The actual implementation is in `app.py` and `src/`:

- `app.py` — product analytics UI, filters, charts, SQL interface, sandbox actions and exports.
- `src/database.py` — schema, sample-data creation, database reads/writes and event validation.
- `src/analytics.py` — KPI definitions, funnel, retention, experiment calculations, segmentation and data-quality checks.
- `src/reporting.py` — stakeholder Excel workbook generation.
- `tests/` — automated tests.

The full explanation is in [`docs/CODEBASE_GUIDE.md`](docs/CODEBASE_GUIDE.md).

## Interactive Product Sandbox

Open the **Product Sandbox** tab:

1. Create a test user and assign a plan, device, persona, acquisition channel and experiment variant.
2. Complete onboarding.
3. Upload a small PDF, TXT, CSV or DOCX file. The simulator records the file metadata; it does not process the document contents.
4. Click a suggested prompt.
5. Submit a question. The app writes `query_submitted` and `answer_generated` events. The response shown is explicitly simulated.
6. Open a citation and submit feedback.
7. Optionally record an error and an export action.
8. Inspect the raw event timeline. The rows are stored in `data/pulseiq.db`.
9. Open Feature Analytics, Journey & Funnel, Data Quality & SQL and Export Centre to analyse the same activity.

The app invalidates its cached data after each action so the new database rows can appear in the analytics views. Keep the global date range broad and all relevant plan/country/device filters selected when demonstrating new test activity.

## Analytics modules

1. **Executive Overview:** new users, query-active users, 7-day activation, response duration, feedback, daily engagement and analyst readout.
2. **Feature Analytics:** unique reach, total events, events per user, success rate and event duration by feature.
3. **Journey & Funnel:** sequential progression from sign-up to citation click, with stage conversion and drop-off.
4. **Retention Cohorts:** weekly signup cohorts and return activity by cohort age. Incomplete future cohort-weeks are suppressed.
5. **Experiment Lab:** 7-day first-query activation for variants A/B, two-proportion z-test, p-value, relative lift and confidence interval.
6. **Segments:** activation by plan, country, acquisition channel, persona and device.
7. **UX Benchmarking:** add evidence-backed observations with workflow, dimension, score, source URL, date and reviewer. A score without evidence should not be treated as research.
8. **Data Quality & SQL:** event-quality checks and a read-only SQL console with a 5,000-row output cap.
9. **Export Centre:** stakeholder Excel workbook and filtered CSV datasets. The workbook includes raw event/user tabs and a formula lab with `COUNTIF`, `COUNTIFS`, `SUMIFS`, `AVERAGEIFS`, `IFERROR`, `XLOOKUP` and `INDEX/MATCH` examples.
10. **Product Sandbox:** instrumented, interactive product workflow that creates new telemetry rows.

## Database model

### `users` — one row per user

`user_id`, `signup_date`, `country`, `plan`, `acquisition_channel`, `persona`, `device`, `experiment_variant`.

### `events` — one row per product action

`event_id`, `user_id`, `session_id`, `event_name`, `event_timestamp`, `feature`, `duration_ms`, `success`, `feedback_score`, `platform`, `app_version`, `properties_json`.

### `competitor_benchmarks` — one row per documented observation

`competitor`, `workflow`, `dimension`, `score`, `evidence_note`, `source_url`, `observed_on`, `reviewer`, `is_demo`.

The `user_id` foreign key connects event behaviour to user dimensions. `properties_json` stores event-specific attributes such as file type or error type.

## Test the project

### Automated tests

Open a second VS Code terminal in the project folder. Activate `.venv` first if it is not already active, then run:

```powershell
python -m unittest discover -s tests -v
```

Expected: **11 tests pass**. They cover sample data creation, activation metric bounds, sequential funnel, cohort baseline, A/B output, data-quality checks, SQL read-only protection, live sandbox user/event writes, invalid event rejection and Excel generation. The tests use temporary databases so they do not modify your app's main database.

Also run the Python syntax check:

```powershell
python -m compileall -q .
```

Or, on Windows after creating `.venv`, run `.\run_tests.ps1` to execute both checks. No output from `compileall` means Python found no syntax errors.

### Verify a sandbox user with SQL

In **Data Quality & SQL**, run:

```sql
SELECT
    user_id,
    event_timestamp,
    event_name,
    feature,
    duration_ms,
    success
FROM events
WHERE user_id LIKE 'LIVE-%'
ORDER BY event_timestamp DESC;
```

You should see the test user's signup and the actions you performed. You can also inspect the database with a SQLite viewer, but the in-app SQL console is enough for the demo.

## Example analyst SQL

More queries are saved in [`sql/analyst_queries.sql`](sql/analyst_queries.sql). Example feature reach query:

```sql
SELECT
    feature,
    COUNT(*) AS event_count,
    COUNT(DISTINCT user_id) AS unique_users,
    ROUND(1.0 * COUNT(*) / NULLIF(COUNT(DISTINCT user_id), 0), 2) AS events_per_user
FROM events
GROUP BY feature
ORDER BY unique_users DESC;
```

### creating PivotTables from exported data

The generated workbook gives you the source tables and formula examples; it does not generate a native Excel PivotTable object. To demonstrate the PivotTable, open the downloaded workbook in Excel:

1. Open the `Raw Events` sheet and click a cell inside the data.
2. Choose **Insert → PivotTable → From Table/Range** and place it on a new worksheet.
3. Drag `feature` to **Rows**, `plan` to **Columns**, and `event_id` to **Values** (ensure it is set to **Count**).
4. Add `country` or `user_device` to **Filters**. Change the filter and show how the summary updates.
5. Optionally create a second PivotTable with `event_name` as Rows and `user_id` as Values. For a distinct-user count, select **Add this data to the Data Model** when creating the PivotTable and choose **Distinct Count** if your Excel version supports it.

This is a genuine Excel PivotTable built from the project's exported raw data. Do not claim the application itself auto-generates PivotTables.
