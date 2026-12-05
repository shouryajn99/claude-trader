"""Send a message to Discord if DISCORD_WEBHOOK_URL is set. Never raises."""
import json
import os
import urllib.request


def send(msg):
    url = os.environ.get("DISCORD_WEBHOOK_URL")
    if not url:
        return
    try:
        req = urllib.request.Request(
            url, data=json.dumps({"content": msg[:1900]}).encode(),
            headers={"Content-Type": "application/json", "User-Agent": "claude-trader"})
        urllib.request.urlopen(req, timeout=10).read()
    except Exception as e:  # a failed alert must never break trading
        print(f"(discord notify failed: {e})")
