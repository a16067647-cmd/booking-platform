"""Security regression tests for Telegram Mini App initData validation."""
import hashlib
import hmac
import json
import time
from urllib.parse import urlencode

from core.security import verify_telegram_init_data

TOKEN = "123456:TEST_TOKEN_FOR_UNIT_TESTS_ONLY"


def signed_init_data(auth_date=None, user_id=123456):
    values = {
        "auth_date": str(int(auth_date if auth_date is not None else time.time())),
        "query_id": "AAE-test-query",
        "user": json.dumps({"id": user_id, "first_name": "Test"}, separators=(",", ":")),
    }
    check_string = "\n".join(f"{k}={v}" for k, v in sorted(values.items()))
    secret = hmac.new(b"WebAppData", TOKEN.encode(), hashlib.sha256).digest()
    values["hash"] = hmac.new(secret, check_string.encode(), hashlib.sha256).hexdigest()
    return urlencode(values)


def test_valid_init_data_returns_user():
    result = verify_telegram_init_data(signed_init_data(), TOKEN)
    assert result is not None
    assert result["user"]["id"] == 123456


def test_tampered_init_data_is_rejected():
    data = signed_init_data().replace("Test", "Attacker")
    assert verify_telegram_init_data(data, TOKEN) is None


def test_expired_init_data_is_rejected():
    data = signed_init_data(auth_date=time.time() - 7200)
    assert verify_telegram_init_data(data, TOKEN, max_age_seconds=3600) is None


def test_duplicate_query_parameter_is_rejected():
    data = signed_init_data() + "&auth_date=1"
    assert verify_telegram_init_data(data, TOKEN) is None


def test_future_auth_date_is_rejected():
    data = signed_init_data(auth_date=time.time() + 300)
    assert verify_telegram_init_data(data, TOKEN) is None


def test_missing_bot_token_rejects_init_data():
    assert verify_telegram_init_data(signed_init_data(), "") is None
