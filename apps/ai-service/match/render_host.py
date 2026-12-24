"""Render's single HTTPS origin serves the exported web client and the API."""

import os
from contextlib import asynccontextmanager
from ipaddress import ip_address
from pathlib import Path
from urllib.parse import quote, urlsplit

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.gzip import GZipMiddleware

from . import provision, release
from .app import app as api
from .app import lifespan


def setup_database():
    # Validate settings before doing any schema work. Use the owner only here.
    if not release.render():
        raise RuntimeError("APP_ENV must be render")
    owner = os.environ.pop("OWNER_DATABASE_URL")
    release.check_render_storage(owner, os.environ["REDIS_URL"])
    loc = urlsplit(owner)
    password = os.environ["APP_PASSWORD"]
    if len(password) < 32 or password == loc.password:
        raise RuntimeError("Invalid application password")
    runtime = loc._replace(netloc=f"vt_runtime:{quote(password, safe='')}@{loc.hostname}:5432").geturl()
    os.environ["DATABASE_URL"] = runtime
    release.validate()
    os.environ["DATABASE_URL"] = owner
    try:
        provision.main()
    finally:
        os.environ.pop("APP_PASSWORD", None)
        os.environ["DATABASE_URL"] = runtime


def client_ip(headers):
    # Render's public edge sits behind Cloudflare. Ignore client-supplied
    # X-VT-Client and untrusted forwarding prefixes. Share a bucket on ambiguity.
    try:
        return str(ip_address(headers.get("cf-connecting-ip", "")))
    except ValueError:
        return "unknown"


def create_site(directory):
    @asynccontextmanager
    async def startup(site):
        setup_database()
        async with lifespan(api):
            yield

    site = FastAPI(openapi_url=None, lifespan=startup)
    site.add_middleware(GZipMiddleware, minimum_size=1024)

    @site.middleware("http")
    async def edge(request, call_next):
        if request.url.path.startswith("/api/"):
            if request.method in {"POST", "PUT", "PATCH"}:
                if request.headers.get("x-vibetalk") != "1":
                    return JSONResponse({"detail": "Use the VibeTalk web client"}, 403)
                size = request.headers.get("content-length", "0")
                if (
                    "transfer-encoding" in request.headers
                    or not size.isascii()
                    or not size.isdigit()
                    or len(size) > 5
                    or int(size) > 65536
                ):
                    return JSONResponse({"detail": "Invalid request size"}, 413)
            addr = client_ip(request.headers)
            headers = [(k, v) for k, v in request.scope["headers"] if k.lower() != b"x-vt-client"]
            request.scope["headers"] = headers + [(b"x-vt-client", addr.encode("ascii"))]
        response = await call_next(request)
        response.headers.update(
            {
                "Strict-Transport-Security": "max-age=86400",
                "X-Content-Type-Options": "nosniff",
                "Permissions-Policy": "microphone=(self), camera=(), geolocation=()",
                "X-Frame-Options": "DENY",
                "Referrer-Policy": "no-referrer",
                "X-Robots-Tag": "noindex",
                "Content-Security-Policy": (
                    "default-src 'self'; object-src 'none'; frame-ancestors 'none'; "
                    "base-uri 'self'; form-action 'self'; img-src 'self' data:; "
                    "connect-src 'self' https://*.livekit.cloud wss://*.livekit.cloud "
                    + (os.getenv("SUPABASE_URL", "") if os.getenv("AUTH_MODE") == "supabase" else "")
                    + "; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; "
                    "worker-src 'self' blob:; media-src 'self' blob:"
                ),
            }
        )
        return response

    site.mount("/api", api)
    site.mount("/", StaticFiles(directory=directory, html=True))
    return site


def factory():
    return create_site(Path(__file__).parents[1] / "site")
