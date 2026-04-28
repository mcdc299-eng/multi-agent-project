# Deployment Risk Audit (Slice 11)

This document captures key risks for VPS/Coolify-style deployment readiness work.

## Scope

- No deployment executed in this slice.
- No architecture rewrite.
- Single-user auth gate remains MVP-level, not enterprise-grade identity.

## Risk register

## 1) Misconfigured auth (High)

**Risk:** `EXECUTION_CONSOLE_AUTH_ENABLED=true` but missing username/hash/session secret can block access or expose unstable behavior.  
**Mitigation:** enforce env checklist; verify `/auth/status` on startup; keep emergency rollback path (`AUTH_ENABLED=false` in private maintenance window only).

## 2) Cookie security mismatch (High)

**Risk:** `EXECUTION_CONSOLE_COOKIE_SECURE=false` in HTTPS production weakens cookie transport guarantees.  
**Mitigation:** set `EXECUTION_CONSOLE_COOKIE_SECURE=true` when using HTTPS domain.

## 3) Over-broad CORS (High)

**Risk:** wildcard or broad origins can allow unwanted web origins to call API.  
**Mitigation:** explicit `EXECUTION_CONSOLE_CORS_ORIGINS` with exact domain(s); keep no wildcard.

## 4) Backend exposed directly (High)

**Risk:** exposing raw backend port publicly bypasses reverse-proxy hardening assumptions.  
**Mitigation:** route through HTTPS reverse proxy only; keep backend internal/exposed to proxy network.

## 5) SQLite durability/backup gaps (Medium)

**Risk:** single-file DB corruption or VM disk failure can lose run history.  
**Mitigation:** persistent volume + scheduled `.backup` snapshots + exported run artifacts.

## 6) No multi-user controls (Medium)

**Risk:** current auth is single-user; unsuitable for teams/compliance-heavy environments.  
**Mitigation:** keep scope explicit; plan future OAuth/reverse-proxy SSO slice when needed.

## 7) Real-provider accidental usage (Medium)

**Risk:** operator may enable real providers unintentionally.  
**Mitigation:** keep `ENABLE_REAL_PROVIDERS=false` by default; require explicit keys and Slice 6 confirmation policy.

## 8) Operational observability is minimal (Low/Medium)

**Risk:** difficult root-cause analysis under failures without log/metrics strategy.  
**Mitigation:** leverage platform logs now; schedule a future observability slice if deployment expands.

## Residual risk summary

With Slice 11 artifacts and Slice 10 auth enabled, deployment posture is improved for cautious MVP testing, but still not equivalent to enterprise production hardening.

## Recommended post-deploy validation

1. `GET /health` through domain proxy.
2. `GET /auth/status` confirms auth enabled.
3. Login/logout flow works via browser over HTTPS.
4. Protected endpoints return 401 before login.
5. SQLite backup command tested and restore procedure rehearsed.

