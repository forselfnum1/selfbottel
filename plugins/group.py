"""Group administration, welcome message, and safe tag-all commands."""

from __future__ import annotations

import asyncio
from datetime import timedelta
from html import escape
import json
import logging
from pathlib import Path

from telethon import events
from telethon.errors import ChatAdminRequiredError, FloodWaitError, RPCError, UserAdminInvalidError

from plugins import RLM, register_outgoing

logger = logging.getLogger(__name__)

CATEGORY = "مدیریت گروه"
GROUP_DATA_FILE = Path("data/group.json")
MAX_TAGALL_MEMBERS = 40


class GroupStore:
    """Persists per-chat welcome messages."""

    def __init__(self, path: Path = GROUP_DATA_FILE) -> None:
        self.path = path
        self.welcomes: dict[str, str] = {}
        self.load()

    def load(self) -> None:
        if not self.path.exists():
            return
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                self.welcomes = {str(k): str(v) for k, v in raw.items()}
        except Exception as exc:
            logger.warning("Could not load group settings: %s", exc)

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            json.dumps(self.welcomes, ensure_ascii=False, indent=2), encoding="utf-8"
        )


async def _resolve_group_user(client, event, arg: str):
    if event.is_reply:
        reply = await event.get_reply_message()
        if reply and reply.sender_id:
            return await client.get_entity(reply.sender_id)
    cleaned = arg.strip().split()[0] if arg.strip() else ""
    if cleaned:
        ref = int(cleaned) if cleaned.lstrip("-").isdigit() else cleaned
        return await client.get_entity(ref)
    return None


