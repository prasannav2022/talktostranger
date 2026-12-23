"""Use a new temporary schema; requires isolated Redis DB and dev LiveKit."""

import os
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import psycopg
import pytest
from fastapi.testclient import TestClient
from match.app import app
from match.db import connect, now, redis
from match.engine import respond, tick
from match.ranking import DEFAULT
from psycopg import sql

pytestmark = pytest.mark.skipif(
    os.getenv("VT_INTEGRATION") != "1", reason="Set VT_INTEGRATION=1 on disposable services"
)


@pytest.fixture
def client(monkeypatch):
    schema = "vt_" + uuid4().hex
    url = os.environ["DATABASE_URL"]
    assert os.environ["AUTH_MODE"] == "local"
    with psycopg.connect(url) as db:
        db.execute("CREATE EXTENSION IF NOT EXISTS vector")
        db.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
    monkeypatch.setenv(
        "DATABASE_URL", psycopg.conninfo.make_conninfo(url, options=f"-c search_path={schema},public")
    )
    redis.cache_clear()
    monkeypatch.setattr("match.engine.ONLINE", schema)
    try:
        with TestClient(app, client=(schema, 50000)) as client:
            yield client
    finally:
        redis().delete(schema)
        with psycopg.connect(url) as db:
            db.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))


def register(client, **changes):
    data = dict(email=uuid4().hex + "@example.org", password="not-a-real-password", action="register")
    registration = client.post("/local", json=data)
    assert registration.is_success, registration.text
    token = registration.json()["token"]
    h = {"Authorization": "Bearer " + token}
    p = dict(name="Kai", birthday="1991-01-01", languages=["en"], feedback_consent=True) | changes
    res = client.put("/me", headers=h, json=p)
    assert res.status_code == 200, res.text
    uid = res.json()["id"]
    assert res.json()["adult"]
    return h, uid, p


def test_auth_and_safety(client):
    assert client.get("/ready").json() == {"ready": True}
    assert client.get("/me").status_code in (401, 403)
    a, uid, p = register(client)
    assert client.get("/admin", headers=a).status_code == 403
    assert client.post("/queue/poll", headers=a).json()["state"] == "idle"
    assert client.put("/me", headers=a, json=p | {"adult": True}).status_code == 422
    assert client.put("/me", headers=a, json=p | {"birthday": "1990-01-01"}).status_code == 409
    with connect() as db:
        db.execute("UPDATE accounts SET admin=true WHERE id=%s", (uid,))
    assert client.put("/admin", headers=a, json=dict(weights=DEFAULT)).status_code == 200
    assert client.post("/admin/rollback", headers=a).json()["percent"] == 0
    b, bid, _ = register(client)
    c, _, _ = register(client)
    assert client.post("/queue/join", headers=a).json()["state"] == "waiting"
    assert client.post("/queue/recommend", headers=b).json()[0]["name"] == "Kai"
    sid = client.post("/queue/join", headers=b).json()["id"]
    url = "/calls/" + sid
    assert client.post(url + "/token", headers=c).status_code == 404
    assert client.post(url + "/token", headers=a).status_code == 409
    assert client.post(url, headers=a, json={"action": "accept"}).json()["state"] == "offer"
    assert client.post(url, headers=b, json={"action": "accept"}).json()["state"] == "live"
    assert client.post(url, headers=a, json={"action": "block"}).status_code == 200
    assert client.post(url + "/token", headers=b).status_code == 409
    assert (
        client.post(url + "/feedback", headers=a, json={"rating": 5, "positive": True}).status_code
        == 409
    )
    assert client.get("/admin", headers=a).json()["metrics"]["overall"]["blocks"] == 0.5
    with connect() as db:
        db.execute("UPDATE sessions SET created=0")
    assert client.post("/queue/join", headers=a).json()["state"] == "waiting"
    assert not client.post("/queue/recommend", headers=b).json()
    assert client.put("/me", headers=a, json=p | {"feedback_consent": False}).status_code == 200
    assert client.get("/admin", headers=a).json()["metrics"]["overall"]["offers"] == 0
    with connect() as db:
        db.execute("UPDATE accounts SET suspended=true WHERE id=%s", (bid,))
    assert client.post("/queue/join", headers=b).status_code == 403


