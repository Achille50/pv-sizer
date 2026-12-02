"""Security headers and the request size limit."""
from urllib.parse import urlsplit

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import PlainTextResponse

from web import config

MAX_BODY_BYTES = 2_000_000


def tile_origin(url):
    """The origin of the map tile address, as a CSP source ('{s}' subdomains become '*')."""
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.netloc:
        return None
    return f"{parts.scheme}://{parts.netloc.replace('{s}', '*')}"


def content_security_policy():
    images = ["'self'", "data:"]
    origin = tile_origin(config.TILE_URL)
    if origin:
        images.append(origin)
    return "; ".join([
        "default-src 'self'",
        "script-src 'self'",
        "style-src 'self'",
        "style-src-attr 'unsafe-inline'",     # style="..." attributes only, never <style> blocks
        "img-src " + " ".join(images),
        "font-src 'self'",
        "connect-src 'self'",
        "object-src 'none'",
        "base-uri 'self'",
        "form-action 'self'",
        "frame-ancestors 'none'",
    ])


def security_headers():
    enforce = config.CSP_MODE == "enforce"
    name = "Content-Security-Policy" if enforce else "Content-Security-Policy-Report-Only"
    return {
        name: content_security_policy(),
        "X-Content-Type-Options": "nosniff",
        "X-Frame-Options": "DENY",
        "Referrer-Policy": "strict-origin-when-cross-origin",
        "Permissions-Policy": "geolocation=(self), camera=(), microphone=(), payment=()",
    }


class SecurityMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        length = request.headers.get("content-length", "")
        if length.isdigit() and int(length) > MAX_BODY_BYTES:
            response = PlainTextResponse("Request too large", status_code=413)
        else:
            response = await call_next(request)
        for name, value in security_headers().items():
            response.headers.setdefault(name, value)
        return response