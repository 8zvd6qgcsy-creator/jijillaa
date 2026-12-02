#!/usr/bin/env python3
"""
DeepSeek Token Monitor -> Bark 推送 (GitHub Actions 版)
每小时自动运行，不依赖本地电脑在线
"""

from datetime import datetime, timedelta, timezone
import os
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

DEEPSEEK_BALANCE_URL = "https://api.deepseek.com/user/balance"
BARK_ICON_URL = "https://cdn.deepseek.com/logo.png"
CURRENCY_SYMBOLS = {"CNY": "¥", "USD": "$"}


def _beijing_tz():
    try:
        return ZoneInfo("Asia/Shanghai")
    except ZoneInfoNotFoundError:
        return timezone(timedelta(hours=8))


def load_config():
    """Load and validate required runtime environment variables."""
    api_key = os.environ.get("DEEPSEEK_API_KEY", "").strip()
    bark_url = os.environ.get("BARK_URL", "").strip()
    missing = []
    if not api_key:
        missing.append("DEEPSEEK_API_KEY")
    if not bark_url:
        missing.append("BARK_URL")
    if missing:
        raise RuntimeError(f"Missing required environment variable(s): {', '.join(missing)}")
    return api_key, bark_url


def create_session():
    """Create a requests.Session configured with bounded GET retries."""
    import requests
    from requests.adapters import HTTPAdapter
    from urllib3.util.retry import Retry

    session = requests.Session()
    retry = Retry(
        total=2,
        backoff_factor=1,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=frozenset(["GET"]),
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    return session


def get_balance(api_key, session=None):
    """Query DeepSeek account balance and return normalized currency entries."""
    owns_session = session is None
    client = session or create_session()
    try:
        resp = client.get(
            DEEPSEEK_BALANCE_URL,
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=15,
        )
    finally:
        if owns_session:
            client.close()

    try:
        data = resp.json()
    except ValueError:
        data = None

    if not resp.ok:
        msg = None
        if isinstance(data, dict):
            err = data.get("error")
            if isinstance(err, dict):
                msg = err.get("message")
        if not msg:
            snippet = (resp.text or "").strip()[:200]
            msg = f"HTTP {resp.status_code}" + (f": {snippet}" if snippet else "")
        raise RuntimeError(msg)

    if not isinstance(data, dict):
        raise RuntimeError("DeepSeek API returned unexpected non-object JSON")

    infos = data.get("balance_infos") or []
    return [
        {
            "currency": b.get("currency") or "?",
            "total": float(b.get("total_balance") or 0),
            "granted": float(b.get("granted_balance") or 0),
            "topped_up": float(b.get("topped_up_balance") or 0),
        }
        for b in infos
    ]


def format_notification(balances, now=None):
    """Format Bark notification title and body using Beijing time."""
    current = now or datetime.now(_beijing_tz())
    now_str = current.strftime("%m/%d %H:%M")

    if not balances:
        return "DeepSeek 余额无数据", f"{now_str}  |  未返回余额信息"

    totals_by_currency = {}
    for entry in balances:
        cur = entry["currency"]
        totals_by_currency[cur] = totals_by_currency.get(cur, 0.0) + entry["total"]

    if len(totals_by_currency) == 1:
        cur, amount = next(iter(totals_by_currency.items()))
        sym = CURRENCY_SYMBOLS.get(cur, f"{cur} ")
        title = f"DeepSeek 余额 {sym}{amount:.2f}"
    else:
        parts = [
            f"{cur} {CURRENCY_SYMBOLS.get(cur, '')}{amount:.2f}"
            for cur, amount in totals_by_currency.items()
        ]
        title = "DeepSeek 余额 " + " / ".join(parts)

    body = now_str
    for entry in balances:
        body += f"  |  {entry['currency']} {entry['total']:.4f}"
        if entry.get("granted"):
            body += f" (赠送 {entry['granted']:.2f})"
    return title, body


def send_bark(title, body, bark_url, session=None):
    """Push a notification via Bark and return True when HTTP status is 2xx."""
    payload = {
        "title": title,
        "body": body,
        "sound": "birdsong",
        "group": "DeepSeek",
        "icon": BARK_ICON_URL,
    }
    owns_session = session is None
    client = session or create_session()
    try:
        resp = client.post(bark_url, json=payload, timeout=10)
        return resp.ok
    finally:
        if owns_session:
            client.close()


def main():
    bark_url = os.environ.get("BARK_URL", "").strip()
    try:
        api_key, bark_url = load_config()
        with create_session() as session:
            balances = get_balance(api_key, session=session)
            title, body = format_notification(balances)
            ok = send_bark(title, body, bark_url, session=session)
        status = "✅" if ok else "⚠️ 推送失败:"
        print(f"{status} {title}")
        return 0 if ok else 1
    except Exception as exc:
        print(f"❌ {exc}", file=sys.stderr)
        if bark_url:
            try:
                send_bark("DeepSeek ⚠️ 查询失败", str(exc)[:300], bark_url)
            except Exception as bark_exc:
                print(f"❌ Bark 告警发送失败: {bark_exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
