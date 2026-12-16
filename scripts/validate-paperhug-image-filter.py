"""Offline self-check for deploy/openwebui/paperhug_image_filter.py.

Needs no Open WebUI or pydantic. Run: python3 scripts/validate-paperhug-image-filter.py
"""

import asyncio
import base64
import re
import sys
import tempfile
import types
from pathlib import Path

if "pydantic" not in sys.modules:
    try:
        import pydantic  # noqa: F401
    except ImportError:  # minimal stand-in: Valves only needs defaults
        stub = types.ModuleType("pydantic")
        stub.BaseModel = object
        stub.Field = lambda default=None, **_: default
        sys.modules["pydantic"] = stub

source = Path(__file__).resolve().parent.parent / "deploy/openwebui/paperhug_image_filter.py"
namespace: dict = {}
exec(compile(source.read_text(encoding="utf-8"), str(source), "exec"), namespace)
image_dir = Path(tempfile.mkdtemp())
namespace["IMAGE_DIR"] = image_dir

raw = b"\x89PNG not really"
url = "data:image/png;base64," + base64.b64encode(raw).decode()
body = {"messages": [
    {"role": "user", "content": [{"type": "text", "text": "use this"}, {"type": "image_url", "image_url": {"url": url}}]},
    {"role": "assistant", "content": "ok"},
    {"role": "user", "content": [{"type": "image_url", "image_url": "https://example.invalid/x.png"}]},
]}
body = asyncio.run(namespace["Filter"]().inlet(body))
messages = body["messages"]

note = messages[0]["content"][1]["text"]
image_id = re.search(r"img-[0-9a-f]{16}", note).group(0)
assert (image_dir / image_id).read_bytes() == raw, "image saved under its id"
assert messages[1]["content"] == "ok", "plain text messages untouched"
assert "could not be read" in messages[2]["content"][0]["text"], "non-data images replaced too"
assert not any(p.get("type") == "image_url" for m in messages if isinstance(m["content"], list) for p in m["content"])
asyncio.run(namespace["Filter"]().inlet({"messages": [{"role": "user", "content": [{"type": "image_url", "image_url": {"url": url}}]}]}))
assert len(list(image_dir.iterdir())) == 1, "same image stored once"
print("paperhug image filter validation passed")
