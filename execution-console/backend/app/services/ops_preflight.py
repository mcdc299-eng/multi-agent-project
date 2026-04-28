from __future__ import annotations

from app.config import get_settings
from app.services.auth_service import auth_config_error


def run_ops_preflight() -> tuple[bool, dict[str, bool], list[str], list[str]]:
    s = get_settings()
    checks: dict[str, bool] = {
        "auth_enabled": s.auth_enabled,
        "auth_config_valid": auth_config_error(s) is None,
        "cookie_secure_for_https": s.cookie_secure,
        "explicit_cors_origins": len(s.cors_origins) > 0 and "*" not in s.cors_origins,
        "db_path_configured": True,
    }
    warnings: list[str] = []
    recommendations: list[str] = []

    if not s.auth_enabled:
        warnings.append("Auth is disabled; enable before public domain exposure.")
        recommendations.append("Set EXECUTION_CONSOLE_AUTH_ENABLED=true and configure auth env values.")
    if auth_config_error(s):
        warnings.append(auth_config_error(s) or "Auth config error.")
        recommendations.append("Set username/password hash/session secret for auth gate.")
    if not s.cookie_secure:
        warnings.append("Cookie secure=false; set true for HTTPS deployment.")
        recommendations.append("Set EXECUTION_CONSOLE_COOKIE_SECURE=true behind HTTPS reverse proxy.")
    if "*" in s.cors_origins:
        warnings.append("CORS wildcard detected; use exact frontend origins.")
        recommendations.append("Set EXECUTION_CONSOLE_CORS_ORIGINS to explicit trusted domains.")
    if s.backend_host == "0.0.0.0" and not s.auth_enabled:
        warnings.append("Backend binds all interfaces while auth disabled.")
        recommendations.append("Keep bind private or enable auth before external reachability.")

    ready = (
        checks["auth_enabled"]
        and checks["auth_config_valid"]
        and checks["cookie_secure_for_https"]
        and checks["explicit_cors_origins"]
    )
    if ready:
        recommendations.append("Run smoke script and backup drill before first VPS trial.")
    return ready, checks, warnings, recommendations

