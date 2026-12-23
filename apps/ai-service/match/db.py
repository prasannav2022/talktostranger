import os
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from redis import Redis

from .ranking import DEFAULT, Settings


def connect():
    return psycopg.connect(os.environ["DATABASE_URL"], row_factory=dict_row, connect_timeout=5)


def init():
    with connect() as db:
        db.execute((Path(__file__).parents[1] / "schema.sql").read_text())
        db.execute(
            "INSERT INTO policy(config) VALUES (%s) ON CONFLICT DO NOTHING",
            (Jsonb(Settings(weights=DEFAULT).model_dump()),),
        )


@lru_cache
def redis():
    return Redis.from_url(
        os.environ["REDIS_URL"], decode_responses=True, socket_timeout=3, socket_connect_timeout=3
    )


@contextmanager
def tx():
    # Single short critical section across API workers. No media or ML network calls here.
    with connect() as db:
        db.execute("SET LOCAL lock_timeout='5s'")
        db.execute("SELECT pg_advisory_xact_lock(73829143)")
        yield db


def now(db):
    return db.execute("SELECT extract(epoch FROM clock_timestamp())::float AS t").fetchone()["t"]


def policy(db):
    return Settings(**db.execute("SELECT config FROM policy").fetchone()["config"])


def me(db, uid):
    return db.execute(
        """SELECT a.id,profile,adult,suspended,admin,queued,wide_search,g.id IS NOT NULL AS guest,
       5-g.searches AS remaining FROM matching_accounts a LEFT JOIN guests g ON g.id=a.id WHERE a.id=%s""",
        (uid,),
    ).fetchone()


def active(db, uid):
    return db.execute(
        "SELECT s.* FROM busy u JOIN sessions s ON s.id=u.session_id WHERE person=%s", (uid,)
    ).fetchone()


def rate(key, limit, seconds):
    from fastapi import HTTPException

    count = redis().eval(
        """
    local n = redis.call('incr',KEYS[1])
    if n==1 then redis.call('expire',KEYS[1],ARGV[1]) end
    return n""",
        1,
        "vt:limit:" + key,
        seconds,
    )
    if count > limit:
        raise HTTPException(429, "Too many requests. Try again shortly.")
