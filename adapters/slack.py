"""Slack adapter implementation."""
import urllib.request
import json
from .base import NotificationAdapter


class SlackAdapter(NotificationAdapter):
    def __init__(self, webhooks: dict):
        """webhooks: dict of channel_name -> webhook_url"""
        self.webhooks = webhooks

    def post(self, channel: str, message: str) -> None:
        webhook = self.webhooks.get(channel)
        if not webhook:
            raise ValueError(f"No webhook configured for channel: {channel}")
        payload = json.dumps({"text": message}).encode()
        req = urllib.request.Request(webhook, data=payload, headers={"Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=10)

    def respond(self, response_url: str, message: str) -> None:
        payload = json.dumps({"response_type": "in_channel", "text": message}).encode()
        req = urllib.request.Request(response_url, data=payload, headers={"Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=30)
