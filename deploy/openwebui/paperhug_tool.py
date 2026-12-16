"""
title: Paperhug printables
description: Make printable greeting cards, gift coupons and certificates with paperhug, and show previews in the chat.
version: 0.1.0
"""

import base64
import io
import json
import re
from pathlib import Path

import aiohttp
from fastapi import UploadFile
from pydantic import BaseModel, Field


IMAGE_DIR = Path("/app/backend/data/cache/paperhug-images")
# Width / height of paperhug's front-cover box (half an A4 landscape page, minus margins).
COVER_RATIO = (841.89 / 2 - 112) / (595.28 - 112)


UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


async def load_image_bytes(image_id: str, user_id: str) -> bytes:
    """Read an image by id: an attached-image note id (img-...) or an Open WebUI file id, such as an image generated in the chat."""
    if re.fullmatch(r"img-[0-9a-f]{16}", image_id or ""):
        path = IMAGE_DIR / image_id
        if not path.exists():
            raise ValueError("That image is no longer available; ask the user to attach it again")
        return path.read_bytes()
    if UUID.fullmatch(image_id or ""):
        from open_webui.models.files import Files
        from open_webui.storage.provider import Storage

        file = await Files.get_file_by_id(image_id)
        # Only the chatting user's own files, e.g. images generated for them in this chat.
        if file is None or file.user_id != user_id or not file.path:
            raise ValueError("No image with that id belongs to this user")
        return Path(Storage.get_file(file.path)).read_bytes()
    raise ValueError("Use the id from an attached image note (img-...) or the file id of an image generated in this chat")


async def image_from_id(image_id: str, user_id: str, crop_to_cover: bool) -> dict:
    """Return the image as JPEG data. Covers are cropped to the cover shape; other pictures keep their shape."""
    from PIL import Image, ImageOps

    image = ImageOps.exif_transpose(Image.open(io.BytesIO(await load_image_bytes(image_id, user_id)))).convert("RGB")
    if crop_to_cover:
        image = ImageOps.fit(image, (1200, round(1200 / COVER_RATIO)), Image.LANCZOS)
    else:
        image.thumbnail((1600, 1600), Image.LANCZOS)
    out = io.BytesIO()
    image.save(out, "JPEG", quality=90)
    return {"data": base64.b64encode(out.getvalue()).decode(), "width": image.width, "height": image.height}


async def add_images(body: dict, user_id: str, cover_image_id: str, inside_image_id: str, back_image_id: str) -> None:
    if cover_image_id:
        body["cover_image"] = await image_from_id(cover_image_id, user_id, crop_to_cover=True)
    for slot, image_id in (("inside", inside_image_id), ("back", back_image_id)):
        if image_id == "none":
            body[f"remove_{slot}_image"] = True
        elif image_id:
            body[f"{slot}_image"] = await image_from_id(image_id, user_id, crop_to_cover=False)


