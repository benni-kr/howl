import os
import sqlite3
from contextlib import closing

import pytest

CREDENTIALS = {"username": "PlayerOne", "password": "this is a test passphrase"}
ISSUE = {"type": "Bug", "description": "Example report"}


def session(client, role):
    if role == "guest":
        response = client.post("/api/auth/guest")
    elif role == "player":
        response = client.post("/api/auth/register", json=CREDENTIALS)
    else:
        response = client.post(
            "/api/auth/login",
            json={
                "username": role,
                "password": os.environ["AUTH_SECRET" if role == "admin" else "EVALUATOR_SECRET"],
            },
        )
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    body = response.json()
    assert body["actor"]["role"] == role
    return {"Authorization": "Bearer " + body["token"]}


def test_session_renewal_expiry_logout(client, tmp_path):
    headers = session(client, "player")
    before = client.get("/api/auth/me", headers=headers).json()
    assert (
        client.post("/api/auth/login", json=CREDENTIALS | {"password": "wrong"}).status_code == 401
    )
    renewed = client.post("/api/auth/login", json=CREDENTIALS).json()
    assert renewed["actor"] == before and renewed["token"] not in headers["Authorization"]
    assert client.post("/api/auth/logout", headers=headers).status_code == 204
    assert client.get("/api/auth/me", headers=headers).status_code == 401
    with closing(sqlite3.connect(tmp_path / "api.db")) as db:
        assert db.execute("SELECT digest FROM login_sessions").fetchall() != [(renewed["token"],)]
        assert CREDENTIALS["password"] not in str(db.execute("SELECT * FROM players").fetchall())
        db.execute("UPDATE login_sessions SET expires_at=1")
        db.commit()
    assert (
        client.get(
            "/api/auth/me", headers={"Authorization": "Bearer " + renewed["token"]}
        ).status_code
        == 401
    )


def test_no_shared_bearer_or_default_login(client, monkeypatch):
    for key in [
        "howl-guest",
        "howl2026",
        os.environ["AUTH_SECRET"],
        os.environ["EVALUATOR_SECRET"],
    ]:
        assert (
            client.get("/api/leaderboard", headers={"Authorization": "Bearer " + key}).status_code
            == 401
        )
    for secret in (
        "",
        "howl2026",
        " " * 24,
        "your_super_secret_password_here",
        os.environ["EVALUATOR_SECRET"],
    ):
        monkeypatch.setenv("AUTH_SECRET", secret)
        assert (
            client.post(
                "/api/auth/login", json={"username": "admin", "password": secret or "howl2026"}
            ).status_code
            == 401
        )
    assert (
        client.post("/api/auth/register", json=CREDENTIALS | {"role": "admin"}).status_code == 422
    )
    assert (
        client.post("/api/auth/register", json=CREDENTIALS | {"password": "short"}).status_code
        == 422
    )


def test_name_ownership(player):
    original = player.get("/api/auth/me").json()
    for alias in (
        "admin",
        "Admin",
        "god",
        "AlphaWolf2",
        "my_Alpha_Wolf",
        "computer",
        "Guest-12",
        "evaluator",
    ):
        assert player.patch("/api/auth/alias", json={"alias": alias}).status_code == 403
    assert player.patch("/api/auth/alias", json={"alias": "NewName"}).json() == original | {
        "alias": "NewName"
    }
    for taken in ("humanhero", "NEWNAME"):
        assert (
            player.post("/api/auth/register", json=CREDENTIALS | {"username": taken}).status_code
            == 409
        )
    assert player.get("/api/auth/me").json()["alias"] == "NewName"


@pytest.mark.parametrize("role", ["anonymous", "guest", "player", "admin", "evaluator"])
def test_permissions(client, role):
    headers = {} if role == "anonymous" else session(client, role)
    auth = 401 if not headers else 200
    for path in (
        "leaderboard",
        "leaderboard/matrix",
        "leaderboard/top_solvers",
        "leaderboard/grid/2/2",
        "solution/2/2",
    ):
        assert client.get("/api/" + path, headers=headers).status_code == auth
    assert (
        client.post("/api/check_shapes", headers=headers, json={"subgraphs": []}).status_code
        == auth
    )
    allowed = 403 if role == "evaluator" else auth
    assert client.get("/api/issues/", headers=headers).status_code == allowed
    report = client.post("/api/issues/", headers=headers, json=ISSUE)
    assert report.status_code == allowed
    if allowed == 200:
        assert (
            report.json()["created_by"]
            == client.get("/api/auth/me", headers=headers).json()["alias"]
        )
        assert (
            client.post(
                "/api/issues/", headers=headers, json=ISSUE | {"created_by": "admin"}
            ).status_code
            == 422
        )
    moderation = 200 if role == "admin" else 403 if headers else 401
    changed = client.patch("/api/issues/1", headers=headers, json={"status": "closed"})
    assert changed.status_code == moderation
    if role == "admin":
        assert changed.json()["last_changed_by"] == "Admin"
        assert (
            client.patch(
                "/api/issues/1", headers=headers, json={"last_changed_by": "Fake"}
            ).status_code
            == 422
        )
    assert client.delete("/api/issues/1", headers=headers).status_code == moderation
    assert client.patch(
        "/api/auth/alias", headers=headers, json={"alias": "Renamed"}
    ).status_code == (200 if role == "player" else 403 if headers else 401)
