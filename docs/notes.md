# Notes in the chat

Open WebUI's built-in `write_note` tool saves a note, but the chat only shows
the tool's raw input: one long line of Markdown that is hard to read or copy.

The household notes tool fixes that. When a model saves a note, the note is
saved to the person's **Notes** as before (private to them), and a formatted
copy appears in the chat message with a **Copy** button. Copying keeps the
headings, bold text and lists, so the note pastes cleanly into Apple Notes,
Word, Google Docs or an email.

## Pieces

| File | Role |
| --- | --- |
| `deploy/openwebui/household_notes_tool.py` | The `save_note` tool: saves the note and embeds the formatted copy in the chat. |
| `scripts/install-notes-openwebui.py` | Installs the tool, adds it to models, and turns off Open WebUI's built-in note tools for them. |

## Install

Copy both files into the Open WebUI container and run the installer there.
Back up the database first (see [backup and restore](deployment.md)).

```bash
docker cp deploy/openwebui/household_notes_tool.py open-webui:/tmp/
docker cp scripts/install-notes-openwebui.py open-webui:/tmp/
docker exec -w /app/backend -e PYTHONPATH=/app/backend open-webui \
  python3 /tmp/install-notes-openwebui.py --tool /tmp/household_notes_tool.py \
  --group "Household" --exclude image-gen
```

- By default every model with Open WebUI settings gets the tool. Use
  `--models a,b` to pick models, or `--exclude` to leave some alone, such as
  image-only models.
- Re-running is safe: it updates the tool and keeps each model's other tools.

## Limits

- The models can no longer search, open or edit existing notes: the built-in
  note tools are turned off so the models use `save_note`. A changed note is
  saved as a new note.
- The Copy button uses the browser's copy command. If a browser blocks it, the
  button says so; select the text and copy it instead.
