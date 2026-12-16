"""
title: Paperhug image hand-off
description: Saves images attached in a chat for the paperhug tool and replaces them with a text note, so text-only models do not reject the message.
version: 0.1.0
"""

import base64
import hashlib
import re
from pathlib import Path

from pydantic import BaseModel, Field

IMAGE_DIR = Path("/app/backend/data/cache/paperhug-images")
DATA_URL = re.compile(r"^data:(image/[a-z0-9.+-]+);base64,(.+)$", re.I | re.S)


def stash_image(url: str) -> str | None:
    """Save a data-URL image once and return its short id, or None if it is not one."""
    match = DATA_URL.match(url or "")
    if not match:
        return None
    raw = base64.b64decode(match.group(2))
    image_id = "img-" + hashlib.sha256(raw).hexdigest()[:16]
    IMAGE_DIR.mkdir(parents=True, exist_ok=True)
    path = IMAGE_DIR / image_id
    if not path.exists():
        path.write_bytes(raw)
    return image_id


def replace_images(messages: list) -> int:
    count = 0
    for message in messages:
        content = message.get("content")
        if not isinstance(content, list):
            continue
        parts = []
        for part in content:
            if isinstance(part, dict) and part.get("type") == "image_url":
                url = part.get("image_url", {})
                url = url.get("url") if isinstance(url, dict) else url
                image_id = stash_image(url)
                count += 1
                note = (f"[Attached image, id {image_id}. On a card it can go on the front (cover_image_id) or inside next to the message (inside_image_id), whichever the user asked for.]"
                        if image_id else "[Attached image that could not be read.]")
                parts.append({"type": "text", "text": note})
            else:
                parts.append(part)
        message["content"] = parts
    return count


class Filter:
    class Valves(BaseModel):
        priority: int = Field(-100, description="Run before other filters such as the context compactor")

    def __init__(self):
        self.valves = self.Valves()

    async def inlet(self, body: dict, __user__: dict | None = None) -> dict:
        replace_images(body.get("messages", []))
        return body

