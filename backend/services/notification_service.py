"""Notify the configured Discord channel without leaking credentials to logs."""

import json
import logging
import os
from http.client import HTTPSConnection
from urllib.parse import urlsplit

from backend.models import Issue

logger = logging.getLogger(__name__)


def send_discord_notification(issue: Issue, is_reopen: bool = False):
    url = os.getenv("DISCORD_WEBHOOK_URL")
    if not url:
        return
    try:
        endpoint = urlsplit(url)
        if (
            endpoint.scheme != "https"
            or endpoint.netloc != "discord.com"
            or not endpoint.path.startswith("/api/webhooks/")
            or endpoint.query
            or endpoint.fragment
        ):
            logger.warning("Invalid Discord notification endpoint")
            return
        event = "Issue reopened" if is_reopen else "New issue"
        # Never forward user-entered descriptions, aliases or replay references.
        data = {"content": f"{event} #{issue.id} in HOWL", "allowed_mentions": {"parse": []}}
        connection = HTTPSConnection("discord.com", timeout=5)
        try:
            connection.request(
                "POST", endpoint.path, json.dumps(data), {"Content-Type": "application/json"}
            )
            if connection.getresponse().status not in (200, 204):
                logger.warning("Discord notification was declined")
        finally:
            connection.close()
    except Exception:
        logger.warning("Discord notification failed")
