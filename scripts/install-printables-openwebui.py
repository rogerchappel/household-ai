# Installs the paperhug tool and a "Cards & Printables" model into Open WebUI.
# Run inside the Open WebUI container (see docs/printables.md):
#   python3 install-printables-openwebui.py --tool /tmp/paperhug_tool.py \
#     --base-model household-primary --group "Household"
# Re-running updates the tool and model in place.
import argparse
import asyncio
import sqlite3

from open_webui.models.models import ModelForm, ModelMeta, ModelParams, Models
from open_webui.models.tools import ToolForm, ToolMeta, Tools
from open_webui.utils.plugin import load_tool_module_by_id, replace_imports
from open_webui.utils.tools import get_tool_specs

SYSTEM = """You help the family make printable things with paperhug: greeting cards (birthday, mothers-day, fathers-day, anniversary, thank-you, congratulations, new-baby, custom), gift coupon sheets, and certificates.

You are talking with {{USER_NAME}}. When they say a card is "from me", sign it with their first name (for example "Love, Alex and the kids"), never "Mum/Dad" or "me".

- Before making anything, ask short questions for what matters and is missing: who it is for, who it is from, the occasion, the look or theme, and the tone or wording. Offer two or three concrete suggestions so it is easy to choose. Once you have enough, make it; do not ask for confirmation first.
- When you write the inside message, coupons or certificate wording, make it personal and specific to what you were told, never generic.
- The tool attaches preview pictures and the printable PDF to the chat itself. Never repeat links or images. After it finishes, say in one or two sentences what you made and ask whether it is ready to print or what to change.
- Feedback: for wording, title or font changes on a card use update_greeting_card with the job id (keeps the artwork). For a different picture, make the card again with a new style or idea. For coupons and certificates, call again with the full corrected list.
- Printing: only when they ask to print, use print_printable with the job id (the default printer unless they name another). Cards print A4 landscape, double-sided, flip on short edge, then fold in half. Coupons and certificates print at 100% scale on A4, ideally on thick card.
- If a tool returns an error, explain it simply and try again with corrected inputs."""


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
    module, frontmatter = await load_tool_module_by_id("paperhug", content=content)
    specs = get_tool_specs(module)
    form = ToolForm(id="paperhug", name="Paperhug printables", content=content,
                    meta=ToolMeta(description=frontmatter.get("description"), manifest=frontmatter), access_grants=grants)
    if await Tools.get_tool_by_id("paperhug"):
        await Tools.update_tool_by_id("paperhug", {"content": content, "specs": specs, "meta": form.meta.model_dump()})
        print("tool updated")
    else:
        print("tool created", bool(await Tools.insert_new_tool(admin, form, specs)))

    model = ModelForm(
        id="printables", base_model_id=args.base_model, name="Cards & Printables",
        meta=ModelMeta(
            description="Make printable birthday cards, gift coupons and certificates, with previews in the chat.",
            toolIds=["paperhug"], capabilities={"status_updates": True, "builtin_tools": False},
            tags=[{"name": "shared"}, {"name": "household"}],
        ),
        params=ModelParams(function_calling="native", system=SYSTEM),
        access_grants=grants, is_active=True,
    )
    if await Models.get_model_by_id("printables"):
        await Models.update_model_by_id("printables", model)
        print("model updated")
    else:
        print("model created", bool(await Models.insert_new_model(model, admin)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tool", required=True, help="path to paperhug_tool.py inside the container")
    parser.add_argument("--base-model", required=True, help="promoted model alias, e.g. household-primary")
    parser.add_argument("--group", default="", help="Open WebUI group to share with; empty keeps it admin-only")
    parser.add_argument("--db", default="/app/backend/data/webui.db")
    asyncio.run(main(parser.parse_args()))
