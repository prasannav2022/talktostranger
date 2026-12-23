import logging
from uuid import uuid4

from fastapi import HTTPException
from psycopg.types.json import Jsonb

from .db import active, me, now, policy, redis, tx
from .learning import rerank
from .ranking import Profile, compatible, factors, score, threshold

LEASE = 25
COOLDOWN = 24 * 3600
ONLINE = "vt:online"


def availability(db, t):
    ids = redis().zrangebyscore(ONLINE, f"({t - LEASE}", "+inf")
    if not ids:
        return 0
    return db.execute(
        """SELECT count(*) AS online FROM matching_accounts
        WHERE queued IS NOT NULL AND adult AND NOT suspended AND id=ANY(%s::uuid[])
        AND NOT EXISTS (SELECT FROM busy WHERE person=matching_accounts.id)""",
        (ids,),
    ).fetchone()["online"]


def search_profile(profile, wide):
    if not wide:
        return profile
    # Clear only the three quick filters, never profile limits, topics or language.
    return profile.model_copy(update=dict(age_bands=[], genders=[], countries=[]))


def ensure(user):
    if not user or user["suspended"] or not user["adult"] or not user["profile"]:
        raise HTTPException(403, "A valid 18+ profile in good standing is required.")
    return Profile(**user["profile"])


def participant(db, uid, sid):
    call = db.execute("SELECT * FROM sessions WHERE id=%s AND %s IN (a,b)", (sid, uid)).fetchone()
    if not call:
        raise HTTPException(404, "No such match")
    return call


def peer(call, uid):
    return call["b"] if call["a"] == uid else call["a"]


def finish(db, sid, t):
    db.execute(
        "UPDATE sessions SET ended=%s,cleanup=live IS NOT NULL WHERE id=%s AND ended IS NULL", (t, sid)
    )
    db.execute("DELETE FROM busy WHERE session_id=%s", (sid,))


def sweep(db, t):
    expired = db.execute(
        """SELECT DISTINCT s.id FROM sessions s JOIN busy b ON b.session_id=s.id
        JOIN matching_accounts u ON u.id=b.person WHERE s.deadline<=%s OR b.seen<=%s OR u.suspended OR NOT u.adult""",
        (t, t - LEASE),
    )
    for row in expired:
        finish(db, row["id"], t)


def candidates(db, uid, a, t, waiting):
    online = redis().zrangebyscore(ONLINE, f"({t - LEASE}", "+inf")
    if not online:
        return []
    # Build a hard-eligible pool before invoking either ranker. Cosine via pgvector.
    rows = db.execute(
        """
    SELECT p.id,p.profile,p.queued,p.wide_search, 1-(p.embedding <=> u.embedding) AS cosine,
      ratings.total,ratings.n
    FROM matching_accounts p CROSS JOIN accounts u
    CROSS JOIN LATERAL (SELECT coalesce(sum(rating),0) AS total,count(rating) AS n
        FROM observations WHERE peer=p.id AND rating IS NOT NULL) ratings
    WHERE u.id=%s AND p.id<>u.id AND p.id=ANY(%s::uuid[]) AND p.adult AND NOT p.suspended
      AND (cardinality(%s::text[])=0 OR p.profile->>'country'=ANY(%s::text[]))
      AND (p.wide_search OR coalesce(jsonb_array_length(p.profile->'countries'),0)=0
           OR (p.profile->'countries') ? (u.profile->>'country'))
      AND p.queued IS NOT NULL AND NOT EXISTS(SELECT FROM busy WHERE person=p.id)
      AND NOT EXISTS(SELECT FROM safety WHERE (actor=u.id AND target=p.id) OR (actor=p.id AND target=u.id))
      AND NOT EXISTS(SELECT FROM sessions WHERE least(a,b)=least(p.id,u.id)
            AND greatest(a,b)=greatest(p.id,u.id) AND created>%s)
    ORDER BY p.queued,p.id""",
        (uid, online, a.countries, a.countries, t - COOLDOWN),
    )
    eligible = []
    for row in rows:
        b = search_profile(Profile(**row["profile"]), row["wide_search"])
        wb = max(0, t - row["queued"])
        lang = compatible(a, b, waiting, wb)
        if lang:
            eligible.append((row, b, wb, lang))
    return eligible


