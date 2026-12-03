from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import bark_notifier


class FakeResponse:
    def __init__(self, ok=True, status_code=200, json_data=None, text="", json_error=False):
        self.ok = ok
        self.status_code = status_code
        self._json_data = json_data
        self.text = text
        self._json_error = json_error

    def json(self):
        if self._json_error:
            raise ValueError("invalid json")
        return self._json_data


class BarkNotifierTests(unittest.TestCase):
    def test_load_config_validates_missing_vars(self):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(RuntimeError) as ctx:
                bark_notifier.load_config()
            self.assertIn("DEEPSEEK_API_KEY", str(ctx.exception))
            self.assertIn("BARK_URL", str(ctx.exception))

    def test_load_config_strips_whitespace(self):
        with patch.dict(
            os.environ,
            {"DEEPSEEK_API_KEY": " sk-123 ", "BARK_URL": " https://api.day.app/abc/ \n"},
            clear=True,
        ):
            key, url = bark_notifier.load_config()
            self.assertEqual(key, "sk-123")
            self.assertEqual(url, "https://api.day.app/abc/")

    def test_get_balance_handles_non_json_http_error(self):
        session = MagicMock()
        session.get.return_value = FakeResponse(
            ok=False, status_code=502, text="<html>Bad Gateway</html>", json_error=True
        )
        with self.assertRaises(RuntimeError) as ctx:
            bark_notifier.get_balance("sk-test", session=session)
        self.assertIn("HTTP 502", str(ctx.exception))

    def test_get_balance_handles_none_balance_infos(self):
        session = MagicMock()
        session.get.return_value = FakeResponse(ok=True, json_data={"balance_infos": None})
        self.assertEqual(bark_notifier.get_balance("sk-test", session=session), [])

    def test_format_notification_single_and_multi_currency(self):
        fixed_now = datetime(2026, 12, 2, 10, 7, tzinfo=timezone(timedelta(hours=8)))
        title, body = bark_notifier.format_notification(
            [{"currency": "CNY", "total": 12.3456, "granted": 2.5, "topped_up": 9.8456}],
            now=fixed_now,
        )
        self.assertEqual(title, "DeepSeek 余额 ¥12.35")
        self.assertIn("12/02 10:07", body)
        self.assertIn("CNY 12.3456 (赠送 2.50)", body)

        multi_title, _ = bark_notifier.format_notification(
            [
                {"currency": "CNY", "total": 10.0, "granted": 0.0, "topped_up": 10.0},
                {"currency": "USD", "total": 3.5, "granted": 0.0, "topped_up": 3.5},
            ],
            now=fixed_now,
        )
        self.assertEqual(multi_title, "DeepSeek 余额 CNY ¥10.00 / USD $3.50")

    def test_format_notification_empty_balances(self):
        fixed_now = datetime(2026, 12, 2, 10, 7, tzinfo=timezone(timedelta(hours=8)))
        title, body = bark_notifier.format_notification([], now=fixed_now)
        self.assertEqual(title, "DeepSeek 余额无数据")
        self.assertIn("12/02 10:07", body)
        self.assertIn("未返回余额信息", body)

    def test_send_bark_returns_response_ok_status(self):
        session = MagicMock()
        session.post.return_value = FakeResponse(ok=True)
        self.assertTrue(bark_notifier.send_bark("T", "B", "https://api.day.app/k/", session=session))

        session.post.return_value = FakeResponse(ok=False, status_code=500)
        self.assertFalse(bark_notifier.send_bark("T", "B", "https://api.day.app/k/", session=session))

    def test_main_sends_alert_and_returns_nonzero_on_failure(self):
        session = MagicMock()
        session.get.return_value = FakeResponse(
            ok=False, status_code=401, json_data={"error": {"message": "invalid key"}}
        )
        session.post.return_value = FakeResponse(ok=True)
        session.__enter__.return_value = session
        session.__exit__.return_value = False

        with patch.dict(
            os.environ,
            {"DEEPSEEK_API_KEY": "sk-bad", "BARK_URL": "https://api.day.app/k/"},
            clear=True,
        ), patch.object(bark_notifier, "create_session", return_value=session):
            code = bark_notifier.main()

        self.assertEqual(code, 1)
        session.post.assert_called_once()
        payload = session.post.call_args.kwargs["json"]
        self.assertIn("查询失败", payload["title"])
        self.assertIn("invalid key", payload["body"])

    def test_main_returns_zero_on_success(self):
        session = MagicMock()
        session.get.return_value = FakeResponse(
            ok=True,
            json_data={
                "balance_infos": [
                    {
                        "currency": "CNY",
                        "total_balance": "42.50",
                        "granted_balance": "0",
                        "topped_up_balance": "42.50",
                    }
                ]
            },
        )
        session.post.return_value = FakeResponse(ok=True)
        session.__enter__.return_value = session
        session.__exit__.return_value = False

        with patch.dict(
            os.environ,
            {"DEEPSEEK_API_KEY": "sk-good", "BARK_URL": "https://api.day.app/k/"},
            clear=True,
        ), patch.object(bark_notifier, "create_session", return_value=session):
            code = bark_notifier.main()

        self.assertEqual(code, 0)
        session.post.assert_called_once()


if __name__ == "__main__":
    unittest.main()
