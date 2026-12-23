import asyncio
import logging
import os
from datetime import timedelta

from fastapi import HTTPException
from livekit import api

from .db import connect, now, tx
from .engine import participant, sweep


def room(sid):
    return "vt-" + str(sid)


def check(uid, sid):
    with tx() as db:
        sweep(db, now(db))
        s = participant(db, uid, sid)
        if not s["live"] or s["ended"]:
            raise HTTPException(409, "A mutually accepted active call is required.")
        return s


async def issue(uid, sid):
    check(uid, sid)
    try:
        async with api.LiveKitAPI() as lk:
            await lk.room.create_room(
                api.CreateRoomRequest(
                    name=room(sid), max_participants=2, empty_timeout=60, departure_timeout=15
                )
            )
    except Exception as exc:
        raise HTTPException(503, "Voice service unavailable. Retry or end the call.") from exc
    check(uid, sid)
    grants = api.VideoGrants(
        room_join=True,
        room=room(sid),
        can_publish=True,
        can_publish_sources=["microphone"],
        can_subscribe=True,
        can_publish_data=False,
    )
    token = (
        api.AccessToken()
        .with_identity(str(uid))
        .with_ttl(timedelta(seconds=45))
        .with_grants(grants)
        .to_jwt()
    )
    return dict(url=os.environ.get("LIVEKIT_PUBLIC_URL") or os.environ["LIVEKIT_URL"], token=token)


async def confirm(uid, sid):
    s = check(uid, sid)
    if s["connected"]:
        return True
    async with api.LiveKitAPI() as lk:
        response = await lk.room.list_participants(api.ListParticipantsRequest(room=room(sid)))
    identities = {p.identity for p in response.participants if p.state == api.ParticipantInfo.ACTIVE}
    if identities != {str(s["a"]), str(s["b"])}:
        return False
    with tx() as db:
        if db.execute(
            "UPDATE sessions SET connected=coalesce(connected,%s) WHERE id=%s AND ended IS NULL RETURNING id",
            (now(db), sid),
        ).fetchone():
            db.execute("UPDATE observations SET connected=true WHERE session_id=%s", (sid,))
            return True
    return False


async def cleanup(sid):
    with connect() as db:
        if not db.execute("SELECT FROM sessions WHERE id=%s AND cleanup", (sid,)).fetchone():
            return
    try:
        async with api.LiveKitAPI() as lk:
            await lk.room.delete_room(api.DeleteRoomRequest(room=room(sid)))
    except api.TwirpError as e:
        if e.code != "not_found":
            raise
    with connect() as db:
        db.execute("UPDATE sessions SET cleanup=false WHERE id=%s", (sid,))


def maintenance():
    with tx() as db:
        t = now(db)
        sweep(db, t)
        db.execute(
            "DELETE FROM observations WHERE created<%s",
            (t - 86400 * int(os.getenv("RETENTION_DAYS", "90")),),
        )
        pending = db.execute("SELECT id FROM sessions WHERE cleanup ORDER BY ended LIMIT 50").fetchall()
    for row in pending:
        try:
            asyncio.run(cleanup(row["id"]))
        except Exception:
            logging.warning("Room cleanup pending for %s", row["id"])
