import asyncio
import logging
import os
from contextlib import asynccontextmanager, suppress
from typing import Literal
from uuid import UUID

from dotenv import load_dotenv
from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from psycopg.types.json import Jsonb
from pydantic import Field

from . import auth, engine, learning, release, voice
from .db import active, connect, init, me, now, policy, rate, redis, tx
from .embedding import embed
from .ranking import COUNTRIES, LANGUAGES, Country, Input, Profile, Settings

load_dotenv()


async def worker():
    while True:
        try:
            await asyncio.to_thread(voice.maintenance)
        except Exception:
            logging.exception("Maintenance retry due")
        await asyncio.sleep(5)


@asynccontextmanager
async def lifespan(app):
    release.validate()
    if not release.public():
        init()
    else:
        with connect() as db:
            policy(db)
            db.execute("SELECT 1 FROM matching_accounts LIMIT 1")
    redis().ping()
    task = asyncio.create_task(worker())
    yield
    task.cancel()
    with suppress(asyncio.CancelledError):
        await task


app = FastAPI(
    title="VibeTalk matching",
    lifespan=lifespan,
    openapi_url=None if release.public() else "/openapi.json",
)


@app.exception_handler(RequestValidationError)
async def invalid(request, error):
    # Never echo the input payload (which could contain credentials).
    problem = error.errors()[0]
    return JSONResponse({"detail": str(problem["loc"][-1]) + ": " + problem["msg"]}, 422)


@app.middleware("http")
async def no_cache(request, call_next):
    if release.public() and request.url.path.removeprefix(request.scope.get("root_path", "")) != "/ready":
        # Only the front proxy can reach the API. It overwrites this header.
        client = request.headers.get("x-vt-client")
        if not client:
            return JSONResponse({"detail": "Use the public app address."}, 403)
        request.state.public_client = client
        try:
            await asyncio.to_thread(rate, "edge:" + client, 300, 60)
        except HTTPException as exc:
            return JSONResponse({"detail": exc.detail}, exc.status_code)
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/ready")
def ready():
    try:
        redis().ping()
        with connect() as db:
            policy(db)
    except Exception:
        raise HTTPException(503, "Service not ready") from None
    return {"ready": True}


@app.get("/config")
def config():
    return {
        "local": auth.local(),
        "voice": release.voice_enabled(),
        "google": not auth.local() and os.getenv("GOOGLE_LOGIN") == "true",
        "email": auth.local() or os.getenv("EMAIL_LOGIN", "true") == "true",
        "languages": LANGUAGES,
        "countries": sorted(COUNTRIES),
        "url": None if auth.local() else os.getenv("SUPABASE_URL"),
        "anon": None if auth.local() else os.getenv("SUPABASE_ANON_KEY"),
    }


app.post("/local")(auth.login)
app.post("/guest")(auth.guest)


@app.post("/logout")
def logout(creds=Depends(auth.bearer)):
    if auth.local() and creds:
        redis().delete(auth.key(creds.credentials))
    return {"ok": True}


@app.get("/me")
def account(uid=Depends(auth.identity)):
    with connect() as db:
        return me(db, uid)


@app.get("/availability")
def availability():
    with connect() as db:
        return {"online": engine.availability(db, now(db))}


@app.get("/rating")
def rating(uid=Depends(auth.identity)):
    with connect() as db:
        return db.execute(
            "SELECT count(rating) AS votes,round(avg(rating),1) AS average FROM observations WHERE peer=%s",
            (uid,),
        ).fetchone()


class Choices(Input):
    age_bands: list[Literal["18-24", "25-32", "33+"]] = Field(max_length=3)
    genders: list[Literal["man", "woman", "nonbinary", "private"]] = Field(max_length=4)
    countries: list[Country] = Field(default_factory=list, max_length=30)
    required: str = Field(default="", max_length=2)


@app.patch("/preferences")
def preferences(choices: Choices, uid=Depends(auth.identity)):
    with tx() as db:
        user = me(db, uid)
        if not user["profile"] or user["suspended"] or active(db, uid):
            raise HTTPException(409, "An idle profile is required.")
        if choices.required and choices.required not in user["profile"]["languages"]:
            raise HTTPException(422, "Choose a language you speak.")
        db.execute(
            "UPDATE accounts SET profile=profile || %s,queued=NULL,wide_search=false WHERE id=%s",
            (Jsonb(choices.model_dump(exclude_unset=True)), uid),
        )
        redis().zrem(engine.ONLINE, str(uid))
        return me(db, uid)


def retire_models(db, uid):
    db.execute("DELETE FROM observations WHERE actor=%s OR peer=%s", (uid, uid))
    cfg = policy(db)
    removed = db.execute(
        "DELETE FROM models WHERE id IN (SELECT model FROM contributors WHERE person=%s) RETURNING id",
        (uid,),
    ).fetchall()
    if removed:
        learning.predictor.cache_clear()
    if cfg.model and UUID(cfg.model) in {row["id"] for row in removed}:
        cfg.percent = 0
        cfg.model = None
        configure(db, uid, cfg)


