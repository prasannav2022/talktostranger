"""Validate the managed beta settings before opening a database connection."""

import os
import re
from urllib.parse import urlsplit


def render():
    return os.getenv("APP_ENV") == "render"


def public():
    return render() or os.getenv("APP_ENV") == "production"


def voice_enabled():
    return not render() or bool(os.getenv("LIVEKIT_URL"))


def check_render_storage(database, cache):
    # Blueprint data stores only. Never accept an external host or URL options
    # that can redirect libpq or change Redis connection parameters.
    for name, value, scheme, prefix, port in (
        ("DATABASE_URL", database, "postgresql", "dpg-", 5432),
        ("REDIS_URL", cache, "redis", "red-", 6379),
    ):
        try:
            loc = urlsplit(value)
            valid = (
                loc.scheme == scheme
                and re.fullmatch(prefix + r"[a-z0-9-]+", loc.hostname or "")
                and loc.port in (None, port)
                and not loc.query
                and not loc.fragment
                and (prefix != "dpg-" or (loc.username and loc.password and loc.path.strip("/")))
            )
        except ValueError:
            valid = False
        if not valid:
            raise RuntimeError("Check private Render setting " + name)


def validate():
    if os.getenv("APP_ENV", "development") not in ("development", "production", "render"):
        raise RuntimeError("Unknown APP_ENV")
    if not public():
        return
    env = os.environ

    def require(name, valid):
        if not valid:
            raise RuntimeError("Check production setting " + name)

    managed_auth = env.get("AUTH_MODE") == "supabase"
    require("AUTH_MODE", managed_auth or (render() and env.get("AUTH_MODE") == "local"))
    require(
        "GOOGLE_LOGIN or EMAIL_LOGIN",
        env.get("GOOGLE_LOGIN") == "true" or env.get("EMAIL_LOGIN", "true") == "true",
    )
    require("COOKIE_SECURE", env.get("COOKIE_SECURE") == "true")
    value = env.get("RETENTION_DAYS", "90")
    require("RETENTION_DAYS", value.isdigit() and 1 <= int(value) <= 365)
    urls = {}
    if managed_auth:
        require(
            "SUPABASE_ANON_KEY",
            re.fullmatch(r"sb_publishable_[\w-]{16,}", env.get("SUPABASE_ANON_KEY", "")),
        )
        urls["SUPABASE_URL"] = "https"
    if voice_enabled():
        require("LIVEKIT_API_KEY", env.get("LIVEKIT_API_KEY", "").strip().lower() not in ("", "devkey"))
        require("LIVEKIT_API_SECRET", len(env.get("LIVEKIT_API_SECRET", "").strip()) >= 32)
        urls["LIVEKIT_URL"] = "wss"
        if not render() or env.get("LIVEKIT_PUBLIC_URL"):
            urls["LIVEKIT_PUBLIC_URL"] = "wss"
    else:
        require(
            "LIVEKIT_URL",
            not any(env.get(k) for k in ("LIVEKIT_API_KEY", "LIVEKIT_API_SECRET", "LIVEKIT_PUBLIC_URL")),
        )
    for name, scheme in urls.items():
        loc = urlsplit(env.get(name, ""))
        require(
            name,
            loc.scheme == scheme
            and loc.hostname
            and "." in loc.hostname
            and not loc.hostname.startswith("127.")
            and not loc.username
            and not loc.query
            and not loc.fragment
            and (
                not render()
                or (
                    re.fullmatch(r"[a-z0-9.-]+", loc.netloc)
                    and loc.path in ("", "/")
                    and (scheme != "wss" or loc.hostname.endswith(".livekit.cloud"))
                )
            ),
        )
    if render():
        require("RENDER", env.get("RENDER") == "true")
        check_render_storage(env.get("DATABASE_URL", ""), env.get("REDIS_URL", ""))
        require("DATABASE_URL", urlsplit(env["DATABASE_URL"]).username == "vt_runtime")
        return
    for name, host, schemes in (
        ("DATABASE_URL", "db", ("postgresql", "postgres")),
        ("REDIS_URL", "redis", ("redis", "rediss")),
    ):
        loc = urlsplit(env.get(name, ""))
        require(name, loc.scheme in schemes and loc.hostname == host and len(loc.password or "") >= 32)
    require("DATABASE_URL", urlsplit(env["DATABASE_URL"]).username == "vt_runtime")
