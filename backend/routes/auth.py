import secrets
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models import LoginSession, Player
from backend.names import player_name
from backend.schemas import LoginRequest, PlayerRequest
from backend.services.identity import (
    PRIVILEGED,
    Actor,
    current_session,
    issue,
    privileged_secret,
    verify_token,
)

router = APIRouter()


def player_for_name(db: Session, username: str) -> Player:
    """An open name identifies a shared set of scores. Only services have passwords."""
    try:
        alias = player_name(username)
    except ValueError as exc:
        raise HTTPException(403, "Reserved system alias") from exc
    key = alias.lower()
    lookup = select(Player).where(Player.login == key)
    player = db.scalar(lookup)
    if player is None:
        # Concurrent first visits share the winner's permanent ID and spelling.
        dialect = sqlite if db.get_bind().dialect.name == "sqlite" else postgresql
        db.execute(
            dialect.insert(Player)
            .values(id="player:" + uuid4().hex, login=key, alias=alias)
            .on_conflict_do_nothing(index_elements=[Player.login])
        )
        player = db.scalars(lookup).one()
    return player


@router.post("/player")
def play(req: PlayerRequest, response: Response, db: Session = Depends(get_db)):
    player = player_for_name(db, req.username)
    return issue(db, response, Actor(player.id, "player", player.alias))


@router.post("/guest")
def guest(response: Response, db: Session = Depends(get_db)):
    identifier = uuid4().hex
    return issue(db, response, Actor("guest:" + identifier, "guest", "Guest-" + identifier[:12]))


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
    raise HTTPException(401, "Invalid credentials")


@router.get("/me")
def me(actor: Actor = Depends(verify_token)):
    return actor


@router.post("/logout", status_code=204)
def logout(session: LoginSession = Depends(current_session), db: Session = Depends(get_db)):
    db.delete(session)
    db.commit()
