"""Security headers the app adds to every response.

NGINX in front of production already sends HSTS, X-Content-Type-Options, X-Frame-Options and
Referrer-Policy, so those aren't repeated here. The SPA build loads only same-origin scripts and
styles; Vue sets some inline styles, hence 'unsafe-inline' for style-src only. Swagger UI at
/api/docs loads its assets from a CDN, so it gets no CSP.

The ambient display (a Chrome kiosk slideshow) may embed `/ambient` in a frame: that one page
gets `frame-ancestors` from KNOWLEDGE_AMBIENT_FRAME_ANCESTORS when it is set; every other
page keeps `frame-ancestors 'none'`.
"""

from __future__ import annotations

from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware

from app.config import settings

_CSP_DIRECTIVES = [
    "default-src 'self'",
    "script-src 'self'",
    "style-src 'self' 'unsafe-inline'",
    "img-src 'self' data: blob:",
    "font-src 'self' data:",
    "connect-src 'self'",
    "worker-src 'self' blob:",
    "object-src 'none'",
    "base-uri 'self'",
]
CONTENT_SECURITY_POLICY = "; ".join([*_CSP_DIRECTIVES, "frame-ancestors 'none'"])
PERMISSIONS_POLICY = "camera=(), microphone=(), geolocation=(), payment=(), usb=()"
_NO_CSP_PATHS = ("/api/docs",)
AMBIENT_PATH = "/ambient"


def ambient_frame_ancestors(raw: str) -> list[str]:
    """Origins allowed to frame /ambient: scheme://host[:port] entries, comma-separated."""
    out: list[str] = []
    for item in raw.split(","):
        origin = item.strip().rstrip("/")
        if not origin:
            continue
        if origin in ("'self'", "'none'") or origin.startswith(("http://", "https://")):
            out.append(origin)
    return out


def ambient_csp(frame_ancestors: list[str]) -> str:
    if not frame_ancestors:
        return CONTENT_SECURITY_POLICY
    return "; ".join([*_CSP_DIRECTIVES, "frame-ancestors " + " ".join(frame_ancestors)])


def csp_for_path(path: str) -> str:
    if path == AMBIENT_PATH or path.startswith(AMBIENT_PATH + "/"):
        return ambient_csp(ambient_frame_ancestors(settings.AMBIENT_FRAME_ANCESTORS))
    return CONTENT_SECURITY_POLICY


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        path = request.url.path
        if not path.startswith(_NO_CSP_PATHS):
            response.headers.setdefault("Content-Security-Policy", csp_for_path(path))
        response.headers.setdefault("Permissions-Policy", PERMISSIONS_POLICY)
        response.headers.setdefault("X-Robots-Tag", "noindex, nofollow")
        return response
