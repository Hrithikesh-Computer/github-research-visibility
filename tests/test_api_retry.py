import importlib.util
import io
from pathlib import Path
import unittest
from unittest.mock import patch
import urllib.error

MODULE = Path(__file__).parents[1] / "scripts" / "generate_visibility_report.py"
SPEC = importlib.util.spec_from_file_location("visibility_source_retry", MODULE)
SOURCE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(SOURCE)


class FakeResponse:
    def __init__(self, body):
        self.body = body

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        return False

    def read(self):
        return self.body


class GitHubApiRetryTests(unittest.TestCase):
    def test_transport_error_is_retried_then_succeeds(self):
        with (
            patch.object(
                SOURCE.urllib.request,
                "urlopen",
                side_effect=[
                    urllib.error.URLError("temporary network failure"),
                    FakeResponse(b'{"ok": true}'),
                ],
            ) as urlopen,
            patch.object(SOURCE.time, "sleep") as sleep,
        ):
            result = SOURCE.request("/test", SOURCE.BASE_HEADERS)
        self.assertEqual(result, {"ok": True})
        self.assertEqual(urlopen.call_count, 2)
        sleep.assert_called_once_with(1.0)

    def test_transient_http_error_is_retried(self):
        transient = urllib.error.HTTPError(
            "https://api.github.com/test", 503, "Service Unavailable",
            {"Retry-After": "0"}, io.BytesIO(b"try again")
        )
        with (
            patch.object(
                SOURCE.urllib.request,
                "urlopen",
                side_effect=[transient, FakeResponse(b'{"recovered": true}')],
            ) as urlopen,
            patch.object(SOURCE.time, "sleep") as sleep,
        ):
            result = SOURCE.request("/test", SOURCE.BASE_HEADERS)
        self.assertEqual(result, {"recovered": True})
        self.assertEqual(urlopen.call_count, 2)
        sleep.assert_called_once_with(0.0)

    def test_not_found_is_not_retried(self):
        missing = urllib.error.HTTPError(
            "https://api.github.com/missing", 404, "Not Found", {},
            io.BytesIO(b"not found")
        )
        with patch.object(SOURCE.urllib.request, "urlopen", side_effect=missing) as urlopen:
            result = SOURCE.request("/missing", SOURCE.BASE_HEADERS)
        self.assertIsNone(result)
        urlopen.assert_called_once()

    def test_retry_delay_is_bounded(self):
        self.assertEqual(SOURCE._retry_delay({"Retry-After": "120"}, 0), 60.0)
        self.assertEqual(SOURCE._retry_delay({}, 0), 1.0)
        self.assertEqual(SOURCE._retry_delay({}, 5), 8.0)

    def test_post_transport_error_is_not_retried(self):
        with patch.object(
            SOURCE.urllib.request,
            "urlopen",
            side_effect=urllib.error.URLError("connection lost"),
        ) as urlopen:
            with self.assertRaisesRegex(RuntimeError, "after 4 attempts"):
                SOURCE.request("/issues", SOURCE.BASE_HEADERS, method="POST", payload={"title": "test"})
        urlopen.assert_called_once()


if __name__ == "__main__":
    unittest.main()
