"""Authentication and Telegram WebApp security helpers."""
import hashlib
import hmac
import json
import time
from typing import Any, Optional
from urllib.parse import parse_qsl

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from core.config import settings

bearer = HTTPBearer(auto_error=False)


def verify_telegram_init_data(init_data: str, bot_token: str, max_age_seconds: int = 3600) -> Optional[dict[str, Any]]:
    """Verify Telegram Mini App initData, including auth_date and HMAC."""
    try:
        if not bot_token or not init_data or len(init_data) > 16_384:
            return None
        pairs = parse_qsl(init_data, keep_blank_values=True, strict_parsing=True)
        params: dict[str, str] = {}
        for key, value in pairs:
            if key in params:
                return None
            params[key] = value
        received_hash = params.pop("hash", None)
        if not received_hash or len(received_hash) != 64:
            return None
        auth_date = int(params.get("auth_date", "0"))
        now = int(time.time())
        if auth_date > now + 60 or now - auth_date > max_age_seconds:
            return None
        check_string = "\n".join(f"{key}={value}" for key, value in sorted(params.items()))
        secret = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
        expected = hmac.new(secret, check_string.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, received_hash):
            return None
        if "user" in params:
            params["user"] = json.loads(params["user"])
            user_id = params["user"].get("id") if isinstance(params["user"], dict) else None
            if not isinstance(user_id, int) or isinstance(user_id, bool) or not 0 < user_id < 2**63:
                return None
        return params
    except (ValueError, TypeError, KeyError, json.JSONDecodeError):
        return None
    except Exception:
        return None


def create_session_token(user_id: str, role: str, specialist_id: Optional[str] = None) -> str:
    from jose import jwt
    now = int(time.time())
    payload = {
        "sub": str(user_id), "role": role, "sid": specialist_id,
        "iat": now, "exp": now + 3600, "iss": "booking-platform",
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256")


def decode_session_token(token: str) -> Optional[dict[str, Any]]:
    try:
        from jose import jwt
        return jwt.decode(token, settings.jwt_secret, algorithms=["HS256"], issuer="booking-platform")
    except Exception:
        return None


async def require_session(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)) -> dict[str, Any]:
    if not credentials or credentials.scheme.lower() != "bearer":
        raise HTTPException(status_code=401, detail="Authentication required", headers={"WWW-Authenticate": "Bearer"})
    claims = decode_session_token(credentials.credentials)
    if not claims or not claims.get("sub") or claims.get("role") not in {"customer", "specialist", "admin"}:
        raise HTTPException(status_code=401, detail="Invalid or expired session", headers={"WWW-Authenticate": "Bearer"})
    return claims


def require_role(*roles: str):
    async def dependency(claims: dict[str, Any] = Depends(require_session)) -> dict[str, Any]:
        if claims.get("role") not in roles:
            raise HTTPException(status_code=403, detail="Insufficient permissions")
        return claims
    return dependency
