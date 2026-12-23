import pytest
from match import release
from match.auth import client_address
from starlette.requests import Request


def test_missing_address_has_shared_rate_limit():
    request = Request({"type": "http", "client": (None, 0), "headers": [(b"x-vt-client", b"spoofed")]})
    assert client_address(request) == "unknown"
    request.state.public_client = "test-proxy"
    assert client_address(request) == "test-proxy"


@pytest.fixture
def production(monkeypatch):
    settings = {
        "APP_ENV": "production",
        "COOKIE_SECURE": "true",
        "AUTH_MODE": "supabase",
        "LIVEKIT_URL": "wss://project.livekit.cloud",
        "LIVEKIT_PUBLIC_URL": "wss://project.livekit.cloud",
        "LIVEKIT_API_KEY": "key-id",
        "LIVEKIT_API_SECRET": "x" * 48,
        "SUPABASE_URL": "https://project.supabase.co",
        "SUPABASE_ANON_KEY": "sb_publishable_" + "x" * 24,
        "DATABASE_URL": "postgresql://vt_runtime:" + "p" * 32 + "@db:5432/vibe",
        "REDIS_URL": "redis://:" + "s" * 32 + "@redis:6379/0",
        "RETENTION_DAYS": "90",
    }
    for name, value in settings.items():
        monkeypatch.setenv(name, value)
    release.validate()
    return settings


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("APP_ENV", "prod"),
        ("AUTH_MODE", "local"),
        ("COOKIE_SECURE", "false"),
        ("SUPABASE_URL", "http://localhost"),
        ("SUPABASE_ANON_KEY", "sb_secret_example"),
        ("LIVEKIT_URL", "ws://localhost:7880"),
        ("LIVEKIT_PUBLIC_URL", "wss://127.0.0.1"),
        ("LIVEKIT_API_KEY", "devkey"),
        ("LIVEKIT_API_SECRET", "secret"),
        ("DATABASE_URL", "postgresql://vt_owner:short@db/vibe"),
        ("REDIS_URL", "redis://redis"),
        ("RETENTION_DAYS", "0"),
    ],
)
def test_bad_release_setting(production, monkeypatch, name, value):
    monkeypatch.setenv(name, value)
    with pytest.raises(RuntimeError, match=name) as failure:
        release.validate()
    assert value not in str(failure.value).split()[-1:]


def test_missing_release_setting(production, monkeypatch):
    monkeypatch.delenv("LIVEKIT_API_SECRET")
    with pytest.raises(RuntimeError, match="LIVEKIT_API_SECRET"):
        release.validate()
