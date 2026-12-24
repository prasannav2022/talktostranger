import os
from urllib.parse import unquote, urlsplit

import pytest
from fastapi.testclient import TestClient
from match import release, render_host
from match.app import app
from match.auth import identity


@pytest.fixture
def render_settings(monkeypatch):
    for key in ("LIVEKIT_URL", "LIVEKIT_PUBLIC_URL", "LIVEKIT_API_KEY", "LIVEKIT_API_SECRET"):
        monkeypatch.delenv(key, raising=False)
    for key, value in {
        "APP_ENV": "render",
        "RENDER": "true",
        "AUTH_MODE": "local",
        "COOKIE_SECURE": "true",
        "DATABASE_URL": "postgresql://vt_runtime:dummy@dpg-test-a/vibe",
        "REDIS_URL": "redis://red-test:6379",
    }.items():
        monkeypatch.setenv(key, value)
    release.validate()


@pytest.mark.parametrize(
    "key,value",
    [
        ("DATABASE_URL", "postgresql://vt_owner:secret@dpg-app-a/vibe"),
        ("DATABASE_URL", "postgresql://vt_runtime:secret@dpg-app-a/vibe?host=other"),
        ("DATABASE_URL", "postgresql://vt_runtime:secret@dpg-app-a.example.org/vibe"),
        ("REDIS_URL", "redis://redis:6379"),
        ("REDIS_URL", "redis://red-app.example.org:6379"),
        ("REDIS_URL", "redis://red-app:6379/0?host=other"),
        ("LIVEKIT_API_KEY", "partial"),
        ("COOKIE_SECURE", "false"),
        ("RENDER", "false"),
    ],
)
def test_reject_invalid_environment(render_settings, monkeypatch, key, value):
    monkeypatch.setenv(key, value)
    with pytest.raises(RuntimeError):
        release.validate()


def test_setup_replaces_owner(render_settings, monkeypatch):
    owner = "postgresql://vt_owner:dummy@dpg-sample-a/vibetalk"
    password = "+/=" * 14
    monkeypatch.setenv("OWNER_DATABASE_URL", owner)
    monkeypatch.setenv("APP_PASSWORD", password)
    seen = []
    monkeypatch.setattr(render_host.provision, "main", lambda: seen.append(os.environ["DATABASE_URL"]))
    render_host.setup_database()
    assert seen == [owner]
    assert "OWNER_DATABASE_URL" not in os.environ and "APP_PASSWORD" not in os.environ
    runtime = urlsplit(os.environ["DATABASE_URL"])
    assert runtime.username == "vt_runtime" and unquote(runtime.password) == password
    assert runtime.hostname == "dpg-sample-a" and runtime.path == "/vibetalk"


def test_render_site_without_voice(render_settings, monkeypatch, tmp_path):
    (tmp_path / "index.html").write_text("VibeTalk")
    buckets = []
    monkeypatch.setattr("match.app.rate", lambda key, *_: buckets.append(key))
    monkeypatch.setitem(app.dependency_overrides, identity, lambda: "guest")
    # Do not enter the lifespan or contact live data stores in this test.
    client = TestClient(render_host.create_site(tmp_path))
    root = client.get("/")
    assert root.text == "VibeTalk" and root.headers["x-frame-options"] == "DENY"
    assert client.get("/config").status_code == 404
    cfg = client.get("/api/config", headers={"x-vt-client": "forged", "cf-connecting-ip": "192.0.2.1"})
    assert cfg.json()["voice"] is False and cfg.json()["local"] is True
    assert cfg.headers["cache-control"] == "no-store"
    assert buckets == ["edge:192.0.2.1"]
    assert client.post("/api/guest").status_code == 403
    headers = {"X-VibeTalk": "1"}
    assert client.put("/api/me", headers=headers, content=b"x" * 65537).status_code == 413
    assert client.post("/api/queue/join", headers=headers).status_code == 503
    assert buckets[-1] == "edge:unknown"
    assert client.get("/api/not-a-real-route").status_code == 404


def test_render_calls_require_cloud_credentials(render_settings, monkeypatch):
    monkeypatch.setenv("LIVEKIT_API_KEY", "sample-id")
    monkeypatch.setenv("LIVEKIT_API_SECRET", "s" * 40)
    monkeypatch.setenv("LIVEKIT_URL", "wss://project.livekit.cloud")
    release.validate()
    assert release.voice_enabled()
    monkeypatch.setenv("LIVEKIT_URL", "wss://project.livekit.cloud.example.com")
    with pytest.raises(RuntimeError, match="LIVEKIT_URL"):
        release.validate()