def test_public_edge(client, monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("COOKIE_SECURE", "true")
    monkeypatch.setenv("AUTH_MODE", "supabase")
    assert client.get("/ready").status_code == 200
    assert client.get("/config").status_code == 403
    headers = {"X-VT-Client": uuid4().hex, "X-VibeTalk": "1"}
    assert client.get("/config", headers=headers).json()["local"] is False
    res = client.post("/guest", headers=headers)
    assert res.status_code == 200
    assert all(x in res.headers["set-cookie"].lower() for x in ["secure", "httponly", "samesite=strict"])
    assert (
        client.post(
            "/local",
            headers=headers,
            json={"action": "login", "email": "foo@example.org", "password": "not-a-real-password"},
        ).status_code
        == 404
    )


def test_stale_top_candidate_falls_back(client, monkeypatch):
    import match.engine as engine

    a, _, _ = register(client, country="IN", interests=["music"])
    b, bid, _ = register(client, countries=["IN"], interests=["music"], name="First")
    c, _, _ = register(client, countries=["IN"], interests=["art"], name="Second")
    for headers in (b, c):
        assert client.post("/queue/join", headers=headers).json()["state"] == "waiting"
    original = engine.ranked

    def expire_after_ranking(*args):
        result = original(*args)
        assert str(result[0][0]["id"]) == bid
        redis().zrem(engine.ONLINE, bid)
        return result

    monkeypatch.setattr(engine, "ranked", expire_after_ranking)
    assert client.post("/queue/join", headers=a).json()["name"] == "Second"


def test_quick_search(client):
    from datetime import date

    a, _, _ = register(client)
    prefs = {"age_bands": ["18-24", "33+"], "required": "en", "genders": ["man"]}
    assert client.patch("/preferences", headers=a, json=prefs | {"required": "hi"}).status_code == 422
    assert client.patch("/preferences", headers=a, json=prefs).is_success
    assert client.get("/availability").json()["online"] == 0
    assert client.get("/rating", headers=a).json()["votes"] == 0
    client.post("/queue/join", headers=a).raise_for_status()
    assert client.get("/availability").json()["online"] == 1
    b, _, _ = register(client, gender="man", birthday=f"{date.today().year - 28}-01-01")
    assert client.post("/queue/recommend", headers=b).json() == []
    c, _, _ = register(client, gender="man", birthday=f"{date.today().year - 36}-01-01")
    assert client.post("/queue/join", headers=c).json()["state"] == "offer"
    assert client.get("/availability").json()["online"] == 0
    assert client.patch("/preferences", headers=c, json=prefs).status_code == 409


def test_queue_change_keeps_quota_and_both_sides_consent(client, monkeypatch):
    from datetime import date

    monkeypatch.setenv("COOKIE_SECURE", "false")
    p = dict(
        name="Guest", birthday=f"{date.today().year - 21}-01-01", languages=["en"], age_bands=["25-32"]
    )
    b, _, _ = register(client, **p)
    a = {"X-VibeTalk": "1"}
    client.post("/guest", headers=a).raise_for_status()
    client.put("/me", headers=a, json=p | {"countries": ["IN"], "genders": ["man"]}).raise_for_status()

    def wide(h, search, flag=True):
        return client.post(
            "/queue/filters", headers=h, json=dict(search_id=search["search_id"], wide=flag)
        )

    first = client.post("/queue/join", headers=a).json()
    assert first["others_waiting"] == 0
    second = client.post("/queue/join", headers=b).json()
    assert second["others_waiting"] == 1
    assert wide(a, first).json()["state"] == "waiting"
    assert client.post("/queue/poll", headers=a).json()["wide"] is True
    assert wide(a, first, False).json()["wide"] is False
    assert wide(b, second).json()["state"] == "waiting"
    offered = wide(a, first).json()
    assert offered["state"] == "offer"
    assert wide(a, first).json()["id"] == offered["id"]
    assert client.get("/me", headers=a).json()["remaining"] == 4
    client.post("/calls/" + offered["id"], headers=a, json={"action": "skip"}).raise_for_status()
    assert wide(a, first).json() == {"state": "idle"}
    again = client.post("/queue/join", headers=a).json()
    assert not again["wide"]
    assert wide(a, first).status_code == 409
    assert client.get("/me", headers=a).json()["profile"]["countries"] == ["IN"]
    client.post("/queue/join", headers=b).raise_for_status()
    assert wide(a, again).json()["state"] == "waiting"
    assert client.get("/me", headers=a).json()["remaining"] == 3


def test_queue_change_keeps_age_limits_and_language(client):
    a, _, _ = register(client, age_bands=["25-32"], minimum=30, required="en")
    b, _, _ = register(client, languages=["hi"])
    from datetime import date

    c, _, _ = register(client, birthday=f"{date.today().year - 21}-01-01")
    for h in (b, c):
        assert client.post("/queue/join", headers=h).json()["state"] == "waiting"
    first = client.post("/queue/join", headers=a).json()
    wide = client.post("/queue/filters", headers=a, json={"wide": True, "search_id": first["search_id"]})
    assert wide.json()["others_waiting"] == 2 and wide.json()["state"] == "waiting"
    assert client.post("/queue/poll", headers=b).json()["state"] == "waiting"
    assert client.post("/queue/poll", headers=c).json()["state"] == "waiting"


def test_concurrent_matches(client):
    from uuid import UUID

    ids = [UUID(register(client)[1]) for _ in range(12)]
    with ThreadPoolExecutor(max_workers=12) as workers:
        list(workers.map(lambda uid: tick(uid, "join"), ids * 3))
    with connect() as db:
        rows = db.execute("SELECT * FROM busy").fetchall()
        assert {r["person"] for r in rows} == set(ids)
        assert len(rows) == 12 and len({r["session_id"] for r in rows}) == 6
        assert db.execute("SELECT count(*) n FROM sessions").fetchone()["n"] == 6
    calls = {r["person"]: r["session_id"] for r in rows}
    with ThreadPoolExecutor(max_workers=12) as workers:
        list(workers.map(lambda uid: respond(uid, calls[uid], "accept"), ids))
    for uid in ids:
        assert tick(uid)["state"] == "live"
    with connect() as db:
        db.execute("UPDATE busy SET seen=0")
    assert tick(ids[0])["state"] == "idle"
    with connect() as db:
        assert not db.execute("SELECT * FROM busy").fetchall()


def test_expiry_and_cooldown(client):
    import match.engine as engine

    a, uid, _ = register(client)
    b, bid, _ = register(client)
    client.post("/queue/join", headers=a)
    with connect() as db:
        redis().zadd(engine.ONLINE, {uid: now(db) - 100})
    assert client.post("/queue/join", headers=b).json()["state"] == "waiting"
    sid = client.post("/queue/join", headers=a).json()["id"]
    client.post("/calls/" + sid, headers=b, json={"action": "skip"})
    for h in (a, b):
        assert client.post("/queue/join", headers=h).json()["state"] == "waiting"
    with connect() as db:
        assert db.execute("SELECT count(*) n FROM observations WHERE skipped").fetchone()["n"] == 1


@pytest.mark.skipif(not os.getenv("MODEL_PATH"), reason="requires model")
def test_vector(client):
    a, uid, p = register(
        client, semantic_consent=True, bio="I play guitar", interests=["music"], topics=["जैज़"]
    )
    with connect() as db:
        row = db.execute(
            "SELECT vector_dims(embedding) n,embedding <=> embedding d FROM accounts WHERE id=%s", (uid,)
        ).fetchone()
        assert row["n"] == 384 and abs(row["d"]) < 1e-5
    assert client.put("/me", headers=a, json=p | {"semantic_consent": False}).status_code == 200
    with connect() as db:
        assert (
            db.execute("SELECT embedding FROM accounts WHERE id=%s", (uid,)).fetchone()["embedding"]
            is None
        )


@pytest.mark.skipif(
    os.getenv("VT_AUDIO") != "1", reason="requires a local LiveKit server and livekit RTC SDK"
)
def test_livekit_roundtrip(client):
    import asyncio

    import numpy as np
    from livekit import rtc

    a, _, _ = register(client)
    b, _, _ = register(client)
    client.post("/queue/join", headers=a)
    url = "/calls/" + client.post("/queue/join", headers=b).json()["id"]
    for h in [a, b]:
        client.post(url, headers=h, json={"action": "accept"}).raise_for_status()

    def credentials(h):
        res = client.post(url + "/token", headers=h)
        assert res.is_success, res.text
        return res.json()

    ca, cb = credentials(a), credentials(b)

    async def exchange():
        sender, listener = rtc.Room(), rtc.Room()
        source = rtc.AudioSource(48000, 1)
        tracks = asyncio.Queue()

        @listener.on("track_subscribed")
        def received(track, *args):
            tracks.put_nowait(track)

        try:
            await asyncio.gather(
                sender.connect(ca["url"], ca["token"]), listener.connect(cb["url"], cb["token"])
            )
            track = rtc.LocalAudioTrack.create_audio_track("generated-tone", source)
            options = rtc.TrackPublishOptions(source=rtc.TrackSource.SOURCE_MICROPHONE)
            await sender.local_participant.publish_track(track, options)
            remote = await asyncio.wait_for(tracks.get(), timeout=8)
            stream = rtc.AudioStream(remote)
            # Only synthetic samples, never access the machine's microphone.
            tone = (np.sin(np.arange(480) * np.pi / 48) * 4000).astype(np.int16).tobytes()
            for _ in range(60):
                await source.capture_frame(rtc.AudioFrame(tone, 48000, 1, 480))
            await source.wait_for_playout()
            heard = False
            for _ in range(40):
                frame = await asyncio.wait_for(anext(stream), timeout=3)
                if max(frame.frame.data) > 100:
                    heard = True
                    break
            assert heard
            await stream.aclose()
            assert client.post(url + "/connected", headers=a).json()["confirmed"]
            client.post(url, headers=b, json={"action": "end"}).raise_for_status()
        finally:
            await source.aclose()
            await asyncio.gather(sender.disconnect(), listener.disconnect())

    asyncio.run(asyncio.wait_for(exchange(), timeout=23))
    data = {"rating": 4, "positive": True}
    assert client.post(url + "/feedback", headers=a, json=data).is_success
    assert client.post(url + "/feedback", headers=a, json=data).status_code == 409
    assert client.post(url, headers=b, json={"action": "report", "reason": "test"}).is_success


def test_experiment_and_withdrawal(client):
    from match.learning import train
    from psycopg.types.json import Jsonb

    a, uid, p = register(client)
    b, _, _ = register(client)
    with connect() as db:
        db.execute("UPDATE accounts SET admin=true WHERE id=%s", (uid,))
        # Generate repeated multilingual fixtures inside the isolated schema only.
        db.execute("""INSERT INTO accounts(id)
            SELECT md5('fixture'||i)::uuid FROM generate_series(0,199) i""")
        db.execute(
            """INSERT INTO sessions(id,a,b,lang,created,deadline,ended)
            SELECT md5('match'||i)::uuid,CASE WHEN i%%200=0 THEN %s::uuid ELSE md5('fixture'||(i%%200))::uuid END,
            md5('fixture'||((i+13+i/200)%%200))::uuid,CASE WHEN i%%2=0 THEN 'hi' ELSE 'en' END,
            %s+i,%s+i+60,%s+i+45 FROM generate_series(0,2399) i""",
            (uid, *([now(db) - 172800] * 3)),
        )
        db.execute(
            """INSERT INTO observations(session_id,actor,peer,lang,arm,weights,features,waited,created,accepted,connected)
          SELECT id,a,b,lang,'weighted',%s,%s::jsonb||jsonb_build_object('waiting',good::int),1,created,good,good
          FROM (SELECT *, (row_number() over (ORDER BY created)-1)/200%%2=1 good FROM sessions) q""",
            (Jsonb(DEFAULT), Jsonb(DEFAULT)),
        )
    assert train()["validation_rows"] > 0
    model = client.get("/admin", headers=a).json()["models"][0]["id"]
    cfg = dict(weights=DEFAULT, model=model, percent=100)
    assert client.put("/admin", headers=a, json=cfg).is_success
    client.post("/queue/join", headers=a)
    sid = client.post("/queue/join", headers=b).json()["id"]
    with connect() as db:
        assert (
            db.execute("SELECT arm FROM observations WHERE session_id=%s", (sid,)).fetchone()["arm"]
            == "lightgbm"
        )
    client.post("/calls/" + sid, headers=b, json={"action": "skip"})
    assert client.post("/admin/rollback", headers=a).json()["model"] is None
    client.put("/admin", headers=a, json=cfg).raise_for_status()
    client.put("/me", headers=a, json=p | {"feedback_consent": False}).raise_for_status()
    final = client.get("/admin", headers=a).json()
    assert final["config"]["model"] is None and not final["models"]


def test_five_guest_searches_then_signup(client, monkeypatch):
    monkeypatch.setenv("COOKIE_SECURE", "false")
    headers = {"X-VibeTalk": "1"}

    def post(path):
        return client.post(path, headers=headers)

    assert client.post("/guest").status_code == 403
    first = post("/guest").json()
    assert first["guest"] and first["remaining"] == 5
    assert post("/guest").json()["id"] == first["id"]
    assert client.get("/me").status_code == 401
    body = dict(name="Guest", birthday="1995-02-02", languages=["en"])
    assert post("/queue/join").status_code == 403
    assert client.put("/me", headers=headers, json=body | {"birthday": "2017-01-01"}).status_code == 422
    assert post("/queue/join").status_code == 403
    assert client.put("/me", headers=headers, json=body).json()["adult"]
    for n in range(5):
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(lambda _: post("/queue/join").status_code, range(4)))
        assert results == [200] * 4
        assert post("/queue/poll").json()["state"] == "waiting"
        assert client.get("/me", headers=headers).json()["remaining"] == 4 - n
        assert post("/queue/leave").is_success
    assert post("/queue/join").status_code == 402
    assert post("/queue/recommend").status_code == 402
    assert post("/guest").json()["remaining"] == 0
    assert client.put("/me", headers=headers, json=body | {"remaining": 5}).status_code == 422
    signed = client.post(
        "/local",
        headers=headers,
        json=dict(action="register", email="join@example.org", password="temporary-pass"),
    ).json()
    assert client.get("/me", headers=headers).status_code == 401
    h = {"Authorization": "Bearer " + signed["token"]}
    u = client.get("/me", headers=h).json()
    assert u["id"] == first["id"] and u["adult"] and not u["guest"]
    assert client.post("/queue/join", headers=h).is_success


