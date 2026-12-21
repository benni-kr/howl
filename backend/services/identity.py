"""Only the server chooses actor IDs, roles and session lifetimes."""

import hashlib
import os
import secrets
import time
from dataclasses import dataclass
from threading import BoundedSemaphore
from typing import Callable

from fastapi import Depends, HTTPException, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import delete
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models import LoginSession, Player

PRIVILEGED = {"admin": "AUTH_SECRET", "evaluator": "EVALUATOR_SECRET"}
SESSION_SECONDS = {"admin": 3600, "evaluator": 3600, "player": 86400, "guest": 28800}
bearer = HTTPBearer(auto_error=False)
password_slots = BoundedSemaphore(2)


@dataclass(frozen=True)
class Actor:
    id: str
    role: str
    alias: str


def password_hash(password: str, salt: bytes) -> bytes:
    # scrypt parameters belong to this schema. Version the field before changing them.
    if not password_slots.acquire(blocking=False):
        raise HTTPException(429, "Login busy. Please retry.")
    try:
        return hashlib.scrypt(
            password.encode(), salt=salt, n=2**15, r=8, p=3, dklen=32, maxmem=64 * 1024 * 1024
        )
    finally:
        password_slots.release()


def privileged_secret(role: str) -> str | None:
    value = os.getenv(PRIVILEGED[role], "")
    # Older checkouts shipped this example value. It passes a length check alone.
    if value == "your_super_secret_password_here" or len(value.strip()) < 24:
        return None
    if any(os.getenv(key) == value for other, key in PRIVILEGED.items() if other != role):
        return None
    return value


def digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def issue(db: Session, response: Response, actor: Actor):
    token = secrets.token_urlsafe(32)
    now = int(time.time())
    expires = now + SESSION_SECONDS[actor.role]
    db.execute(delete(LoginSession).where(LoginSession.expires_at <= now))
    db.add(
        LoginSession(digest=digest(token), role=actor.role, actor_id=actor.id, expires_at=expires)
    )
    db.commit()
    response.headers["Cache-Control"] = "no-store"
    return {"token": token, "expires_at": expires, "actor": actor}


def current_session(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> LoginSession:
    record = db.get(LoginSession, digest(credentials.credentials)) if credentials else None
    if not record or record.expires_at <= time.time() or record.role not in SESSION_SECONDS:
        raise HTTPException(401, "Sign in again", headers={"WWW-Authenticate": "Bearer"})
    return record


def verify_token(
    session: LoginSession = Depends(current_session), db: Session = Depends(get_db)
) -> Actor:
    role = session.role
    if role == "player":
        player = db.get(Player, session.actor_id)
        if not player:
            raise HTTPException(401, "Unknown account")
        alias = player.alias
    elif role == "guest":
        alias = "Guest-" + session.actor_id.split(":")[-1][:12]
    else:
        if not privileged_secret(role):
            raise HTTPException(401, "Account disabled")
        alias = "Admin" if role == "admin" else "Evaluator"
    return Actor(session.actor_id, role, alias)


def require(*roles: str) -> Callable[..., Actor]:
    def check(actor: Actor = Depends(verify_token)) -> Actor:
        if actor.role not in roles:
            raise HTTPException(403, "Permission denied")
        return actor

    return check