def ranked(db, uid, a, t, waiting):
    config = policy(db)
    pool = candidates(db, uid, a, t, waiting)
    trial = config.percent and uid.int % 100 < config.percent
    results = []
    for row, b, wb, lang in pool:
        features = factors(a, b, lang, row["cosine"], row["total"], row["n"], wb)
        results.append(
            dict(
                id=row["id"],
                profile=b,
                lang=lang,
                wait=wb,
                features=features,
                score=score(features, config.weights),
                cosine=row["cosine"],
            )
        )
    arm = "weighted"
    if trial and results:
        try:
            values = rerank(
                db, config.model, [r["features"] for r in results], {r["lang"] for r in results}
            )
            for r, value in zip(results, values, strict=True):
                r["model_score"] = float(value)
            arm = "lightgbm"
        except Exception:
            logging.exception("Model scoring failed, using weighted baseline")
    results.sort(key=lambda r: r["model_score"] if arm == "lightgbm" else r["score"], reverse=True)
    return results, config, arm


def reserve(db, uid, a, t, waiting):
    results, cfg, arm = ranked(db, uid, a, t, waiting)
    if not results:
        return None
    # Revalidate leases at the point of assignment, including after a cold model load.
    # A single Redis round trip also handles expired top-ranked candidates.
    scores = redis().pipeline(transaction=False)
    scores.zscore(ONLINE, str(uid))
    for result in results:
        scores.zscore(ONLINE, str(result["id"]))
    mine, *leases = scores.execute()
    t = now(db)
    if (mine or 0) <= t - LEASE:
        return None
    match = next((r for r, lease in zip(results, leases, strict=True) if (lease or 0) > t - LEASE), None)
    if not match:
        return None
    bid = match["id"]
    b = match["profile"]
    lang = match["lang"]
    sid = uuid4()
    db.execute(
        "INSERT INTO sessions(id,a,b,lang,created,deadline) VALUES (%s,%s,%s,%s,%s,%s)",
        (sid, uid, bid, lang, t, t + 45),
    )
    db.execute("INSERT INTO busy VALUES (%s,%s,%s),(%s,%s,%s)", (uid, sid, t, bid, sid, t))
    db.execute("UPDATE accounts SET queued=NULL,wide_search=false WHERE id IN (%s,%s)", (uid, bid))
    redis().zrem(ONLINE, str(uid), str(bid))
    if a.feedback_consent and b.feedback_consent:
        repeated = db.execute(
            """SELECT EXISTS(SELECT FROM sessions WHERE least(a,b)=least(%s::uuid,%s::uuid)
            AND greatest(a,b)=greatest(%s::uuid,%s::uuid) AND connected IS NOT NULL) AS found""",
            (uid, bid, uid, bid),
        ).fetchone()["found"]
        ratings = db.execute(
            "SELECT coalesce(sum(rating),0) total,count(rating) n FROM observations WHERE peer=%s",
            (uid,),
        ).fetchone()
        reverse = factors(b, a, lang, match["cosine"], ratings["total"], ratings["n"], waiting)
        for actor, other, features, wait in [
            (uid, bid, match["features"], waiting),
            (bid, uid, reverse, match["wait"]),
        ]:
            db.execute(
                """INSERT INTO observations(session_id,actor,peer,lang,arm,model,weights,features,waited,created,repeated)
                VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                (
                    sid,
                    actor,
                    other,
                    lang,
                    arm,
                    cfg.model,
                    Jsonb(cfg.weights),
                    Jsonb(features),
                    wait,
                    t,
                    repeated,
                ),
            )
    return active(db, uid)


def describe(db, call, uid, t):
    other = me(db, peer(call, uid))
    return dict(
        state="live" if call["live"] else "offer",
        id=call["id"],
        name=other["profile"]["name"],
        lang=call["lang"],
        accepted=call["accepted_a"] if uid == call["a"] else call["accepted_b"],
        expires=max(0, int(call["deadline"] - t)),
        started=call["live"],
        feedback=db.execute(
            "SELECT 1 FROM observations WHERE actor=%s AND session_id=%s", (uid, call["id"])
        ).fetchone()
        is not None,
    )


def tick(uid, action="poll", *, filters=None):
    with tx() as db:
        t = now(db)
        sweep(db, t)
        user = me(db, uid)
        a = ensure(user)
        call = active(db, uid)
        if call:
            if action == "recommend":
                raise HTTPException(409, "Finish the current match before requesting suggestions.")
            db.execute("UPDATE busy SET seen=%s WHERE person=%s", (t, uid))
            return describe(db, call, uid, t)
        if action == "leave":
            db.execute("UPDATE accounts SET queued=NULL,wide_search=false WHERE id=%s", (uid,))
            redis().zrem(ONLINE, str(uid))
            return {"state": "idle"}
        if action == "recommend":
            if user["guest"] and user["remaining"] == 0:
                raise HTTPException(402, "Sign up to continue after five guest searches.")
            results, _, _ = ranked(db, uid, a, t, 0)
            return [
                {
                    "name": r["profile"].name,
                    "lang": r["lang"],
                    "shared": sorted(set(a.interests) & set(r["profile"].interests)),
                }
                for r in results[:5]
            ]
        last = redis().zscore(ONLINE, str(uid))
        joined = user["queued"]
        wide = user["wide_search"]
        if joined is None or not last or last <= t - LEASE:
            if action != "join":
                return {"state": "idle"}
            if (
                user["guest"]
                and not db.execute(
                    """UPDATE guests SET searches=searches+1
                 WHERE id=%s AND searches<5 RETURNING id""",
                    (uid,),
                ).fetchone()
            ):
                raise HTTPException(402, "Sign up to continue after five guest searches.")
            joined = t
            wide = False
            db.execute("UPDATE accounts SET queued=%s,wide_search=false WHERE id=%s", (joined, uid))
        if filters is not None:
            if filters.search_id != str(joined):
                raise HTTPException(409, "Search changed. Refresh and try again.")
            wide = filters.wide
            db.execute("UPDATE accounts SET wide_search=%s WHERE id=%s", (wide, uid))
        a = search_profile(a, wide)
        redis().zremrangebyscore(ONLINE, "-inf", t - LEASE)
        redis().zadd(ONLINE, {str(uid): t})
        waiting = max(0, t - joined)
        call = reserve(db, uid, a, t, waiting)
        if call:
            return describe(db, call, uid, t)
        return dict(
            state="waiting",
            wait=int(waiting),
            required_overlap=threshold(a, waiting),
            search_id=str(joined),
            wide=wide,
            others_waiting=max(0, availability(db, t) - 1),
        )


def respond(uid, sid, action, reason=None):
    with tx() as db:
        t = now(db)
        sweep(db, t)
        call = participant(db, uid, sid)
        other = peer(call, uid)
        if action in ("block", "report"):
            db.execute(
                """INSERT INTO safety VALUES(%s,%s,%s,%s,%s)
                ON CONFLICT(actor,target,kind) DO UPDATE SET reason=excluded.reason,session_id=excluded.session_id""",
                (uid, other, action, reason, sid),
            )
            current = active(db, uid)
            if current and other == peer(current, uid):
                finish(db, current["id"], t)
            db.execute(
                "UPDATE observations SET blocked=blocked OR %s,reported=reported OR %s WHERE session_id=%s AND actor=%s",
                (action == "block", action == "report", sid, uid),
            )
            return {"state": "idle"}
        if call["ended"]:
            return {"state": "idle"}
        if action in ("end", "skip"):
            if action == "skip":
                db.execute(
                    "UPDATE observations SET skipped=true WHERE session_id=%s AND actor=%s", (sid, uid)
                )
            finish(db, sid, t)
            return {"state": "idle"}
        ensure(me(db, uid))
        ensure(me(db, other))
        db.execute(
            """UPDATE sessions SET accepted_a=accepted_a OR a=%s,accepted_b=accepted_b OR b=%s WHERE id=%s""",
            (uid, uid, sid),
        )
        if db.execute(
            """UPDATE sessions SET live=%s,deadline=%s WHERE id=%s AND live IS NULL
            AND accepted_a AND accepted_b RETURNING id""",
            (t, t + 7200, sid),
        ).fetchone():
            db.execute("UPDATE observations SET accepted=true WHERE session_id=%s", (sid,))
        return describe(db, active(db, uid), uid, t)