class Tools:
    class Valves(BaseModel):
        service_url: str = Field("http://household-ai-paperhug:8790", description="paperhug service URL")
        timeout_seconds: int = Field(300, description="How long to wait for a printable")

    def __init__(self):
        self.valves = self.Valves()

    async def _status(self, emitter, text, done=False):
        if emitter:
            await emitter({"type": "status", "data": {"description": text, "done": done}})

    async def _run(self, path, body, label, __user__, __request__, __event_emitter__, __chat_id__, __message_id__):
        await self._status(__event_emitter__, f"Making {label}…")
        try:
            timeout = aiohttp.ClientTimeout(total=self.valves.timeout_seconds)
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.post(self.valves.service_url + path, json=body) as resp:
                    data = await resp.json()
        except Exception as error:
            await self._status(__event_emitter__, f"paperhug failed: {error}", True)
            return json.dumps({"ok": False, "error": str(error)})
        if not data.get("ok"):
            await self._status(__event_emitter__, "paperhug could not make it", True)
            return json.dumps({"ok": False, "error": data.get("error")})

        from open_webui.models.chats import Chats
        from open_webui.models.users import UserModel
        from open_webui.routers.files import upload_file_handler
        from open_webui.utils.chat_id import is_saved_chat_id

        user = UserModel(**__user__)
        attached = []
        for item in data["files"]:
            upload = UploadFile(
                file=io.BytesIO(base64.b64decode(item["data"])),
                filename=item["name"],
                headers={"content-type": item["mime"]},
            )
            file_item = await upload_file_handler(
                __request__, file=upload, metadata={"chat_id": __chat_id__, "message_id": __message_id__},
                process=False, user=user,
            )
            url = __request__.app.url_path_for("get_file_content_by_id", id=file_item.id)
            is_image = item["mime"].startswith("image/")
            attached.append({
                "type": "image" if is_image else "file",
                "id": file_item.id,
                "url": url,
                "name": item["name"],
                "content_type": item["mime"],
                "size": len(item["data"]) * 3 // 4,
            })

        if is_saved_chat_id(__chat_id__) and __message_id__:
            saved = await Chats.add_message_files_by_id_and_message_id(__chat_id__, __message_id__, attached)
            if saved is not None:
                attached = saved
        if __event_emitter__:
            await __event_emitter__({"type": "chat:message:files", "data": {"files": attached}})
        await self._status(__event_emitter__, f"{label.capitalize()} ready", True)
        return json.dumps({
            "ok": True,
            "job": data["job"],
            "pages_shown": data["pages"],
            "message": (
                f"The {label} preview images and printable PDF are already attached to this chat message; do not "
                "repeat links or images. Briefly describe what was made, then ask whether to print it or what to change. "
                "If the user asks to see it again, tell them the previews are attached to this message. "
                f"Keep the job id {data['job']} for changes."
            ),
        })

    async def make_greeting_card(
        self,
        recipient: str,
        occasion: str = "birthday",
        sender: str = "",
        style: str = "",
        tone: str = "",
        idea: str = "",
        inside_text: str = "",
        cover_title: str = "",
        inside_style: str = "",
        cover_image_id: str = "",
        inside_image_id: str = "",
        back_image_id: str = "",
        __user__: dict = None,
        __request__=None,
        __event_emitter__=None,
        __chat_id__: str = None,
        __message_id__: str = None,
    ) -> str:
        """
        Make a printable A4 fold-in-half greeting card with AI cover artwork, or with the user's own image as the cover. Takes about a minute with AI artwork. Call this whenever the user asks for a card. A card, coupon sheet or certificate exists only after this tool returns ok; never describe one, show one, or give a job id that a tool did not return.
        Ask the user for anything important that is missing (who it is for, who it is from, the look) before calling.
        :param recipient: Who the card is for, as it should appear, e.g. "Dad".
        :param occasion: One of birthday, mothers-day, fathers-day, anniversary, thank-you, congratulations, new-baby, custom.
        :param sender: Who the card is from, e.g. "Love, Sam and the kids".
        :param style: Art direction for the cover, e.g. "warm watercolour Australian native flowers".
        :param tone: Tone brief, e.g. "funny but sweet".
        :param idea: Optional story or concept for the cover artwork and inside message.
        :param inside_text: Exact message to print inside. Leave empty to use a default message.
        :param cover_title: Text on the cover, or "none" for artwork only.
        :param inside_style: Inside font: classic-serif, modern-sans, typewriter or script.
        :param cover_image_id: Only when the user wants their attached image on the FRONT of the card: the img-... id from the "[Attached image, id ...]" note, or the file id of an image generated earlier in this chat. It replaces the AI cover and is cropped to the cover shape. Use cover_title "none" if the image has its own text. Leave empty when the image is meant for inside, so the cover is still AI artwork.
        :param inside_image_id: When the user wants an image INSIDE the card (inside, next to or opposite the message): the img-... id from an "[Attached image, id ...]" note, or the file id of an image generated earlier in this chat. It goes on the inside-left panel and keeps its shape. Use "none" to remove an inside picture.
        :param back_image_id: When the user wants an image on the BACK cover of the card: an image id as for inside_image_id. It goes above the small "Made with love" line and keeps its shape. Use "none" to remove it.
        """
        body = {k: v for k, v in dict(recipient=recipient, occasion=occasion, sender=sender, style=style, tone=tone,
                idea=idea, inside_text=inside_text, cover_title=cover_title, inside_style=inside_style).items() if v}
        try:
            await add_images(body, __user__["id"], cover_image_id, inside_image_id, back_image_id)
        except Exception as error:
            return json.dumps({"ok": False, "error": str(error)})
        return await self._run("/card", body, "greeting card", __user__, __request__, __event_emitter__, __chat_id__, __message_id__)

    async def update_greeting_card(
        self,
        job: str,
        inside_text: str = "",
        cover_title: str = "",
        inside_style: str = "",
        cover_image_id: str = "",
        inside_image_id: str = "",
        back_image_id: str = "",
        __user__: dict = None,
        __request__=None,
        __event_emitter__=None,
        __chat_id__: str = None,
        __message_id__: str = None,
    ) -> str:
        """
        Change the text of a card already made, or add or swap its cover, inside or back picture. Fast and free. Needs a job id that make_greeting_card returned in this chat; if there is none, call make_greeting_card instead.
        To get new AI artwork, call make_greeting_card again with a new style or idea instead.
        :param job: The job id returned when the card was made.
        :param inside_text: New full inside message.
        :param cover_title: New cover title, or "none" to remove it.
        :param inside_style: Inside font: classic-serif, modern-sans, typewriter or script.
        :param cover_image_id: Id of an attached image (from the "[Attached image, id ...]" note) to use as the new cover.
        :param inside_image_id: When the user wants an image INSIDE the card (inside, next to or opposite the message): the img-... id from an "[Attached image, id ...]" note, or the file id of an image generated earlier in this chat. It goes on the inside-left panel and keeps its shape. Use "none" to remove an inside picture.
        :param back_image_id: When the user wants an image on the BACK cover of the card: an image id as for inside_image_id. It goes above the small "Made with love" line and keeps its shape. Use "none" to remove it.
        """
        body = {k: v for k, v in dict(job=job, inside_text=inside_text, cover_title=cover_title, inside_style=inside_style).items() if v}
        try:
            await add_images(body, __user__["id"], cover_image_id, inside_image_id, back_image_id)
        except Exception as error:
            return json.dumps({"ok": False, "error": str(error)})
        return await self._run("/card/update", body, "greeting card", __user__, __request__, __event_emitter__, __chat_id__, __message_id__)

    async def print_printable(
        self,
        job: str,
        printer: str = "",
        copies: int = 1,
        __event_emitter__=None,
    ) -> str:
        """
        Send a card, coupon sheet or certificates already made to the home printer. Only call this when the user has clearly asked to print.
        Cards print double-sided A4 landscape (fold in half afterwards); coupons and certificates print one-sided at 100% scale.
        :param job: The job id returned when it was made.
        :param printer: Leave empty for the default printer, or part of a printer name if the user names one, e.g. "brother".
        :param copies: Number of copies, 1 to 10.
        """
        await self._status(__event_emitter__, "Sending to the printer…")
        try:
            timeout = aiohttp.ClientTimeout(total=90)
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.post(self.valves.service_url + "/print", json={"job": job, "printer": printer, "copies": copies}) as resp:
                    data = await resp.json()
        except Exception as error:
            data = {"ok": False, "error": str(error)}
        if not data.get("ok"):
            await self._status(__event_emitter__, "Printing failed", True)
            return json.dumps({"ok": False, "error": data.get("error")})
        await self._status(__event_emitter__, f"Sent to {data['printer']}", True)
        tip = ("Tell the user it is printing double-sided; fold it in half along the centre line."
               if data["kind"] == "card" else "Tell the user it is printing; cut along the dashed lines if they are coupons.")
        return json.dumps({"ok": True, "printer": data["printer"], "copies": data["copies"], "message": tip})

    async def make_coupons(
        self,
        coupons: list[dict],
        title: str = "",
        subtitle: str = "",
        theme: str = "classic",
        layout: str = "2x4",
        __user__: dict = None,
        __request__=None,
        __event_emitter__=None,
        __chat_id__: str = None,
        __message_id__: str = None,
    ) -> str:
        """
        Make an A4 sheet of cut-out gift coupons (date nights, breakfast in bed, a day off). A card, coupon sheet or certificate exists only after this tool returns ok; never describe one, show one, or give a job id that a tool did not return. To change it, call again with the full updated list.
        :param coupons: List of coupons. Each is an object with "for" (short tag like "For Her", "For Him", "For Us"), "title", "description" (one sentence), and optional "when" and "where" (empty string to write by hand).
        :param title: Sheet title, e.g. "Date Night Coupons".
        :param subtitle: Sheet subtitle.
        :param theme: classic (navy and gold), cinema (cream ticket with red), or ballet (blush and rose gold).
        :param layout: 2x4 (8 per page), 3x4 (12 smaller), or 1x4 (long tickets with a tear-off stub).
        """
        sheet = {k: v for k, v in dict(title=title, subtitle=subtitle, theme=theme, layout=layout).items() if v}
        sheet["coupons"] = coupons
        return await self._run("/coupons", {"sheet": sheet}, "coupons", __user__, __request__, __event_emitter__, __chat_id__, __message_id__)

    async def make_certificates(
        self,
        certificates: list[dict],
        theme: str = "classic",
        orientation: str = "landscape",
        __user__: dict = None,
        __request__=None,
        __event_emitter__=None,
        __chat_id__: str = None,
        __message_id__: str = None,
    ) -> str:
        """
        Make printable A4 certificates, one per page. A card, coupon sheet or certificate exists only after this tool returns ok; never describe one, show one, or give a job id that a tool did not return. To change them, call again with the full updated list.
        :param certificates: List of certificates. Each is an object with "name", "achievement" (e.g. "For riding without training wheels"), and optional "title" (e.g. "Certificate of Bravery"), "date", "signedBy", "badge" (star, rosette or heart) and "seal" (up to 14 characters, e.g. "Super star").
        :param theme: classic, gold (formal award), ballet, or kids (bright, for young children).
        :param orientation: landscape or portrait.
        """
        sheet = {"theme": theme, "orientation": orientation, "certificates": certificates}
        return await self._run("/certificates", {"sheet": sheet}, "certificates", __user__, __request__, __event_emitter__, __chat_id__, __message_id__)
