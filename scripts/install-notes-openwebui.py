# Installs the household notes tool into Open WebUI and switches models to it.
# Run inside the Open WebUI container (see docs/notes.md):
#   python3 install-notes-openwebui.py --tool /tmp/household_notes_tool.py \
#     --group "Household" --exclude image-gen
# Each model with Open WebUI settings gets the tool, and Open WebUI's built-in note tools are
# turned off for it, so notes appear formatted in the chat. Re-running is safe.
import argparse
import asyncio
import sqlite3

from open_webui.models.models import ModelForm, Models
from open_webui.models.tools import ToolForm, ToolMeta, Tools
from open_webui.utils.plugin import load_tool_module_by_id, replace_imports
from open_webui.utils.tools import get_tool_specs

TOOL_ID = "household_notes"


async def main(args):
    db = sqlite3.connect(args.db)
    admin = db.execute("select id from user where role='admin' order by created_at limit 1").fetchone()[0]
    grants = []
    if args.group:
        row = db.execute("select id from \"group\" where name=?", (args.group,)).fetchone()
        if row is None:
            raise SystemExit(f"Open WebUI group not found: {args.group}")
        grants = [{"principal_type": "group", "principal_id": row[0], "permission": "read"}]

    content = replace_imports(open(args.tool).read())
    module, frontmatter = await load_tool_module_by_id(TOOL_ID, content=content)
    specs = get_tool_specs(module)
    form = ToolForm(id=TOOL_ID, name="Household notes", content=content,
                    meta=ToolMeta(description=frontmatter.get("description"), manifest=frontmatter), access_grants=grants)
    if await Tools.get_tool_by_id(TOOL_ID):
        await Tools.update_tool_by_id(TOOL_ID, {"content": content, "specs": specs, "meta": form.meta.model_dump()})
        print("tool updated")
    else:
        print("tool created", bool(await Tools.insert_new_tool(admin, form, specs)))

    wanted = set(filter(None, args.models.split(","))) if args.models else None
    excluded = set(filter(None, args.exclude.split(",")))
    for model in await Models.get_all_models():
        if model.id in excluded or (wanted and model.id not in wanted):
            continue
        meta = model.meta.model_dump()
        meta["toolIds"] = sorted(set(meta.get("toolIds") or []) | {TOOL_ID})
        meta["builtinTools"] = {**(meta.get("builtinTools") or {}), "notes": False}
        await Models.update_model_by_id(model.id, ModelForm(**{**model.model_dump(), "meta": meta}))
        print("model updated", model.id)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tool", required=True, help="path to household_notes_tool.py inside the container")
    parser.add_argument("--group", default="", help="Open WebUI group to share the tool with; empty keeps it admin-only")
    parser.add_argument("--models", default="", help="comma-separated model ids; default: every model with Open WebUI settings")
    parser.add_argument("--exclude", default="", help="comma-separated model ids to leave alone")
    parser.add_argument("--db", default="/app/backend/data/webui.db")
    asyncio.run(main(parser.parse_args()))
