"""Validate the managed beta settings before opening a database connection."""

import os
import re
from urllib.parse import urlsplit


def public():
    return os.getenv("APP_ENV") == "production"


def validate():
    if os.getenv("APP_ENV", "development") not in ("development", "production"):
        raise RuntimeError("Unknown APP_ENV")
    if not public():
        return
    env = os.environ

    def require(name, valid):
        if not valid:
            raise RuntimeError("Check production setting " + name)

    require("AUTH_MODE", env.get("AUTH_MODE") == "supabase")
    require(
        "GOOGLE_LOGIN or EMAIL_LOGIN",
        env.get("GOOGLE_LOGIN") == "true" or env.get("EMAIL_LOGIN", "true") == "true",
    )
    require("COOKIE_SECURE", env.get("COOKIE_SECURE") == "true")
    require(
        "SUPABASE_ANON_KEY", re.fullmatch(r"sb_publishable_[\w-]{16,}", env.get("SUPABASE_ANON_KEY", ""))
    )
    require("LIVEKIT_API_KEY", env.get("LIVEKIT_API_KEY", "").strip().lower() not in ("", "devkey"))
    require("LIVEKIT_API_SECRET", len(env.get("LIVEKIT_API_SECRET", "").strip()) >= 32)
    for name, scheme in (
        ("SUPABASE_URL", "https"),
        ("LIVEKIT_URL", "wss"),
        ("LIVEKIT_PUBLIC_URL", "wss"),
    ):
        loc = urlsplit(env.get(name, ""))
        require(
            name,
            loc.scheme == scheme
            and loc.hostname
            and "." in loc.hostname
            and not loc.hostname.startswith("127.")
            and not loc.username
            and not loc.query
            and not loc.fragment,
        )
    for name, host, schemes in (
        ("DATABASE_URL", "db", ("postgresql", "postgres")),
        ("REDIS_URL", "redis", ("redis", "rediss")),
    ):
        loc = urlsplit(env.get(name, ""))
        require(name, loc.scheme in schemes and loc.hostname == host and len(loc.password or "") >= 32)
    value = env.get("RETENTION_DAYS", "90")
    require("DATABASE_URL", urlsplit(env["DATABASE_URL"]).username == "vt_runtime")
    require("RETENTION_DAYS", value.isdigit() and 1 <= int(value) <= 365)
