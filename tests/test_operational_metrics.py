"""Tests for scoped GitHub Actions operational metrics."""
from __future__ import annotations

import unittest

from scripts.collect_operational_metrics import summarize


class OperationalMetricsTests(unittest.TestCase):
    def test_rolling_windows_separate_recent_runs_from_older_failures(self):
        generated_at = "2026-12-25T12:00:00Z"
        records = [
            {
                "run_id": 1, "status": "completed", "conclusion": "success",
                "created_at": "2026-12-24T12:00:00Z", "head_branch": "main",
                "event": "push", "duration_seconds": 10, "workflow_name": "CI",
                "html_url": "https://example.test/1", "updated_at": "2026-12-24T12:00:10Z",
            },
            {
                "run_id": 2, "status": "completed", "conclusion": "failure",
                "created_at": "2026-12-23T12:00:00Z", "head_branch": "feature",
                "event": "pull_request", "duration_seconds": 20, "workflow_name": "CI",
                "html_url": "https://example.test/2", "updated_at": "2026-12-23T12:00:20Z",
            },
            {
                "run_id": 3, "status": "completed", "conclusion": "failure",
                "created_at": "2026-12-10T12:00:00Z", "head_branch": "main",
                "event": "schedule", "duration_seconds": 30, "workflow_name": "Nightly",
                "html_url": "https://example.test/3", "updated_at": "2026-12-10T12:00:30Z",
            },
        ]

        result = summarize(records, generated_at)

        self.assertEqual(result["windowed_success_rates"]["7d"]["observed_run_count"], 2)
        self.assertEqual(result["windowed_success_rates"]["7d"]["success_rate_percent"], 50.0)
        self.assertEqual(result["windowed_success_rates"]["30d"]["observed_run_count"], 3)
        self.assertAlmostEqual(result["windowed_success_rates"]["30d"]["success_rate_percent"], 33.33)
        self.assertEqual(result["branch_breakdown"]["main"]["completed_run_count"], 2)
        self.assertEqual(result["branch_breakdown"]["main"]["success_rate_percent"], 50.0)
        self.assertEqual(result["branch_breakdown"]["non_main"]["success_rate_percent"], 0.0)
        self.assertEqual(result["event_breakdown"]["pull_request"]["failed_run_count"], 1)

    def test_reports_unavailable_rates_when_no_runs_are_completed(self):
        result = summarize(
            [{
                "status": "in_progress", "conclusion": None, "created_at": "2026-12-25T11:00:00Z",
                "head_branch": "main", "event": "push",
            }],
            "2026-12-25T12:00:00Z",
        )
        self.assertIsNone(result["windowed_success_rates"]["7d"]["success_rate_percent"])
        self.assertEqual(result["windowed_success_rates"]["7d"]["completed_run_count"], 0)

    def test_exposes_that_global_rate_is_only_a_bounded_observed_sample(self):
        result = summarize([], "2026-12-25T12:00:00Z")
        self.assertIn("up to 500", result["sample_scope"])
        self.assertIsNone(result["success_rate_percent"])


if __name__ == "__main__":
    unittest.main()
