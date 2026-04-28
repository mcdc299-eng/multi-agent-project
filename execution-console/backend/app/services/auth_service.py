from __future__ import annotations

from fastapi import HTTPException, Request
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from passlib.context import CryptContext

from app.config import Settings, get_settings
from app.models import AuthStatusResponse

pwd_context = CryptContext(schemes=["pbkdf2_sha256", "bcrypt"], deprecated="auto")


def verify_password(password: str, password_hash: str) -> bool:
    return pwd_context.verify(password, password_hash)


def _serializer(settings: Settings) -> URLSafeTimedSerializer:
    secret = settings.session_secret or ""
    return URLSafeTimedSerializer(secret_key=secret, salt="execution-console-session")


def auth_config_error(settings: Settings) -> str | None:
    if not settings.auth_enabled:
        return None
    missing: list[str] = []
    if not settings.auth_username:
        missing.append("EXECUTION_CONSOLE_AUTH_USERNAME")
    if not settings.auth_password_hash:
        missing.append("EXECUTION_CONSOLE_AUTH_PASSWORD_HASH")
    if not settings.session_secret:
        missing.append("EXECUTION_CONSOLE_SESSION_SECRET")
    if missing:
        return "Auth is enabled but missing required config: " + ", ".join(missing)
    return None


def create_session_token(username: str) -> str:
    settings = get_settings()
    return _serializer(settings).dumps({"u": username})


def verify_session_token(token: str) -> str:
    settings = get_settings()
    try:
        payload = _serializer(settings).loads(token, max_age=max(1, settings.session_ttl_hours) * 3600)
    except SignatureExpired as exc:
        raise HTTPException(status_code=401, detail="Session expired") from exc
    except BadSignature as exc:
        raise HTTPException(status_code=401, detail="Invalid session token") from exc
    username = payload.get("u")
    if not isinstance(username, str) or not username:
        raise HTTPException(status_code=401, detail="Invalid session payload")
    return username


def get_authenticated_username_from_request(request: Request) -> str | None:
    settings = get_settings()
    if not settings.auth_enabled:
        return settings.auth_username
    token = request.cookies.get(settings.session_cookie_name)
    if not token:
        return None
    try:
        return verify_session_token(token)
    except HTTPException:
        return None


def require_auth(request: Request) -> str:
    settings = get_settings()
    if not settings.auth_enabled:
        return settings.auth_username or "local-dev"
    err = auth_config_error(settings)
    if err:
        raise HTTPException(status_code=500, detail=err)
    username = get_authenticated_username_from_request(request)
    if not username:
        raise HTTPException(status_code=401, detail="Authentication required")
    return username


def get_auth_status(request: Request) -> AuthStatusResponse:
    settings = get_settings()
    err = auth_config_error(settings)
    if not settings.auth_enabled:
        return AuthStatusResponse(
            auth_enabled=False,
            authenticated=True,
            username=settings.auth_username,
            mode="disabled",
            misconfigured=False,
        )
    username = get_authenticated_username_from_request(request)
    return AuthStatusResponse(
        auth_enabled=True,
        authenticated=bool(username) and not err,
        username=username,
        mode="enabled",
        misconfigured=bool(err),
        config_error=err,
    )

