from unittest.mock import patch

from backend.main import app
from backend.models import Issue
from backend.services import notification_service as notifications
from backend.services.request_policy import RequestPolicy


def test_preflight_limits_and_errors(client):
    path = "/api/auth/login"
    headers = {"Access-Control-Request-Method": "POST", "Origin": "https://unknown.invalid"}
    assert client.options(path, headers=headers).status_code == 400
    assert (
        client.options(path, headers=headers | {"Origin": "http://localhost:3000"}).status_code
        == 200
    )
    invalid = client.post(path, json={"password": "never-echo"})
    assert invalid.status_code == 422 and "never-echo" not in invalid.text
    for body in (b" " * 4097, iter([b" " * 4096, b"x"])):
        assert client.post(path, content=body).status_code == 413
    for _ in range(27):
        assert client.post(path, json={}).status_code == 422
    limited = client.post(path, json={})
    assert limited.status_code == 429 and limited.headers["retry-after"] == "60"


def test_window_is_per_client_and_expires():
    policy = RequestPolicy(app)
    with patch("backend.services.request_policy.time.monotonic", side_effect=[0, 59, 59, 60]):
        assert policy.permitted("a", "auth", 1)
        assert not policy.permitted("a", "auth", 1)
        assert policy.permitted("b", "auth", 1)
        assert policy.permitted("a", "auth", 1)


def test_webhook_is_private_and_host_restricted(monkeypatch, caplog):
    issue = Issue(id=123, description="@everyone private")
    with patch.object(notifications, "HTTPSConnection") as https:
        for host in ("http://discord.com", "https://discord.com.invalid"):
            monkeypatch.setenv("DISCORD_WEBHOOK_URL", host + "/api/webhooks/secret")
            notifications.send_discord_notification(issue)
        https.assert_not_called()
        monkeypatch.setenv("DISCORD_WEBHOOK_URL", "https://discord.com/api/webhooks/secret")
        https.return_value.getresponse.side_effect = ValueError("secret")
        notifications.send_discord_notification(issue)
        https.assert_called_once_with("discord.com", timeout=5)
        body = https.return_value.request.call_args.args[2]
        assert "123" in body and "private" not in body
        assert "secret" not in caplog.text
        https.return_value.close.assert_called_once()
