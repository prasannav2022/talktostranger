import hashlib
import hmac
import os
import secrets
from threading import BoundedSemaphore
from typing import Literal
from uuid import UUID, uuid4

import httpx
from fastapi import Depends, HTTPException, Request, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import Field

from .db import connect, me, rate, redis, tx
from .ranking import Input

bearer = HTTPBearer(auto_error=False)
COOKIE = "vt_guest"
password_slots = BoundedSemaphore(1)


def client_address(request: Request):
    # Some development proxies omit the client address. Share a rate-limit
    # bucket in that case. Only production middleware sets public_client.
    return (
        getattr(request.state, "public_client", None)
        or (request.client and request.client.host)
        or "unknown"
    )


def guest_id(db, request):
    raw = request.cookies.get(COOKIE)
    if not raw or request.headers.get("X-VibeTalk") != "1":
        return None
    row = db.execute(
        "SELECT id FROM guests WHERE cookie_hash=%s AND expires>now()", (key(raw),)
    ).fetchone()
    return row["id"] if row else None


def guest(request: Request, response: Response):
    if request.headers.get("X-VibeTalk") != "1":
        raise HTTPException(403, "Use the VibeTalk web client")
    with tx() as db:
        uid = guest_id(db, request)
        if not uid:
            rate("guest:" + client_address(request), 30, 3600)
            uid = uuid4()
            secret = secrets.token_urlsafe(32)
            db.execute("INSERT INTO accounts(id) VALUES (%s)", (uid,))
            db.execute("INSERT INTO guests(id,cookie_hash) VALUES (%s,%s)", (uid, key(secret)))
            response.set_cookie(
                COOKIE,
                secret,
                max_age=180 * 86400,
                httponly=True,
                samesite="strict",
                secure=os.getenv("COOKIE_SECURE", "true").lower() != "false",
                path="/",
            )
        return me(db, uid)


def upgrade(db, request, response):
    uid = guest_id(db, request)
    if not uid:
        return None
    if db.execute("SELECT FROM busy WHERE person=%s", (uid,)).fetchone():
        raise HTTPException(409, "End the current match before signing up.")
    db.execute("UPDATE accounts SET queued=NULL,wide_search=false WHERE id=%s", (uid,))
    db.execute("DELETE FROM guests WHERE id=%s", (uid,))
    response.delete_cookie(COOKIE, path="/")
    return uid


def local():
    return os.environ.get("AUTH_MODE") == "local"


def key(token):
    return "vt:auth:" + hashlib.sha256(token.encode()).hexdigest()


class Login(Input):
    email: str = Field(max_length=250, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: str = Field(min_length=10, max_length=120)
    action: Literal["login", "register"]


def password_hash(password, salt):
    # Bound simultaneous 32 MiB scrypt allocations on small hosts.
    with password_slots:
        return hashlib.scrypt(password.encode(), salt=salt, n=2**15, r=8, p=2, maxmem=67108864).hex()


def login(data: Login, request: Request, response: Response):
    if not local():
        raise HTTPException(404)
    email = data.email.casefold()
    rate("login:" + client_address(request), 25, 60)
    rate("email:" + hashlib.sha256(email.encode()).hexdigest(), 10, 300)
    if data.action == "register":
        salt = secrets.token_bytes(16)
        hashed = salt.hex() + ":" + password_hash(data.password, salt)
        with tx() as db:
            uid = upgrade(db, request, response)
            if not uid:
                uid = uuid4()
                db.execute("INSERT INTO accounts(id) VALUES (%s)", (uid,))
            if not db.execute(
                "INSERT INTO local_login VALUES (%s,%s,%s) ON CONFLICT DO NOTHING RETURNING id",
                (email, hashed, uid),
            ).fetchone():
                raise HTTPException(409, "Email already registered")
    else:
        with connect() as db:
            row = db.execute("SELECT * FROM local_login WHERE email=%s", (email,)).fetchone()
        salt, digest = row["password_hash"].split(":") if row else ("00" * 16, "")
        if not hmac.compare_digest(password_hash(data.password, bytes.fromhex(salt)), digest):
            raise HTTPException(401, "Invalid credentials")
        uid = row["id"]
    token = secrets.token_urlsafe(32)
    redis().setex(key(token), 3600 * 8, str(uid))
    return {"token": token}


def identity(
    request: Request, response: Response, creds: HTTPAuthorizationCredentials | None = Depends(bearer)
):
    if not creds:
        with connect() as db:
            uid = guest_id(db, request)
        if uid is None:
            raise HTTPException(401, "Sign in or start a guest session.")
        return uid
    token = creds.credentials
    if local():
        uid = redis().get(key(token))
        if not uid:
            raise HTTPException(401, "Please sign in again.")
        return UUID(uid)
    # Supabase Auth verifies the token. Ignore all client-editable user metadata.
    try:
        res = httpx.get(
            os.environ["SUPABASE_URL"].rstrip("/") + "/auth/v1/user",
            headers={"apikey": os.environ["SUPABASE_ANON_KEY"], "Authorization": "Bearer " + token},
            timeout=5,
        )
    except httpx.HTTPError:
        raise HTTPException(503, "Authentication temporarily unavailable") from None
    if res.status_code != 200:
        raise HTTPException(401, "Please sign in again.")
    subject = UUID(res.json()["id"])
    with tx() as db:
        known = db.execute("SELECT person FROM identities WHERE subject=%s", (subject,)).fetchone()
        if known:
            return known["person"]
        uid = upgrade(db, request, response) if request.headers.get("X-Upgrade-Guest") == "1" else None
        if not uid:
            uid = uuid4()
            db.execute("INSERT INTO accounts(id) VALUES (%s)", (uid,))
        db.execute("INSERT INTO identities VALUES (%s,%s)", (subject, uid))
        return uid


def admin(uid=Depends(identity)):
    with connect() as db:
        actor = me(db, uid)
    if not actor or not actor["admin"] or actor["suspended"]:
        raise HTTPException(403, "Administrator access required")
    return uid
