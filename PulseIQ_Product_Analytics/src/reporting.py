from __future__ import annotations

from io import BytesIO
from typing import Any

import pandas as pd
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter


def create_excel_report(
    overview: dict[str, Any],
    funnel: pd.DataFrame,
    features: pd.DataFrame,
    experiment_summary: pd.DataFrame,
    retention: pd.DataFrame,
    benchmarks: pd.DataFrame,
    quality: pd.DataFrame,
    start_date: str,
    end_date: str,
    events_data: pd.DataFrame | None = None,
    users_data: pd.DataFrame | None = None,
) -> bytes:
    """Create a formatted, multi-sheet stakeholder workbook in memory."""
    output = BytesIO()
    overview_rows = [
        ("Reporting period", f"{start_date} to {end_date}"),
        ("Signed-up users", overview.get("total_users", 0)),
        ("Users who submitted a query", overview.get("active_users", 0)),
        ("Sessions", overview.get("sessions", 0)),
        ("7-day first-query activation (mature cohort)", overview.get("activation_rate", 0)),
        ("Eligible mature sign-ups", overview.get("eligible_activation_users", 0)),
        ("Activated within 7 days", overview.get("activated_within_7d", 0)),
        ("Average AI response time (seconds)", overview.get("avg_response_seconds", 0)),
        ("Average submitted feedback (1-5)", overview.get("feedback_score", 0)),
        ("Answer generation success rate", overview.get("answer_success_rate", 0)),
        ("Error events / all events", overview.get("error_rate", 0)),
        ("Events analysed", overview.get("events", 0)),
        ("Data note", "Contains synthetic seed telemetry and/or local Product Sandbox test activity; not customer data."),
    ]
    overview_df = pd.DataFrame(overview_rows, columns=["Metric", "Value"])
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        overview_df.to_excel(writer, sheet_name="Executive Summary", index=False)
        funnel.to_excel(writer, sheet_name="Conversion Funnel", index=False)
        features.to_excel(writer, sheet_name="Feature Usage", index=False)
        experiment_summary.to_excel(writer, sheet_name="A-B Experiment", index=False)
        retention.to_excel(writer, sheet_name="Cohort Retention")
        benchmarks.to_excel(writer, sheet_name="UX Benchmarking", index=False)
        quality.to_excel(writer, sheet_name="Data Quality", index=False)

        # Include the selected source rows so recipients can audit calculations.
        events_data = events_data if events_data is not None else pd.DataFrame()
        users_data = users_data if users_data is not None else pd.DataFrame()
        event_columns = [
            "event_id", "user_id", "session_id", "event_name", "event_timestamp",
            "feature", "duration_ms", "success", "feedback_score", "platform",
            "app_version", "properties_json", "plan", "country",
            "acquisition_channel", "persona", "user_device",
        ]
        user_columns = [
            "user_id", "signup_date", "country", "plan", "acquisition_channel",
            "persona", "device", "experiment_variant",
        ]
        raw_events = events_data.reindex(columns=event_columns)
        raw_users = users_data.reindex(columns=user_columns)
        raw_events.to_excel(writer, sheet_name="Raw Events", index=False)
        raw_users.to_excel(writer, sheet_name="Raw Users", index=False)

        workbook = writer.book
        formula_ws = workbook.create_sheet("KPI Formula Lab")
        formula_ws.append(["Excel metric / technique", "Formula / example", "What it demonstrates"])
        event_last = max(len(raw_events) + 1, 2)
        user_last = max(len(raw_users) + 1, 2)
        event_name_range = f"'Raw Events'!$D$2:$D${event_last}"
        duration_range = f"'Raw Events'!$G$2:$G${event_last}"
        success_range = f"'Raw Events'!$H$2:$H${event_last}"
        feedback_range = f"'Raw Events'!$I$2:$I${event_last}"
        raw_event_id_range = f"'Raw Events'!$A$2:$A${event_last}"
        raw_user_id_range = f"'Raw Users'!$A$2:$A${user_last}"
        formula_rows = [
            ("Total tracked events", f"=COUNTA({raw_event_id_range})", "COUNTA counts non-empty event IDs."),
            ("Users in selected population", f"=COUNTA({raw_user_id_range})", "The Raw Users tab contains one row per user."),
            ("Query submissions", f'=COUNTIF({event_name_range},"query_submitted")', "COUNTIF counts events that match a criterion."),
            ("Feedback events rated 4 or 5", f'=COUNTIFS({event_name_range},"feedback_submitted",{feedback_range},">=4")', "COUNTIFS applies multiple criteria."),
            ("Answer success rate", f'=IFERROR(SUMIFS({success_range},{event_name_range},"answer_generated")/COUNTIF({event_name_range},"answer_generated"),0)', "SUMIFS with COUNTIF calculates a conditional success rate; IFERROR handles an empty denominator."),
            ("Average answer latency (seconds)", f'=IFERROR(AVERAGEIFS({duration_range},{event_name_range},"answer_generated")/1000,0)', "AVERAGEIFS calculates average duration for answer events only."),
        ]
        for row in formula_rows:
            formula_ws.append(list(row))

        # Demonstrate a lookup formula against the raw user dimension table.
        formula_ws.append([])
        formula_ws.append(["User lookup example", "Plan (XLOOKUP)", "Plan (INDEX/MATCH)"])
        example_ids = raw_users["user_id"].head(5).tolist() if "user_id" in raw_users else []
        for user_id in example_ids:
            row_number = formula_ws.max_row + 1
            formula_ws.cell(row_number, 1, user_id)
            formula_ws.cell(row_number, 2, f"=XLOOKUP(A{row_number},{raw_user_id_range},'Raw Users'!$D$2:$D${user_last},\"Not found\")")
            formula_ws.cell(row_number, 3, f"=IFERROR(INDEX('Raw Users'!$D$2:$D${user_last},MATCH(A{row_number},{raw_user_id_range},0)),\"Not found\")")

        # Formula-driven event counts act as a transparent pivot-style summary.
        formula_ws.append([])
        formula_ws.append(["Event name", "Event count (COUNTIF)", "Unique users (manual SQL is preferred for exact distinct counts)"])
        event_names = sorted(raw_events["event_name"].dropna().unique().tolist()) if "event_name" in raw_events else []
        for event_name in event_names:
            row_number = formula_ws.max_row + 1
            formula_ws.cell(row_number, 1, event_name)
            formula_ws.cell(row_number, 2, f'=COUNTIF({event_name_range},A{row_number})')

        formula_ws.freeze_panes = "A2"
        formula_ws.auto_filter.ref = formula_ws.dimensions
        formula_ws.column_dimensions["A"].width = 38
        formula_ws.column_dimensions["B"].width = 70
        formula_ws.column_dimensions["C"].width = 72
        formula_ws.row_dimensions[1].height = 25
        for cell in formula_ws[1]:
            cell.fill = PatternFill("solid", fgColor="17324D")
            cell.font = Font(color="FFFFFF", bold=True)
        for row in formula_ws.iter_rows(min_row=2):
            for cell in row:
                cell.alignment = Alignment(vertical="top", wrap_text=True)

        workbook.calculation.fullCalcOnLoad = True
        workbook.calculation.forceFullCalc = True
        workbook.calculation.calcMode = "auto"
        for worksheet in workbook.worksheets:
            worksheet.freeze_panes = "A2"
            worksheet.auto_filter.ref = worksheet.dimensions
            worksheet.row_dimensions[1].height = 25
            for cell in worksheet[1]:
                cell.fill = PatternFill("solid", fgColor="17324D")
                cell.font = Font(color="FFFFFF", bold=True)
                cell.alignment = Alignment(vertical="center", wrap_text=True)
            for column_cells in worksheet.columns:
                max_length = max((len(str(cell.value)) if cell.value is not None else 0) for cell in column_cells)
                worksheet.column_dimensions[get_column_letter(column_cells[0].column)].width = min(max(max_length + 2, 13), 48)
            for row in worksheet.iter_rows(min_row=2):
                for cell in row:
                    cell.alignment = Alignment(vertical="top", wrap_text=True)
            if worksheet.title == "Executive Summary":
                worksheet.column_dimensions["A"].width = 38
                worksheet.column_dimensions["B"].width = 62
    return output.getvalue()
