from __future__ import annotations

import argparse
import sys

import httpx


def _ok(name: str, cond: bool, detail: str = "") -> bool:
    if cond:
        print(f"PASS: {name}")
        return True
    suffix = f" ({detail})" if detail else ""
    print(f"FAIL: {name}{suffix}")
    return False


def main() -> int:
    p = argparse.ArgumentParser(description="Deployment smoke checks against a running backend.")
    p.add_argument("--base-url", default="http://127.0.0.1:8000", help="Backend base URL")
    p.add_argument("--username", default="", help="Auth username (optional)")
    p.add_argument("--password", default="", help="Auth password (optional)")
    args = p.parse_args()

    base = args.base_url.rstrip("/")
    ok = True
    with httpx.Client(base_url=base, follow_redirects=True, timeout=10.0) as client:
        h = client.get("/health")
        ok &= _ok("GET /health", h.status_code == 200, f"status={h.status_code}")

        status = client.get("/auth/status")
        body = status.json() if status.status_code == 200 else {}
        ok &= _ok("GET /auth/status", status.status_code == 200, f"status={status.status_code}")

        if body.get("auth_enabled"):
            before = client.get("/runs")
            ok &= _ok("Protected route denied pre-login", before.status_code == 401, f"status={before.status_code}")
            if args.username and args.password:
                login = client.post("/auth/login", json={"username": args.username, "password": args.password})
                ok &= _ok("POST /auth/login", login.status_code == 200, f"status={login.status_code}")
                after = client.get("/runs")
                ok &= _ok("Protected route allowed post-login", after.status_code == 200, f"status={after.status_code}")
                logout = client.post("/auth/logout", json={})
                ok &= _ok("POST /auth/logout", logout.status_code == 200, f"status={logout.status_code}")
            else:
                print("WARN: auth enabled but --username/--password not provided; skipping login/logout checks.")
        else:
            runs = client.get("/runs")
            ok &= _ok("Protected route available when auth disabled", runs.status_code == 200, f"status={runs.status_code}")

    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())

