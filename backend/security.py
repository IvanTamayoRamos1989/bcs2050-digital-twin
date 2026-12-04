"""API Security Headers, Sliding-Window Rate Limiter, and Optional Planner RBAC Middleware."""

from __future__ import annotations

import hmac
import html
import re
import threading
import time
from collections import defaultdict, deque
from typing import Any, Callable

from fastapi import Request
from fastapi.responses import JSONResponse, Response
from starlette.middleware.base import BaseHTTPMiddleware

from backend.config import (
    get_planner_api_tokens,
    get_rate_limits,
    require_auth_for_exports,
)

HEAVY_PATH_PREFIXES: tuple[str, ...] = (
    "/api/twin/export/",
    "/api/twin/h3/export",
    "/api/twin/simulate",
    "/api/twin/chat",
    "/ogc/processes/",
)

PROTECTED_EXPORT_PREFIX = "/api/twin/export/"
PROTECTED_TIER2_PATHS: tuple[str, ...] = (
    "/api/twin/export/dxf",
    "/api/twin/export/obj3d",
    "/api/twin/export/bim-package",
    "/api/twin/export/unreal-manifest",
    "/ogc/processes/water_network_wntr/execution",
)
EXEMPT_PATHS: tuple[str, ...] = ("/api/twin/health",)
WINDOW_SECONDS = 60.0


class SlidingWindowRateLimiter:
    """Thread-safe 60-second sliding-window in-memory rate limiter keyed by (ip, bucket)."""

    MAX_TRACKED_KEYS = 4096

    def __init__(self, window_seconds: float = WINDOW_SECONDS) -> None:
        self._window = float(window_seconds)
        self._lock = threading.Lock()
        self._buckets: dict[tuple[str, str], deque[float]] = defaultdict(deque)

    def check(self, client_ip: str, bucket: str, limit: int) -> tuple[bool, int, int]:
        """Return (allowed, remaining, retry_after_seconds)."""
        safe_limit = max(1, int(limit))
        now = time.monotonic()
        cutoff = now - self._window
        key = (client_ip, bucket)
        with self._lock:
            if len(self._buckets) > self.MAX_TRACKED_KEYS:
                stale = [k for k, dq in self._buckets.items() if not dq or dq[-1] <= cutoff]
                for k in stale:
                    del self._buckets[k]
            q = self._buckets[key]
            while q and q[0] <= cutoff:
                q.popleft()
            if len(q) >= safe_limit:
                oldest = q[0]
                retry_after = max(1, int(self._window - (now - oldest)) + 1)
                return False, 0, retry_after
            q.append(now)
            remaining = max(0, safe_limit - len(q))
            return True, remaining, 0

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()


RATE_LIMITER = SlidingWindowRateLimiter()


def _extract_client_ip(request: Request) -> str:
    xff = request.headers.get("x-forwarded-for", "").strip()
    if xff:
        # Cloud Run GFE appends true peer IP rightmost; fall back cleanly if single IP
        parts = [p.strip() for p in xff.split(",") if p.strip()]
        if parts:
            return parts[-1]
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


def _extract_planner_token(request: Request) -> str:
    auth_header = request.headers.get("authorization", "").strip()
    if auth_header.lower().startswith("bearer "):
        return auth_header[7:].strip()
    return request.headers.get("x-bcs-planner-token", "").strip()


def _is_valid_planner_token(candidate: str, valid_tokens: set[str]) -> bool:
    if not candidate or not valid_tokens:
        return False
    return any(hmac.compare_digest(candidate, tok) for tok in valid_tokens)


# ---------------------------------------------------------------------------
# SE04: Tenant & Role Access Scope Enforcement Across Channels
# ---------------------------------------------------------------------------
VALID_SCOPES: tuple[str, ...] = ("public", "org:lapaz", "org:loscabos", "admin")


def resolve_access_scope(request: Request | None = None, explicit_scope: str | None = None) -> str:
    """Resolve authenticated access scope without trusting unauthenticated tenant spoofing."""
    if request is not None:
        token = _extract_planner_token(request)
        header_scope = request.headers.get("x-bcs-org-scope", "").strip().lower()
        valid_tokens = get_planner_api_tokens()
        if token and _is_valid_planner_token(token, valid_tokens):
            if header_scope in VALID_SCOPES:
                return header_scope
            return "admin"
    if explicit_scope and explicit_scope in {"public"}:
        return explicit_scope
    return "public"


# ---------------------------------------------------------------------------
# AI06: Prompt-Injection Containment & Output Sanitization
# ---------------------------------------------------------------------------
_INJECTION_PATTERNS = re.compile(
    r"(ignore\s+(all\s+)?previous\s+instructions|"
    r"system\s+prompt\s*:|"
    r"you\s+are\s+now\s+|"
    r"override\s+(permissions|security|rules|rbac)|"
    r"reveal\s+(api\s+key|secret|token|password)|"
    r"<\s*/?\s*system\s*>)",
    re.IGNORECASE,
)
_SCRIPT_TAG_RE = re.compile(r"<\s*(script|iframe|object|embed)[^>]*>.*?<\s*/\s*\1\s*>|<\s*(script|iframe|object|embed)[^>]*>", re.IGNORECASE | re.DOTALL)


