# Printables add-on

An optional add-on that lets anyone in the household make printable greeting
cards, gift coupons and certificates by chatting in Open WebUI. It uses
[paperhug](https://github.com/rogerchappel/paperhug), an open-source
print-at-home card kit.

What a household member sees:

1. They pick the **Cards & Printables** model and describe what they want, for
   example "a birthday card for Dad from me and the kids, watercolour beach,
   funny".
2. The model asks for anything important that is missing, then makes it.
3. Preview pictures of every page and the printable PDF appear in the chat.
4. They ask for changes ("make the inside message shorter") or say "print it".
5. Instead of AI artwork, they can attach their own picture and say "use this
   image for the cover", and attach another for inside the card.

## Pieces

| File | Role |
| --- | --- |
| `deploy/paperhug/Dockerfile` | Builds a pinned paperhug release with PDF preview and print tools. |
| `deploy/paperhug/server.mjs` | A small JSON service that runs paperhug and returns PNG previews and the PDF. |
| `deploy/compose.yml` (`paperhug`, profile `printables`) | Runs the service on the internal Compose network only. |
| `deploy/paperhug/compose.printing.yml` | Optional, Linux only: prints through the host's CUPS. |
| `deploy/openwebui/paperhug_tool.py` | The Open WebUI tool: make, update and print, and attach files to the chat. |
| `deploy/openwebui/paperhug_image_filter.py` | Saves images attached in the chat for the tool and replaces them with a text note. |
| `scripts/install-printables-openwebui.py` | Installs the tool and the Cards & Printables model. |

The service has no published port and no login of its own. Only containers on
the Compose network, such as Open WebUI, can reach it. Do not publish its port.

## Cover artwork and cost

Card covers are generated with OpenAI Images when `PAPERHUG_OPENAI_API_KEY` is
set. This sends the card's art prompt (names, occasion and style) to OpenAI;
tell the household before enabling it. Each new cover costs a few cents.
Wording, title and font changes reuse the existing cover and are free.
Coupons and certificates never call OpenAI.

Without a key, cards use paperhug's offline placeholder cover. Set
`PAPERHUG_IMAGE_MODEL` if the default `gpt-image-2` is not available to your
OpenAI account.

## Your own pictures

Text-only models reject messages that contain images. The image filter, which
the installer turns on for the Cards & Printables model, saves each attached
image under `/app/backend/data/cache/paperhug-images` and replaces it with a
note such as `[Attached image, id img-...]`. The model passes that id to the
tool, which crops the image to the cover's tall portrait shape (about 2:3),
converts it to JPEG and puts it on the card. Own covers never call OpenAI.

- Portrait images work best; wide images lose their sides.
- If the image already has its own text, the model removes the cover title.
- To swap the cover of a card already made, attach a new image and ask.
- An inside picture goes on the inside-left panel, opposite the message. It
  keeps its shape and is scaled to fit, so wide and tall images both work.
  "Remove the inside picture" takes it out again.
- With several images in one chat, the model goes by the order they were
  attached and asks if it is unclear which goes where.
- A back-cover picture goes on the outside-left panel, above the small
  "Made with love" line, and also keeps its shape.
- Images generated earlier in the same chat (for example with Open WebUI's
  image generation) can be used for any of the three spots by their file id.
  The tool only accepts files that belong to the person chatting.
- The model cannot see the picture; it only knows an image was attached.
- Saved images are not cleaned up automatically.

The filter only runs for models it is enabled on. To let another text-only
model use attached images with the tool, enable the Paperhug image hand-off
filter on that model too.

## Install

Get the owner's approval first: this adds a container, a tool, a model, and,
with a key, an outside service.

1. Add to `deploy/.env` (leave the key empty for offline covers):

   ```bash
   PAPERHUG_OPENAI_API_KEY=
   PAPERHUG_IMAGE_MODEL=gpt-image-2
   PAPERHUG_PRINTER=
   ```

2. Build and start the service:

   ```bash
   cd deploy
   docker compose --profile printables up -d --build paperhug
   ```

   To print on a Linux host with CUPS printers already set up, add the
   printing override to every Compose command:

   ```bash
   docker compose -f compose.yml -f paperhug/compose.printing.yml \
     --profile printables up -d --build paperhug
   ```

   `PAPERHUG_PRINTER` is a CUPS queue name or part of one. Leave it empty for
   the host's default printer. List queues with `lpstat -e`.

3. Install the tool and model. Use the promoted model alias and the group that
   should have access (see [assistants and access](assistants-and-access.md)):

   ```bash
   docker cp ../deploy/openwebui/paperhug_tool.py household-ai-web:/tmp/
   docker cp ../deploy/openwebui/paperhug_image_filter.py household-ai-web:/tmp/
   docker cp ../scripts/install-printables-openwebui.py household-ai-web:/tmp/
   docker exec -w /app/backend -e PYTHONPATH=/app/backend household-ai-web \
     python3 /tmp/install-printables-openwebui.py \
     --tool /tmp/paperhug_tool.py --filter /tmp/paperhug_image_filter.py \
     --base-model household-primary --group "Household"
   docker exec household-ai-web rm /tmp/paperhug_tool.py /tmp/paperhug_image_filter.py \
     /tmp/install-printables-openwebui.py
   ```

   Without `--group`, the tool and model are visible to admins only. The
   model needs native function calling, which the installer sets.

## Verify

Use made-up names, never a real household request:

```bash
docker exec household-ai-web python3 -c "import urllib.request; print(urllib.request.urlopen('http://household-ai-paperhug:8790/health').read())"
```

Expect `{"ok":true,"openai":true}` (or `false` without a key). Then, in a test
chat with Cards & Printables, ask for a birthday card for "Test Person" and
check that two page previews and `card.pdf` appear. To check printing without
wasting paper, hold and cancel a job from the service container:

```bash
docker exec household-ai-paperhug lp -H hold -t printables-test /app/LICENSE
lpstat -o
cancel <job-id>
```

## Operating notes

- The model prints only when someone asks. Cards print A4 landscape,
  double-sided, flipped on the short edge, then folded. Coupons and
  certificates print one-sided at 100% scale.
- Finished jobs stay in the `household-ai-paperhug-jobs` volume, and previews
  in Open WebUI's file storage. Neither is cleaned up automatically.
- Logs: `docker logs household-ai-paperhug`. Tool errors also appear as a
  status line in the chat.
- Local models sometimes HTML-escape tool arguments (`&amp;`); the service
  turns them back into plain characters.
- paperhug's built-in fonts for coupons and certificates cover plain Latin
  characters only.

## Remove

```bash
docker compose --profile printables rm -sf paperhug
docker volume rm household-ai-paperhug-jobs
```

Then delete the Paperhug tool, the Paperhug image hand-off filter and the
Cards & Printables model in the Open WebUI admin workspace, and remove
`/app/backend/data/cache/paperhug-images` from the Open WebUI data volume.