def setup(client, prefix: str, start_time: float) -> None:
    """Register group management commands and welcome event handler."""
    store = GroupStore()
    tagall_running: set[int] = set()

    async def _require_group_target(event, arg: str):
        if event.is_private:
            await event.edit(f"<blockquote>{RLM}این دستور فقط داخل گروه قابل استفاده است.</blockquote>", parse_mode="html")
            return None
        try:
            target = await _resolve_group_user(client, event, arg)
        except Exception as exc:
            await event.edit(f"<blockquote>{RLM}کاربر پیدا نشد: <code>{escape(str(exc))}</code></blockquote>", parse_mode="html")
            return None
        if target is None:
            await event.edit(f"<blockquote>{RLM}روی پیام کاربر ریپلای کنید یا یوزرنیم/آیدی بدهید.</blockquote>", parse_mode="html")
            return None
        return target

    @register_outgoing(
        client,
        prefix,
        "ban",
        "مسدود کردن کاربر در گروه (ریپلای یا آیدی)",
        has_args=True,
        category=CATEGORY,
    )
    async def ban_handler(event):
        target = await _require_group_target(event, event.pattern_match.group(1) or "")
        if not target:
            return
        try:
            await client.edit_permissions(event.chat_id, target.id, view_messages=False)
            await event.edit(
                f"<code>group.suyred // ban</code>\n\n<blockquote>{RLM}کاربر <code>{target.id}</code> مسدود شد.</blockquote>",
                parse_mode="html",
            )
        except (ChatAdminRequiredError, UserAdminInvalidError):
            await event.edit(f"<blockquote>{RLM}دسترسی ادمین کافی ندارید.</blockquote>", parse_mode="html")

    @register_outgoing(
        client,
        prefix,
        "unban",
        "رفع مسدودیت کاربر در گروه (ریپلای یا آیدی)",
        has_args=True,
        category=CATEGORY,
    )
    async def unban_handler(event):
        target = await _require_group_target(event, event.pattern_match.group(1) or "")
        if not target:
            return
        try:
            await client.edit_permissions(event.chat_id, target.id, view_messages=True)
            await event.edit(
                f"<code>group.suyred // unban</code>\n\n<blockquote>{RLM}مسدودیت کاربر <code>{target.id}</code> رفع شد.</blockquote>",
                parse_mode="html",
            )
        except (ChatAdminRequiredError, UserAdminInvalidError):
            await event.edit(f"<blockquote>{RLM}دسترسی ادمین کافی ندارید.</blockquote>", parse_mode="html")

    @register_outgoing(
        client,
        prefix,
        "mute",
        "سکوت کاربر در گروه (.mute [دقیقه] با ریپلای)",
        has_args=True,
        category=CATEGORY,
    )
    async def mute_handler(event):
        arg = (event.pattern_match.group(1) or "").strip()
        minutes = None
        if event.is_reply and arg.isdigit():
            minutes = int(arg)
        target = await _require_group_target(event, "" if event.is_reply else arg)
        if not target:
            return
        try:
            kwargs = {"send_messages": False}
            if minutes:
                kwargs["until_date"] = timedelta(minutes=minutes)
            await client.edit_permissions(event.chat_id, target.id, **kwargs)
            dur = f" ({minutes} دقیقه)" if minutes else ""
            await event.edit(
                f"<code>group.suyred // mute</code>\n\n<blockquote>{RLM}کاربر <code>{target.id}</code> سکوت شد{escape(dur)}.</blockquote>",
                parse_mode="html",
            )
        except (ChatAdminRequiredError, UserAdminInvalidError):
            await event.edit(f"<blockquote>{RLM}دسترسی ادمین کافی ندارید.</blockquote>", parse_mode="html")

    @register_outgoing(
        client,
        prefix,
        "unmute",
        "رفع سکوت کاربر در گروه (ریپلای یا آیدی)",
        has_args=True,
        category=CATEGORY,
    )
    async def unmute_handler(event):
        target = await _require_group_target(event, event.pattern_match.group(1) or "")
        if not target:
            return
        try:
            await client.edit_permissions(event.chat_id, target.id, send_messages=True)
            await event.edit(
                f"<code>group.suyred // unmute</code>\n\n<blockquote>{RLM}سکوت کاربر <code>{target.id}</code> برداشته شد.</blockquote>",
                parse_mode="html",
            )
        except (ChatAdminRequiredError, UserAdminInvalidError):
            await event.edit(f"<blockquote>{RLM}دسترسی ادمین کافی ندارید.</blockquote>", parse_mode="html")

    @register_outgoing(
        client,
        prefix,
        "pin",
        "سنجاق کردن پیام ریپلای‌شده (.pin [silent])",
        has_args=True,
        category=CATEGORY,
    )
    async def pin_handler(event):
        if not event.is_reply:
            await event.edit(f"<blockquote>{RLM}روی پیام مورد نظر ریپلای کنید.</blockquote>", parse_mode="html")
            return
        silent = (event.pattern_match.group(1) or "").strip().lower() == "silent"
        try:
            await client.pin_message(event.chat_id, event.reply_to_msg_id, notify=not silent)
            await event.edit(
                f"<code>group.suyred // pin</code>\n\n<blockquote>{RLM}پیام سنجاق شد.</blockquote>",
                parse_mode="html",
            )
        except ChatAdminRequiredError:
            await event.edit(f"<blockquote>{RLM}دسترسی سنجاق پیام ندارید.</blockquote>", parse_mode="html")

    @register_outgoing(
        client,
        prefix,
        "unpin",
        "برداشتن سنجاق پیام ریپلای‌شده یا آخرین پین",
        category=CATEGORY,
    )
    async def unpin_handler(event):
        try:
            msg_id = event.reply_to_msg_id if event.is_reply else None
            await client.unpin_message(event.chat_id, msg_id)
            await event.edit(
                f"<code>group.suyred // unpin</code>\n\n<blockquote>{RLM}سنجاق پیام برداشته شد.</blockquote>",
                parse_mode="html",
            )
        except ChatAdminRequiredError:
            await event.edit(f"<blockquote>{RLM}دسترسی برداشتن سنجاق ندارید.</blockquote>", parse_mode="html")

    @register_outgoing(
        client,
        prefix,
        "welcome",
        "خوش‌آمدگویی خودکار گروه (.welcome on|off|<متن>)",
        has_args=True,
        category=CATEGORY,
    )
    async def welcome_handler(event):
        if event.is_private:
            await event.edit(f"<blockquote>{RLM}این دستور مخصوص گروه‌هاست.</blockquote>", parse_mode="html")
            return
        arg = (event.pattern_match.group(1) or "").strip()
        chat_key = str(event.chat_id)

        if arg.lower() == "off":
            store.welcomes.pop(chat_key, None)
            store.save()
            await event.edit(
                f"<code>group.suyred // welcome</code>\n\n<blockquote>{RLM}خوش‌آمدگویی گروه خاموش شد.</blockquote>",
                parse_mode="html",
            )
            return

        if not arg or arg.lower() == "on":
            store.welcomes[chat_key] = "سلام {mention}، به گروه خوش آمدید."
        else:
            store.welcomes[chat_key] = arg
        store.save()
        await event.edit(
            f"<code>group.suyred // welcome</code>\n\n"
            f"<blockquote>{RLM}متن خوش‌آمدگویی ثبت شد:\n{RLM}<code>{escape(store.welcomes[chat_key])}</code></blockquote>",
            parse_mode="html",
        )

    @register_outgoing(
        client,
        prefix,
        "tagall",
        "تگ کردن اعضای گروه با تاخیر ایمن (.tagall [متن])",
        has_args=True,
        category=CATEGORY,
    )
    async def tagall_handler(event):
        if event.is_private:
            await event.edit(f"<blockquote>{RLM}این دستور مخصوص گروه‌هاست.</blockquote>", parse_mode="html")
            return
        if event.chat_id in tagall_running:
            await event.edit(f"<blockquote>{RLM}یک عملیات تگ‌کردن در این چت در حال اجراست.</blockquote>", parse_mode="html")
            return

        note = (event.pattern_match.group(1) or "").strip() or "توجه لطفا"
        await event.delete()

        tagall_running.add(event.chat_id)
        try:
            mentions = []
            async for member in client.iter_participants(event.chat_id, limit=MAX_TAGALL_MEMBERS):
                if getattr(member, "bot", False) or getattr(member, "deleted", False):
                    continue
                name = escape(
                    getattr(member, "first_name", None) or getattr(member, "username", None) or "کاربر"
                )
                mentions.append(f"<a href=\"tg://user?id={member.id}\">{name}</a>")

            for i in range(0, len(mentions), 5):
                chunk = " | ".join(mentions[i : i + 5])
                try:
                    await client.send_message(
                        event.chat_id,
                        f"<b>{escape(note)}</b>\n{chunk}",
                        parse_mode="html",
                    )
                except FloodWaitError as exc:
                    await asyncio.sleep(exc.seconds + 1)
                except RPCError:
                    break
                await asyncio.sleep(1.5)
        finally:
            tagall_running.discard(event.chat_id)

    @client.on(events.ChatAction)
    async def welcome_listener(event):
        if not (event.user_joined or event.user_added):
            return
        template = store.welcomes.get(str(event.chat_id))
        if not template:
            return
        user = await event.get_user()
        if not user or getattr(user, "bot", False):
            return
        name = escape(getattr(user, "first_name", None) or "دوست عزیز")
        mention = f"<a href=\"tg://user?id={user.id}\">{name}</a>"
        text = escape(template).replace("{name}", name).replace("{mention}", mention)
        try:
            await event.reply(text, parse_mode="html")
        except (FloodWaitError, RPCError) as exc:
            logger.warning("Welcome message failed: %s", exc)