def test_nonconsenting_safety_and_language(client):
    a, uid, _ = register(client, feedback_consent=False, languages=["hi", "en"], required="hi")
    b, bid, _ = register(client, languages=["en", "hi"], required="en")
    c, _, _ = register(client, languages=["hi"])
    for h in (a, b):
        assert client.post("/queue/join", headers=h).json()["state"] == "waiting"
    sid = client.post("/queue/join", headers=c).json()["id"]
    client.post("/calls/" + sid, headers=a, json={"action": "report"}).raise_for_status()
    with connect() as db:
        assert not db.execute("SELECT * FROM observations").fetchall()
        assert (
            db.execute("SELECT kind FROM safety WHERE actor=%s", (uid,)).fetchone()["kind"] == "report"
        )


def test_country_filters_and_live_ranking(client):
    a, _, _ = register(
        client, country="IN", interests=["cricket"], languages=["en", "hi"], required="en"
    )
    cfg = {"genders": [], "age_bands": [], "countries": ["GB"]}
    assert "GB" in client.get("/config").json()["countries"]
    assert client.patch("/preferences", headers=a, json=cfg | {"countries": ["ZZ"]}).status_code == 422
    saved = client.patch("/preferences", headers=a, json=cfg).json()["profile"]
    assert saved["countries"] == ["GB"] and saved["required"] == "en"
    for name, country, allowed, interests in [
        ("Wrong location", "US", ["IN"], ["cricket"]),
        ("Undisclosed", "", ["IN"], ["cricket"]),
        ("Wrong reverse", "GB", ["CA"], ["cricket"]),
        ("Other topic", "GB", ["IN"], ["music"]),
        ("Shared topic", "GB", ["IN"], ["cricket"]),
    ]:
        h, _, _ = register(client, name=name, country=country, countries=allowed, interests=interests)
        assert client.post("/queue/join", headers=h).json()["state"] == "waiting"
    assert [s["name"] for s in client.post("/queue/recommend", headers=a).json()] == [
        "Shared topic",
        "Other topic",
    ]
    client.patch("/preferences", headers=a, json=cfg | {"countries": []}).raise_for_status()
    assert len(client.post("/queue/recommend", headers=a).json()) == 4
    client.patch("/preferences", headers=a, json=cfg).raise_for_status()
    assert client.post("/queue/join", headers=a).json()["name"] == "Shared topic"


def test_old_pending_profile_and_invalid_age(client):
    a, uid, _ = register(client)
    with connect() as db:
        db.execute("ALTER TABLE accounts ADD COLUMN IF NOT EXISTS adult boolean NOT NULL DEFAULT false")
    assert client.post("/queue/join", headers=a).json()["state"] == "waiting"
    with connect() as db:
        db.execute(
            """UPDATE accounts SET profile=jsonb_set(profile,'{birthday}','"2016-01-01"'),adult=true WHERE id=%s""",
            (uid,),
        )
    assert client.post("/queue/poll", headers=a).status_code == 403
    assert client.get("/availability").json() == {"online": 0}
    b, _, _ = register(client)
    assert client.post("/queue/join", headers=b).json()["state"] == "waiting"
