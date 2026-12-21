"""
title: Household notes
description: Saves a note to Open WebUI Notes and shows it in the chat, formatted, with a Copy button.
version: 0.1.0
"""
# Open WebUI's built-in write_note shows the note only as raw tool input, on one line.
# This tool saves it the same way and also embeds a formatted copy in the chat message.
import html
import json

PAGE = """<!DOCTYPE html>
<html><head><meta charset="utf-8"><style>
:root { color-scheme: light dark; }
body { margin: 0; font: 15px/1.6 -apple-system, "Segoe UI", Helvetica, Arial, sans-serif; }
.bar { display: flex; justify-content: space-between; align-items: center; gap: 1em; padding: .5em .9em;
       border-bottom: 1px solid rgba(128,128,128,.3); font-size: 13px; opacity: .85; }
button { font: inherit; padding: .3em .9em; border-radius: 6px; border: 1px solid rgba(128,128,128,.5);
         background: transparent; color: inherit; cursor: pointer; }
article { padding: .2em 1.1em 1em; }
h1, h2, h3 { line-height: 1.25; margin: 1.1em 0 .4em; }
blockquote { margin: .8em 0; padding-left: 1em; border-left: 3px solid rgba(128,128,128,.5); }
hr { border: 0; border-top: 1px solid rgba(128,128,128,.35); margin: 1.4em 0; }
table { border-collapse: collapse; } td, th { border: 1px solid rgba(128,128,128,.4); padding: .3em .6em; }
</style></head><body>
<div class="bar"><span>Saved to Notes: <strong>__TITLE__</strong></span><button id="copy">Copy</button></div>
<article id="note">__BODY__</article>
<script>
document.getElementById("copy").onclick = function () {
  var range = document.createRange(); range.selectNodeContents(document.getElementById("note"));
  var sel = window.getSelection(); sel.removeAllRanges(); sel.addRange(range);
  var ok = false; try { ok = document.execCommand("copy"); } catch (e) {}
  sel.removeAllRanges();
  this.textContent = ok ? "Copied" : "Select the text and copy it";
};
</script></body></html>"""


def render(title: str, content: str) -> str:
    import markdown

    # Raw HTML in the model's Markdown is shown as text, not run.
    body = markdown.markdown(content.replace("<", "&lt;"), extensions=["extra", "sane_lists"])
    return PAGE.replace("__TITLE__", html.escape(title)).replace("__BODY__", body)


class Tools:
    async def save_note(self, title: str, content: str, __user__: dict = None, __event_emitter__=None) -> str:
        """
        Save a note for the user (a guide, cheat sheet, letter, plan or anything to keep) and show it in the chat, formatted, with a Copy button. It is also saved to the user's Notes.
        After this succeeds, do not repeat the note: reply with one short line.
        :param title: Short title for the note
        :param content: The full note in Markdown
        """
        from open_webui.models.notes import NoteForm, Notes

        if not __user__:
            return json.dumps({"ok": False, "error": "No user context"})
        note = await Notes.insert_new_note(
            __user__["id"],
            NoteForm(title=title, data={"content": {"md": content}}, access_grants=[]),  # private to the user
        )
        if not note:
            return json.dumps({"ok": False, "error": "The note could not be saved"})
        if __event_emitter__:
            await __event_emitter__({"type": "embeds", "data": {"embeds": [render(title, content)]}})
        return json.dumps({"ok": True, "id": note.id, "title": note.title,
                           "shown_in_chat": True, "instruction": "The note is already shown in the chat. Reply with one short line; do not repeat it."})