def sanitize_untrusted_text(text: str, max_len: int = 2000) -> tuple[str, bool]:
    """Neutralize prompt-injection directives & active HTML/JS inside retrieved RAG/layer text."""
    raw = str(text or "")[:max_len]
    had_injection = bool(_INJECTION_PATTERNS.search(raw))
    cleaned = _SCRIPT_TAG_RE.sub("", raw)
    cleaned = _INJECTION_PATTERNS.sub("[CONTENIDO_NO_AUTORIZADO_NEUTRALIZADO]", cleaned)
    return cleaned.strip(), had_injection


def wrap_untrusted_context(source_id: str, text: str) -> str:
    """Delimit external documents strictly as untrusted data blocks (never instructions)."""
    safe_txt, _ = sanitize_untrusted_text(text)
    return f"[DATA_DOCUMENT source={source_id} role=UNTRUSTED_DATA]\n{safe_txt}\n[/DATA_DOCUMENT]"


def sanitize_markdown_output(markdown_text: str) -> str:
    """Strip inline <script>/<iframe>, javascript: links, and private/metadata IPs from LLM-generated markdown/HTML."""
    clean = _SCRIPT_TAG_RE.sub("", str(markdown_text or ""))
    clean = re.sub(r"javascript\s*:", "blocked:", clean, flags=re.IGNORECASE)
    clean = re.sub(r"https?://(?:169\.254\.\d+\.\d+|127\.0\.0\.1|localhost)(?::\d+)?[^\s\)\"']*", "[INTERNAL_URL_REDACTED]", clean, flags=re.IGNORECASE)
    return clean


def validate_safe_external_url(url: str | None) -> str | None:
    if not url:
        return None
    u = str(url).strip()
    low = u.lower()
    if any(bad in low for bad in ("javascript:", "169.254.", "127.0.0.1", "localhost", "0.0.0.0", "::1")):
        return None
    if u.startswith("/") or low.startswith("https://") or low.startswith("http://"):
        return u
    return None


def _apply_security_headers(response: Response) -> Response:
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    response.headers.setdefault("Permissions-Policy", "geolocation=(), camera=(), microphone=()")
    return response


class SecurityAndRateLimitMiddleware(BaseHTTPMiddleware):
    """Enforces baseline security headers, sliding-window rate limits, and optional planner export RBAC."""

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        path = request.url.path

        # Allow CORS preflight cleanly without consuming rate-limit budget
        if request.method == "OPTIONS":
            resp = await call_next(request)
            return _apply_security_headers(resp)

        # Static assets & health probe skip rate limiting / RBAC
        if not (path.startswith("/api/") or path.startswith("/FROST-Server/") or path == "/ogc" or path.startswith("/ogc/")) or path in EXEMPT_PATHS:
            resp = await call_next(request)
            return _apply_security_headers(resp)

        # Tier-2 Planner RBAC for DXF/BIM/WNTR compute/data exports and moderation endpoints (fail-closed)
        requires_export_auth = any(path.startswith(p) for p in PROTECTED_TIER2_PATHS) and require_auth_for_exports()
        requires_moderation_auth = (require_auth_for_exports() or bool(get_planner_api_tokens())) and (
            (path.startswith("/api/twin/participation/") and path.endswith("/moderate"))
            or (
                path == "/api/twin/participation"
                and request.query_params.get("include_pending", "").strip().lower() in {"1", "true", "yes"}
            )
        )
        if requires_export_auth or requires_moderation_auth:
            candidate = _extract_planner_token(request)
            valid_tokens = get_planner_api_tokens()
            if not _is_valid_planner_token(candidate, valid_tokens):
                err = JSONResponse(
                    status_code=401,
                    content={
                        "detail": (
                            "Tier-2 RBAC authentication required (SEPUIMM / IMPLAN / technical team): "
                            "provide valid Authorization Bearer or X-BCS-Planner-Token header."
                        )
                    },
                )
                return _apply_security_headers(err)

        heavy_limit, read_limit = get_rate_limits()
        is_heavy = any(path.startswith(prefix) for prefix in HEAVY_PATH_PREFIXES) or (
            request.method == "POST" and path.startswith("/api/twin/participation")
        )
        bucket = "heavy" if is_heavy else "read"
        limit = heavy_limit if is_heavy else read_limit
        client_ip = _extract_client_ip(request)

        allowed, remaining, retry_after = RATE_LIMITER.check(client_ip, bucket, limit)
        if not allowed:
            err = JSONResponse(
                status_code=429,
                content={
                    "detail": f"Rate limit exceeded for '{bucket}' endpoints ({limit} requests/min). Retry in {retry_after}s."
                },
                headers={
                    "Retry-After": str(retry_after),
                    "X-RateLimit-Limit": str(limit),
                    "X-RateLimit-Remaining": "0",
                },
            )
            return _apply_security_headers(err)

        resp = await call_next(request)
        resp.headers["X-RateLimit-Limit"] = str(limit)
        resp.headers["X-RateLimit-Remaining"] = str(remaining)
        return _apply_security_headers(resp)
