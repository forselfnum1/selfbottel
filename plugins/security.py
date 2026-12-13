"""Security, anti-delete, anti-edit, PM guard, timed media saver, and fake actions."""

from __future__ import annotations

import asyncio
from collections import OrderedDict
from html import escape
import json
import logging
from pathlib import Path
import time

from telethon import events
from telethon.errors import FloodWaitError, RPCError
from telethon.tl.functions.contacts import BlockRequest

from plugins import LRM, RLM, register_outgoing

logger = logging.getLogger(__name__)

CATEGORY = "ضدحذف و امنیت"
DATA_FILE = Path("data/security.json")
MAX_CACHE_ITEMS = 1500
MAX_PM_TRACKED = 1000
MAX_MEDIA_BYTES = 50 * 1024 * 1024
MAX_FAKE_ACTION_SECONDS = 600


class SecurityStore:
    """Persists anti-delete, anti-edit, and PM guard configuration."""

    def __init__(self, path: Path = DATA_FILE) -> None:
        self.path = path
        self.antidel: bool = False
        self.antiedit: bool = False
        self.pmguard: bool = False
        self.approved: list[int] = []
        self.load()

    def load(self) -> None:
        if not self.path.exists():
            return
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            self.antidel = bool(raw.get("antidel", False))
            self.antiedit = bool(raw.get("antiedit", False))
            self.pmguard = bool(raw.get("pmguard", False))
            self.approved = [int(x) for x in raw.get("approved", [])]
        except Exception as exc:
            logger.warning("Could not load security data: %s", exc)

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "antidel": self.antidel,
            "antiedit": self.antiedit,
            "pmguard": self.pmguard,
            "approved": self.approved,
        }
        self.path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _describe_media(msg) -> str:
    if getattr(msg, "photo", None):
        return "عکس"
    if getattr(msg, "voice", None):
        return "ویس"
    if getattr(msg, "video_note", None):
        return "ویدئومسیج"
    if getattr(msg, "video", None):
        return "ویدئو"
    if getattr(msg, "sticker", None):
        return "استیکر"
    if getattr(msg, "document", None):
        return "فایل"
    return ""


def _sender_label(sender, fallback_id: int) -> str:
    if sender is None:
        return f"User {fallback_id}"
    name = " ".join(
        filter(None, [getattr(sender, "first_name", ""), getattr(sender, "last_name", "")])
    ).strip()
    return name or getattr(sender, "username", None) or f"User {fallback_id}"


async def _resolve_pm_target(event, arg: str) -> int | None:
    if event.is_reply:
        reply = await event.get_reply_message()
        if reply and reply.sender_id:
            return int(reply.sender_id)
    cleaned = arg.strip()
    if cleaned.lstrip("-").isdigit():
        return int(cleaned)
    if event.is_private and event.chat_id:
        return int(event.chat_id)
    return None


