"""External APIs are replaced with fakes so tests never need the internet."""
import os
import unittest
from unittest.mock import MagicMock, patch

import requests

from exceptions import ChartServiceError, NoticeServiceError
from services import email_notice, quickchart


def fake_response(status=200, content=b"\x89PNG", content_type="image/png"):
    res = MagicMock()
    res.status_code = status
    res.content = content
    res.headers = {"Content-Type": content_type}
    if status >= 400:
        res.raise_for_status.side_effect = requests.HTTPError(f"{status}")
    return res


class TestQuickChart(unittest.TestCase):
    def setUp(self):
        quickchart.clear_cache()
        self.config = quickchart.distribution_config({"1.00": 2, "5.00": 1}, "Test")

    @patch("services.quickchart.requests.post")
    def test_success_and_cache(self, post):
        post.return_value = fake_response()
        self.assertEqual(quickchart.get_chart_png(self.config), b"\x89PNG")
        quickchart.get_chart_png(self.config)
        self.assertEqual(post.call_count, 1)  # second call came from the cache
        self.assertEqual(post.call_args.kwargs["timeout"], quickchart.TIMEOUT_SECONDS)

    @patch("services.quickchart.requests.post", side_effect=requests.Timeout("slow"))
    def test_timeout_raises_friendly_error(self, _post):
        with self.assertRaises(ChartServiceError):
            quickchart.get_chart_png(self.config)

    @patch("services.quickchart.requests.post")
    def test_non_200_and_non_image(self, post):
        post.return_value = fake_response(status=500)
        with self.assertRaises(ChartServiceError):
            quickchart.get_chart_png(self.config)
        post.return_value = fake_response(content=b"oops", content_type="text/html")
        with self.assertRaises(ChartServiceError):
            quickchart.get_chart_png(self.config)

    def test_config_marks_failing_bar(self):
        colors = self.config["data"]["datasets"][0]["backgroundColor"]
        self.assertEqual(colors[-1], "#b42318")


class TestEmailNotice(unittest.TestCase):
    grade = {"initial": 88.5, "transmuted": 1.75, "remarks": "PASSED"}

    def test_build_message(self):
        subject, body = email_notice.build_message("Ana", "ELEC 4", self.grade, "https://x.ph/")
        self.assertIn("ELEC 4", subject)
        self.assertIn("1.75", body)
        self.assertIn("https://x.ph/student", body)

    @patch.dict(os.environ, {}, clear=False)
    def test_simulated_when_not_configured(self):
        os.environ.pop("BREVO_API_KEY", None)
        self.assertEqual(email_notice.send_notice("a@x.ph", "Ana", "s", "t"), "simulated")

    def test_missing_email_raises(self):
        with self.assertRaises(NoticeServiceError):
            email_notice.send_notice(None, "Ana", "s", "t")

    @patch.dict(os.environ, {"BREVO_API_KEY": "test-key", "MAIL_SENDER": "me@x.ph"})
    @patch("services.email_notice.requests.post")
    def test_sent_with_key(self, post):
        post.return_value = fake_response(status=201, content=b"{}", content_type="application/json")
        self.assertEqual(email_notice.send_notice("a@x.ph", "Ana", "s", "t"), "sent")
        self.assertEqual(post.call_args.kwargs["headers"]["api-key"], "test-key")

    @patch.dict(os.environ, {"BREVO_API_KEY": "test-key", "MAIL_SENDER": "me@x.ph"})
    @patch("services.email_notice.requests.post", side_effect=requests.ConnectionError("down"))
    def test_failure_path(self, _post):
        with self.assertRaises(NoticeServiceError):
            email_notice.send_notice("a@x.ph", "Ana", "s", "t")


if __name__ == "__main__":
    unittest.main()
