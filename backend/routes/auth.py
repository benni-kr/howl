import secrets
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models import LoginSession, Player, ReservedAlias
from backend.schemas import AliasRequest, LoginRequest, Registration
from backend.services.identity import (
    PRIVILEGED,
    Actor,
    current_session,
    issue,
    password_hash,
    privileged_secret,
    require,
    verify_token,
)

router = APIRouter()
player_only = require("player")


def reserve(db: Session, name: str, player_id: str):
    key = name.lower()
    normalized = key.replace("_", "").replace("-", "")
    if (
        not normalized
        or normalized.startswith(("guest", "admin", "evaluator"))
        or "alphawolf" in normalized
        or normalized in {"computer", "god", "anonymous", "system"}
    ):
        raise HTTPException(403, "Reserved system alias")
    existing = db.get(ReservedAlias, key)
    if existing is None:
        db.add(ReservedAlias(name=key, player_id=player_id))
    elif existing.player_id != player_id:
        raise HTTPException(409, "Name unavailable")
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "Name unavailable") from exc


@router.post("/guest")
def guest(response: Response, db: Session = Depends(get_db)):
    identifier = uuid4().hex
    return issue(db, response, Actor("guest:" + identifier, "guest", "Guest-" + identifier[:12]))


@router.post("/register")
def register(req: Registration, response: Response, db: Session = Depends(get_db)):
    salt = secrets.token_bytes(16)
    identifier = "player:" + uuid4().hex
    hashed = password_hash(req.password, salt)
    reserve(db, req.username, identifier)
    db.add(
        Player(
            id=identifier,
            login=req.username.lower(),
            alias=req.username,
            salt=salt,
            password_hash=hashed,
        )
    )
    return issue(db, response, Actor(identifier, "player", req.username))


@router.post("/login")
def login(req: LoginRequest, response: Response, db: Session = Depends(get_db)):
    name = req.username.lower()
    if name in PRIVILEGED:
        secret = privileged_secret(name)
        if secret and secrets.compare_digest(req.password.encode(), secret.encode()):
            return issue(
                db,
                response,
                Actor("service:" + name, name, "Admin" if name == "admin" else "Evaluator"),
            )
    else:
        player = db.scalar(select(Player).where(Player.login == name))
        hashed = password_hash(req.password, player.salt if player else bytes(16))
        if player and secrets.compare_digest(player.password_hash, hashed):
            return issue(db, response, Actor(player.id, "player", player.alias))
    raise HTTPException(401, "Invalid credentials")


@router.patch("/alias")
def rename(req: AliasRequest, actor: Actor = Depends(player_only), db: Session = Depends(get_db)):
    player = db.get_one(Player, actor.id, with_for_update=True)
    reserve(db, req.alias, actor.id)
    player.alias = req.alias
    db.commit()
    return Actor(actor.id, actor.role, req.alias)


@router.get("/me")
def me(actor: Actor = Depends(verify_token)):
    return actor


@router.post("/logout", status_code=204)
def logout(session: LoginSession = Depends(current_session), db: Session = Depends(get_db)):
    db.delete(session)
    db.commit()