@app.put("/me")
def save(profile: Profile, uid=Depends(auth.identity)):
    rate("update:" + str(uid), 15, 60)
    with connect() as db:
        old = me(db, uid)
    if old["suspended"]:
        raise HTTPException(403, "Suspended account")
    if old["profile"] and old["profile"]["birthday"] != profile.birthday.isoformat():
        raise HTTPException(409, "Birthday changes require support.")
    # Older API clients may already have saved a geographic preference.
    # Editing unrelated fields in the web client must not reset that rule.
    if old["profile"]:
        for field in ("country", "countries", "age_bands"):
            if field not in profile.model_fields_set and field in old["profile"]:
                setattr(profile, field, old["profile"][field])
    try:
        vector = embed(profile)
    except Exception as exc:
        raise HTTPException(
            503, "Embedding model unavailable. Retry or turn off semantic matching."
        ) from exc
    with tx() as db:
        user = me(db, uid)
        if user["suspended"] or user["profile"] != old["profile"] or active(db, uid):
            raise HTTPException(409, "Profile changed or call in progress. Refresh and try again.")
        before = user["profile"] or {}
        if (
            before.get("feedback_consent")
            and not profile.feedback_consent
            or before.get("semantic_consent")
            and not profile.semantic_consent
        ):
            retire_models(db, uid)
        db.execute(
            """UPDATE accounts SET profile=%s,embedding=%s::vector,queued=NULL,wide_search=false WHERE id=%s""",
            (Jsonb(profile.model_dump(mode="json")), str(vector) if vector else None, uid),
        )
        redis().zrem(engine.ONLINE, str(uid))
        return me(db, uid)


class SearchFilters(Input):
    search_id: str = Field(min_length=1, max_length=40)
    wide: bool = Field(strict=True)


@app.post("/queue/filters")
def change_search(filters: SearchFilters, uid=Depends(auth.identity)):
    rate("queue:" + str(uid), 100, 60)
    return engine.tick(uid, filters=filters)


@app.post("/queue/{action}")
def queue(action: Literal["join", "poll", "leave", "recommend"], uid=Depends(auth.identity)):
    if action == "join" and not release.voice_enabled():
        raise HTTPException(503, "Voice calls are offline. Your guest searches are unchanged.")
    rate("queue:" + str(uid), 100, 60)
    return engine.tick(uid, action)


class Action(Input):
    action: Literal["accept", "skip", "end", "block", "report"]
    reason: str | None = Field(default=None, max_length=500)


@app.post("/calls/{sid}")
def respond(sid: UUID, data: Action, tasks: BackgroundTasks, uid=Depends(auth.identity)):
    result = engine.respond(uid, sid, data.action, data.reason if data.action == "report" else None)
    if data.action != "accept":
        tasks.add_task(voice.cleanup, sid)
    return result


@app.post("/calls/{sid}/token")
def token(sid: UUID, uid=Depends(auth.identity)):
    rate("token:" + str(uid), 20, 60)
    return asyncio.run(voice.issue(uid, sid))


@app.post("/calls/{sid}/connected")
def connected(sid: UUID, uid=Depends(auth.identity)):
    rate("connected:" + str(uid), 50, 60)
    return {"confirmed": asyncio.run(voice.confirm(uid, sid))}


class Feedback(Input):
    rating: int = Field(ge=1, le=5)
    positive: bool


@app.post("/calls/{sid}/feedback")
def feedback(sid: UUID, data: Feedback, uid=Depends(auth.identity)):
    with tx() as db:
        s = engine.participant(db, uid, sid)
        if not s["ended"] or not s["connected"] or s["ended"] < now(db) - 86400:
            raise HTTPException(409, "Feedback is available after a connected call for 24 hours.")
        result = db.execute(
            """UPDATE observations SET rating=%s,positive=%s WHERE session_id=%s AND actor=%s
            AND rating IS NULL RETURNING actor""",
            (data.rating, data.positive, sid, uid),
        ).fetchone()
        if not result:
            raise HTTPException(409, "Already submitted or consent missing.")
        return {"saved": True}


@app.get("/admin")
def dashboard(uid=Depends(auth.admin)):
    with connect() as db:
        rows = db.execute(
            "SELECT * FROM observations WHERE created>%s", (now(db) - 30 * 86400,)
        ).fetchall()
        models = db.execute(
            "SELECT id,trained_at,results FROM models ORDER BY trained_at DESC LIMIT 20"
        ).fetchall()
        return dict(metrics=learning.metrics(rows), models=models, config=policy(db))


def configure(db, uid, cfg):
    payload = Jsonb(cfg.model_dump())
    db.execute("UPDATE policy SET config=%s", (payload,))
    db.execute("INSERT INTO changes(actor,config) VALUES (%s,%s)", (uid, payload))


@app.put("/admin")
def update(config: Settings, uid=Depends(auth.admin)):
    with tx() as db:
        if config.model:
            try:
                model_id = UUID(config.model)
            except ValueError:
                raise HTTPException(422, "Invalid model ID") from None
            if not db.execute("SELECT 1 FROM models WHERE id=%s", (model_id,)).fetchone():
                raise HTTPException(404, "Unknown model")
        configure(db, uid, config)
    return config


@app.post("/admin/rollback")
def rollback(uid=Depends(auth.admin)):
    with tx() as db:
        config = policy(db)
        config.model = None
        config.percent = 0
        configure(db, uid, config)
        return config
