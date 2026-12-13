"""Offline self-check for deploy/openwebui/household_context_compactor.py.

Uses a stubbed summary model, so it needs no Open WebUI, network, or pydantic.
Run: python3 scripts/validate-context-compactor.py
"""

import asyncio
import sys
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

source = Path(__file__).resolve().parent.parent / "deploy/openwebui/household_context_compactor.py"
namespace: dict = {}
exec(compile(source.read_text(encoding="utf-8"), str(source), "exec"), namespace)
Filter = namespace["Filter"]

calls: list[str] = []


async def fake_completion(self, request, instructions, transcript):
    calls.append(transcript[:40])
    return f"SUMMARY({len(transcript)})"


def make_filter():
    instance = Filter()
    instance.valves.trigger_tokens = 3000
    instance.valves.recent_token_budget = 1000
    instance.valves.chunk_characters = 6000
    return instance


def chat(turns, tool_turn=False, last="latest question"):
    messages = [{"role": "system", "content": "sys"}]
    for turn in range(turns):
        messages.append({"role": "user", "content": f"q{turn} " + "x" * 600})
        if tool_turn:
            messages.append({"role": "assistant", "content": "", "tool_calls": [{"id": f"c{turn}"}]})
            messages.append({"role": "tool", "content": "r" * 2000, "tool_call_id": f"c{turn}"})
        messages.append({"role": "assistant", "content": f"a{turn} " + "y" * 1500})
    messages.append({"role": "user", "content": last})
    return messages


Filter._completion = fake_completion
compactor = make_filter()


def run(body, instance=compactor):
    return asyncio.run(instance._compact(body, None, None))


short = chat(2)
assert run({"messages": list(short)})["messages"] == short and not calls, "below trigger must be untouched"

out = run({"messages": chat(12)})["messages"]
assert out[0]["content"] == "sys", "system prompt must stay first"
assert "<conversation_summary>" in out[1]["content"], "summary must be inserted"
assert out[-1]["content"] == "latest question", "newest user message must stay verbatim"
first = len(calls)
assert first >= 1

grown = chat(12)
grown[-1:] = [
    {"role": "user", "content": "latest question"},
    {"role": "assistant", "content": "ok"},
    {"role": "user", "content": "next"},
]
run({"messages": grown})
assert len(calls) == first, "next turn must reuse the cached summary"

run({"messages": chat(30)})
assert len(calls) > first and calls[first].startswith("EARLIER SUMMARY"), "must extend, not restart"

out = run({"messages": chat(10, tool_turn=True)})["messages"]
assert out[2]["role"] != "tool", "recent turns must not start with an orphaned tool result"

assert run({"messages": chat(12), "task": "title_generation"})["messages"] == chat(12), "tasks are skipped"


async def broken(self, *args):
    raise RuntimeError("model unavailable")


Filter._completion = broken
original = chat(12)
assert run({"messages": list(original)}, make_filter())["messages"] == original, "failure keeps history"

print("context compactor validation passed")