def setup(client, prefix: str, start_time: float) -> None:
    """Register security, anti-delete, anti-edit, PM guard, and fake action handlers."""
    store = SecurityStore()
    msg_cache: OrderedDict[int, dict] = OrderedDict()
    pm_warnings: OrderedDict[int, int] = OrderedDict()
    pm_last_warn: dict[int, float] = {}
    action_tasks: dict[tuple[int, str], asyncio.Task] = {}

    def _cache_message(msg, sender_name: str) -> None:
        msg_cache[msg.id] = {
            "sender_id": msg.sender_id,
            "sender_name": sender_name,
            "text": msg.raw_text or "",
            "media": _describe_media(msg),
        }
        msg_cache.move_to_end(msg.id)
        while len(msg_cache) > MAX_CACHE_ITEMS:
            msg_cache.popitem(last=False)

    async def _toggle_flag(event, attr: str, label: str, arg: str) -> None:
        val = arg.strip().lower()
        if val not in ("on", "off"):
            cur = "روشن" if getattr(store, attr) else "خاموش"
            await event.edit(
                f"<code>sec.suyred // {escape(attr)}</code>\n\n"
                f"<blockquote>{RLM}وضعیت <b>{escape(label)}</b>: <code>{cur}</code>\n"
                f"{RLM}تغییر وضعیت: {LRM}<code>{escape(prefix + attr)} on</code></blockquote>",
                parse_mode="html",
            )
            return
        enabled = val == "on"
        setattr(store, attr, enabled)
        store.save()
        await event.edit(
            f"<code>sec.suyred // {escape(attr)}</code>\n\n"
            f"<blockquote>{RLM}<b>{escape(label)}</b> روی <code>{'روشن' if enabled else 'خاموش'}</code> تنظیم شد.</blockquote>",
            parse_mode="html",
        )

    @register_outgoing(
        client,
        prefix,
        "antidel",
        "ضد حذف پیام در پی‌وی و ذخیره در Saved Messages (.antidel on|off)",
        has_args=True,
        category=CATEGORY,
    )
    async def antidel_handler(event):
        await _toggle_flag(event, "antidel", "ضد حذف پیام", event.pattern_match.group(1) or "")

    @register_outgoing(
        client,
        prefix,
        "antiedit",
        "ضد ویرایش پیام در پی‌وی و ثبت متن قبلی (.antiedit on|off)",
        has_args=True,
        category=CATEGORY,
    )
    async def antiedit_handler(event):
        await _toggle_flag(event, "antiedit", "ضد ویرایش پیام", event.pattern_match.group(1) or "")

    @register_outgoing(
        client,
        prefix,
        "pmguard",
        "محافظ پی‌وی برای افراد تاییدنشده (.pmguard on|off)",
        has_args=True,
        category=CATEGORY,
    )
    async def pmguard_handler(event):
        await _toggle_flag(event, "pmguard", "محافظ پی‌وی", event.pattern_match.group(1) or "")

    @register_outgoing(
        client,
        prefix,
        "approve",
        "تایید کاربر برای ارسال پیام در حالت محافظ پی‌وی",
        has_args=True,
        category=CATEGORY,
    )
    async def approve_handler(event):
        uid = await _resolve_pm_target(event, event.pattern_match.group(1) or "")
        if uid is None or uid <= 0:
            await event.edit(f"<blockquote>{RLM}در پی‌وی بزنید یا آیدی کاربر را وارد کنید.</blockquote>", parse_mode="html")
            return
        if uid not in store.approved:
            store.approved.append(uid)
            store.save()
        pm_warnings.pop(uid, None)
        pm_last_warn.pop(uid, None)
        await event.edit(
            f"<code>sec.suyred // pmguard</code>\n\n"
            f"<blockquote>{RLM}کاربر <code>{uid}</code> تایید شد.</blockquote>",
            parse_mode="html",
        )

    @register_outgoing(
        client,
        prefix,
        "disapprove",
        "لغو تایید کاربر در حالت محافظ پی‌وی",
        has_args=True,
        category=CATEGORY,
    )
    async def disapprove_handler(event):
        uid = await _resolve_pm_target(event, event.pattern_match.group(1) or "")
        if uid is None or uid <= 0:
            await event.edit(f"<blockquote>{RLM}در پی‌وی بزنید یا آیدی کاربر را وارد کنید.</blockquote>", parse_mode="html")
            return
        if uid in store.approved:
            store.approved.remove(uid)
            store.save()
            await event.edit(
                f"<code>sec.suyred // pmguard</code>\n\n"
                f"<blockquote>{RLM}تایید کاربر <code>{uid}</code> لغو شد.</blockquote>",
                parse_mode="html",
            )
        else:
            await event.edit(
                f"<blockquote>{RLM}کاربر <code>{uid}</code> در لیست تاییدشده‌ها نیست.</blockquote>",
                parse_mode="html",
            )

    @register_outgoing(
        client,
        prefix,
        "dl",
        "ذخیره عکس/ویدئوی تایمردار ریپلای‌شده در Saved Messages",
        category=CATEGORY,
    )
    async def dl_handler(event):
        if not event.is_reply:
            await event.edit(
                f"<blockquote>{RLM}روی مدیای تایمردار ریپلای کنید و {LRM}<code>{escape(prefix)}dl</code> بزنید.</blockquote>",
                parse_mode="html",
            )
            return
        reply = await event.get_reply_message()
        if not reply or not reply.media:
            await event.edit(f"<blockquote>{RLM}پیام ریپلای‌شده مدیا ندارد.</blockquote>", parse_mode="html")
            return

        file_size = getattr(getattr(reply, "file", None), "size", 0) or 0
        if file_size > MAX_MEDIA_BYTES:
            await event.edit(
                f"<blockquote>{RLM}حجم فایل بیش از سقف مجاز (۵۰ مگابایت) است.</blockquote>",
                parse_mode="html",
            )
            return

        tmp_dir = Path("data/tmp_media")
        tmp_dir.mkdir(parents=True, exist_ok=True)
        await event.edit("<code>sec.suyred // downloading...</code>", parse_mode="html")
        path = await client.download_media(reply, file=str(tmp_dir))
        if not path:
            await event.edit(f"<blockquote>{RLM}دانلود مدیا انجام نشد.</blockquote>", parse_mode="html")
            return

        try:
            sender = await reply.get_sender()
            label = escape(_sender_label(sender, reply.sender_id or 0))
            sid = reply.sender_id or 0
            await client.send_file(
                "me",
                path,
                caption=(
                    f"<code>sec.suyred // saved-media</code>\n\n"
                    f"<blockquote>{RLM}فرستنده: <a href=\"tg://user?id={sid}\">{label}</a></blockquote>"
                ),
                parse_mode="html",
            )
            await event.delete()
        finally:
            Path(path).unlink(missing_ok=True)

    async def _run_fake_action(chat_id: int, action_name: str) -> None:
        started = time.monotonic()
        try:
            while time.monotonic() - started < MAX_FAKE_ACTION_SECONDS:
                async with client.action(chat_id, action_name):
                    await asyncio.sleep(4)
        except asyncio.CancelledError:
            pass
        except (FloodWaitError, RPCError) as exc:
            logger.warning("Fake action stopped: %s", exc)

    async def _toggle_action(event, action_name: str, label: str, arg: str) -> None:
        val = arg.strip().lower()
        key = (event.chat_id, action_name)
        existing = action_tasks.get(key)

        if val == "off":
            if existing and not existing.done():
                existing.cancel()
            action_tasks.pop(key, None)
            await event.edit(
                f"<code>sec.suyred // action</code>\n\n"
                f"<blockquote>{RLM}حالت <b>{escape(label)}</b> متوقف شد.</blockquote>",
                parse_mode="html",
            )
            return

        if val != "on":
            active = existing is not None and not existing.done()
            await event.edit(
                f"<code>sec.suyred // action</code>\n\n"
                f"<blockquote>{RLM}حالت <b>{escape(label)}</b>: <code>{'فعال' if active else 'خاموش'}</code></blockquote>",
                parse_mode="html",
            )
            return

        if existing and not existing.done():
            existing.cancel()
        action_tasks[key] = asyncio.create_task(_run_fake_action(event.chat_id, action_name))
        await event.edit(
            f"<code>sec.suyred // action</code>\n\n"
            f"<blockquote>{RLM}حالت <b>{escape(label)}</b> در این چت فعال شد (حداکثر ۱۰ دقیقه).</blockquote>",
            parse_mode="html",
        )

    @register_outgoing(
        client,
        prefix,
        "typing",
        "نمایش دائمی وضعیت در حال تایپ در این چت (.typing on|off)",
        has_args=True,
        category=CATEGORY,
    )
    async def typing_handler(event):
        await _toggle_action(event, "typing", "در حال تایپ", event.pattern_match.group(1) or "")

    @register_outgoing(
        client,
        prefix,
        "recording",
        "نمایش دائمی وضعیت ضبط ویس در این چت (.recording on|off)",
        has_args=True,
        category=CATEGORY,
    )
    async def recording_handler(event):
        await _toggle_action(
            event, "record-audio", "در حال ضبط ویس", event.pattern_match.group(1) or ""
        )

    @client.on(events.NewMessage(incoming=True))
    async def security_incoming_listener(event):
        if event.out or not event.is_private:
            return
        sender = await event.get_sender()
        if getattr(sender, "bot", False):
            return

        uid = event.sender_id
        if not uid:
            return

        if store.antidel or store.antiedit:
            _cache_message(event.message, _sender_label(sender, uid))

        if store.pmguard and uid not in store.approved and not getattr(sender, "contact", False):
            now = time.monotonic()
            if now - pm_last_warn.get(uid, 0.0) < 4.0:
                return
            pm_last_warn[uid] = now
            warns = pm_warnings.get(uid, 0) + 1
            pm_warnings[uid] = warns
            pm_warnings.move_to_end(uid)
            while len(pm_warnings) > MAX_PM_TRACKED:
                old_uid, _ = pm_warnings.popitem(last=False)
                pm_last_warn.pop(old_uid, None)

            try:
                if warns >= 3:
                    await event.reply(
                        f"<code>sec.suyred // pmguard</code>\n\n"
                        f"<blockquote>{RLM}به دلیل ارسال پیام‌های مکرر بدون تایید، مسدود شدید.</blockquote>",
                        parse_mode="html",
                    )
                    await client(BlockRequest(uid))
                    label = escape(_sender_label(sender, uid))
                    await client.send_message(
                        "me",
                        f"<code>sec.suyred // pmguard</code>\n\n"
                        f"<blockquote>{RLM}کاربر <a href=\"tg://user?id={uid}\">{label}</a> پس از ۳ اخطار بلاک شد.</blockquote>",
                        parse_mode="html",
                    )
                else:
                    await event.reply(
                        f"<code>sec.suyred // pmguard ({warns}/3)</code>\n\n"
                        f"<blockquote>{RLM}محافظ پی‌وی فعال است. لطفاً تا بررسی پیام منتظر بمانید.</blockquote>",
                        parse_mode="html",
                    )
            except (FloodWaitError, RPCError) as exc:
                logger.warning("PMGuard reply/block error for %s: %s", uid, exc)

    @client.on(events.MessageDeleted())
    async def antidel_listener(event):
        if not store.antidel:
            return
        # Only match private-chat deletions; channel/supergroup msg IDs can collide with PM IDs.
        if event.chat_id is not None and event.chat_id < 0:
            return
        for msg_id in event.deleted_ids:
            cached = msg_cache.pop(msg_id, None)
            if not cached:
                continue
            uid = cached["sender_id"]
            name = escape(cached["sender_name"])
            body = escape(cached["text"]) or "(بدون متن)"
            media_line = f"\n{RLM}• مدیا: <code>{escape(cached['media'])}</code>" if cached["media"] else ""
            try:
                await client.send_message(
                    "me",
                    f"<code>sec.suyred // anti-delete</code>\n\n"
                    f"<b>پیام حذف‌شده</b>\n"
                    f"{RLM}• فرستنده: <a href=\"tg://user?id={uid}\">{name}</a> (<code>{uid}</code>)"
                    f"{media_line}\n\n"
                    f"<blockquote>{RLM}{body}</blockquote>",
                    parse_mode="html",
                )
            except FloodWaitError as exc:
                await asyncio.sleep(exc.seconds + 1)
            except RPCError as exc:
                logger.warning("Anti-delete send error: %s", exc)

    @client.on(events.MessageEdited(incoming=True))
    async def antiedit_listener(event):
        if event.out or not event.is_private:
            return
        cached = msg_cache.get(event.id)
        new_text = event.raw_text or ""
        if store.antiedit and cached and cached["text"] != new_text:
            uid = cached["sender_id"]
            name = escape(cached["sender_name"])
            old_body = escape(cached["text"]) or "(خالی)"
            new_body = escape(new_text) or "(خالی)"
            try:
                await client.send_message(
                    "me",
                    f"<code>sec.suyred // anti-edit</code>\n\n"
                    f"<b>پیام ویرایش‌شده</b>\n"
                    f"{RLM}• فرستنده: <a href=\"tg://user?id={uid}\">{name}</a>\n\n"
                    f"<blockquote>{RLM}<b>قبل:</b> {old_body}</blockquote>\n"
                    f"<blockquote>{RLM}<b>بعد:</b> {new_body}</blockquote>",
                    parse_mode="html",
                )
            except (FloodWaitError, RPCError) as exc:
                logger.warning("Anti-edit send error: %s", exc)
        if cached:
            cached["text"] = new_text
