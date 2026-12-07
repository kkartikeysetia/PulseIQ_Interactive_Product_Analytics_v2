import tempfile
import unittest
from pathlib import Path

from src.analytics import (
    experiment_analysis,
    funnel_metrics,
    overview_metrics,
    quality_checks,
    retention_cohorts,
)
from src.database import (
    load_benchmarks,
    load_events,
    load_users,
    run_readonly_query,
    seed_database,
    create_sandbox_user,
    record_product_event,
    add_benchmark,
)
from src.reporting import create_excel_report


class PulseIQCoreTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp_dir = tempfile.TemporaryDirectory()
        cls.db_path = Path(cls.temp_dir.name) / "test_pulseiq.db"
        cls.counts = seed_database(force=True, n_users=180, db_path=cls.db_path)
        cls.events = load_events(cls.db_path)
        cls.users = load_users(cls.db_path)
        cls.benchmarks = load_benchmarks(cls.db_path)

    @classmethod
    def tearDownClass(cls):
        cls.temp_dir.cleanup()

    def test_seed_creates_users_and_events(self):
        self.assertEqual(self.counts["users"], 180)
        self.assertGreater(self.counts["events"], 500)
        self.assertEqual(self.users.user_id.nunique(), 180)

    def test_funnel_is_monotonic(self):
        funnel = funnel_metrics(self.events)
        counts = funnel.users.tolist()
        self.assertTrue(all(left >= right for left, right in zip(counts, counts[1:])))

    def test_overview_activation_is_a_rate(self):
        metrics = overview_metrics(self.events)
        self.assertEqual(metrics["total_users"], 180)
        self.assertGreaterEqual(metrics["activation_rate"], 0)
        self.assertLessEqual(metrics["activation_rate"], 1)

    def test_cohort_week_zero_is_full_cohort(self):
        matrix = retention_cohorts(self.users, self.events)
        self.assertFalse(matrix.empty)
        self.assertTrue((matrix.iloc[:, 0].dropna() == 1.0).all())

    def test_experiment_output_has_two_variants(self):
        start = self.users.signup_date.min().date()
        end = self.users.signup_date.max().date()
        summary, result = experiment_analysis(self.users, self.events, start, end)
        self.assertTrue(result["available"])
        self.assertEqual(set(summary.experiment_variant), {"A", "B"})
        self.assertGreaterEqual(result["p_value"], 0)
        self.assertLessEqual(result["p_value"], 1)

    def test_quality_checks_are_clean(self):
        quality = quality_checks(self.events, self.users)
        self.assertTrue((quality.status == "PASS").all(), quality.to_string())

    def test_sql_workspace_is_read_only(self):
        result = run_readonly_query("SELECT COUNT(*) AS n FROM events", self.db_path)
        self.assertEqual(int(result.iloc[0]["n"]), self.counts["events"])
        with self.assertRaises(Exception):
            run_readonly_query("DELETE FROM events", self.db_path)

    def test_interactive_sandbox_writes_new_user_and_events(self):
        sandbox_db = Path(self.temp_dir.name) / "sandbox_flow.db"
        seed_database(force=True, n_users=10, db_path=sandbox_db)
        user_id, session_id = create_sandbox_user(
            country="India", plan="Pro", acquisition_channel="Direct",
            persona="Analyst", device="Web desktop", experiment_variant="B",
            db_path=sandbox_db,
        )
        record_product_event(
            user_id, session_id, "onboarding_completed", duration_ms=12_000,
            properties={"origin": "automated_test"}, db_path=sandbox_db,
        )
        record_product_event(
            user_id, session_id, "document_uploaded", duration_ms=1_000,
            properties={"file_type": "pdf"}, db_path=sandbox_db,
        )
        record_product_event(
            user_id, session_id, "query_submitted", duration_ms=150,
            properties={"query_length": 34}, db_path=sandbox_db,
        )
        record_product_event(
            user_id, session_id, "answer_generated", duration_ms=1_600,
            success=True, db_path=sandbox_db,
        )
        record_product_event(
            user_id, session_id, "citation_clicked", duration_ms=250, db_path=sandbox_db,
        )
        inserted_user = load_users(sandbox_db).loc[lambda df: df.user_id.eq(user_id)]
        all_inserted_events = load_events(sandbox_db)
        inserted_events = all_inserted_events.loc[lambda df: df.user_id.eq(user_id)]
        self.assertEqual(len(inserted_user), 1)
        self.assertEqual(set(inserted_events.event_name), {
            "user_signed_up", "onboarding_completed", "document_uploaded",
            "query_submitted", "answer_generated", "citation_clicked"
        })
        from src.analytics import funnel_metrics
        funnel = funnel_metrics(inserted_events)
        self.assertEqual(int(funnel.iloc[-1]["users"]), 1)
        sql_check = run_readonly_query(
            f"SELECT COUNT(*) AS n FROM events WHERE user_id = '{user_id}'", sandbox_db
        )
        self.assertEqual(int(sql_check.iloc[0]["n"]), 6)

    def test_benchmark_observation_is_user_entered_and_persisted(self):
        benchmark_db = Path(self.temp_dir.name) / "benchmark_test.db"
        seed_database(force=True, n_users=5, db_path=benchmark_db)
        self.assertTrue(load_benchmarks(benchmark_db).empty)
        add_benchmark(
            "Product Example", "AI document Q&A", "Source transparency", 4,
            "Tested document upload and citation opening; source labels were visible.",
            "https://example.com/product-help", "Test Analyst", db_path=benchmark_db,
        )
        rows = load_benchmarks(benchmark_db)
        self.assertEqual(len(rows), 1)
        self.assertEqual(int(rows.iloc[0]["is_demo"]), 0)
        self.assertEqual(rows.iloc[0]["reviewer"], "Test Analyst")

    def test_event_tracker_rejects_invalid_event_and_feedback(self):
        sandbox_db = Path(self.temp_dir.name) / "sandbox_validation.db"
        seed_database(force=True, n_users=5, db_path=sandbox_db)
        user_id, session_id = create_sandbox_user(db_path=sandbox_db)
        with self.assertRaises(ValueError):
            record_product_event(user_id, session_id, "made_up_event", db_path=sandbox_db)
        with self.assertRaises(ValueError):
            record_product_event(
                user_id, session_id, "feedback_submitted", feedback_score=8, db_path=sandbox_db
            )
        with self.assertRaises(ValueError):
            record_product_event(
                user_id, session_id, "answer_generated", duration_ms=-10, db_path=sandbox_db
            )

    def test_excel_export_is_created(self):
        metrics = overview_metrics(self.events)
        funnel = funnel_metrics(self.events)
        retention = retention_cohorts(self.users, self.events)
        summary, _ = experiment_analysis(
            self.users,
            self.events,
            self.users.signup_date.min().date(),
            self.users.signup_date.max().date(),
        )
        from src.analytics import feature_metrics
        features = feature_metrics(self.events)
        quality = quality_checks(self.events, self.users)
        content = create_excel_report(
            metrics, funnel, features, summary, retention, self.benchmarks,
            quality, "start", "end", self.events, self.users
        )
        self.assertTrue(content.startswith(b"PK"))
        self.assertGreater(len(content), 2_000)
        from io import BytesIO
        from openpyxl import load_workbook
        workbook = load_workbook(BytesIO(content), data_only=False)
        self.assertIn("Raw Events", workbook.sheetnames)
        self.assertIn("KPI Formula Lab", workbook.sheetnames)
        formula_values = [cell.value for row in workbook["KPI Formula Lab"].iter_rows() for cell in row]
        self.assertTrue(any(isinstance(value, str) and value.startswith("=COUNTIF(") for value in formula_values))
        self.assertTrue(any(isinstance(value, str) and "XLOOKUP" in value for value in formula_values))


if __name__ == "__main__":
    unittest.main()
