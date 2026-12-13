"""Core selfbot commands: ping, alive, help, id."""

from __future__ import annotations

from html import escape
import platform
import time

import telethon

from plugins import (
    COMMAND_CATEGORIES,
    COMMAND_HELP,
    LRM,
    RLM,
    format_category_commands,
    format_help_pages,
    register_outgoing,
)


def _format_uptime(seconds: float) -> str:
    total = int(seconds)
    days, rem = divmod(total, 86400)
    hours, rem = divmod(rem, 3600)
    minutes, secs = divmod(rem, 60)
    parts = []
    if days:
        parts.append(f"{days}d")
    if hours:
        parts.append(f"{hours}h")
    if minutes:
        parts.append(f"{minutes}m")
    parts.append(f"{secs}s")
    return " ".join(parts)


def setup(client, prefix: str, start_time: float) -> None:
    """Register general utility commands."""

    @register_outgoing(client, prefix, "ping", "تست سرعت و پینگ ربات", category="عمومی")
    async def ping_handler(event):
        t0 = time.perf_counter()
        await event.edit("<code>sys.suyred // measuring...</code>", parse_mode="html")
        ms = (time.perf_counter() - t0) * 1000
        await event.edit(
            f"<code>sys.suyred // ping</code>\n\n"
            f"<blockquote>{RLM}تاخیر پاسخ: <code>{ms:.1f} ms</code></blockquote>",
            parse_mode="html",
        )

    @register_outgoing(client, prefix, "alive", "نمایش وضعیت آنلاین بودن و اطلاعات ربات", category="عمومی")
    async def alive_handler(event):
        uptime = _format_uptime(time.time() - start_time)
        text = (
            f"<code>sys.suyred // status</code>\n\n"
            f"{RLM}<b>وضعیت سلف‌بات: فعال</b>\n\n"
            f"<blockquote>"
            f"{RLM}• فعالیت: <code>{escape(uptime)}</code>\n"
            f"{RLM}• پایتون: <code>{escape(platform.python_version())}</code>\n"
            f"{RLM}• Telethon: <code>{escape(telethon.__version__)}</code>\n"
            f"{RLM}• پیشوند: {LRM}<code>{escape(prefix)}</code>"
            f"</blockquote>"
        )
        await event.edit(text, parse_mode="html")

    @register_outgoing(
        client,
        prefix,
        "help",
        "نمایش راهنمای دسته‌بندی‌شده (یا .help <نام دسته/دستور>)",
        has_args=True,
        category="عمومی",
    )
    async def help_handler(event):
        arg = (event.pattern_match.group(1) or "").strip()
        if arg:
            cmd_key = arg.lstrip(prefix).lower()
            if cmd_key in COMMAND_HELP:
                cat, desc = COMMAND_HELP[cmd_key]
                safe_desc = escape(desc).replace(escape(prefix), f"{LRM}{escape(prefix)}")
                await event.edit(
                    f"<code>sys.suyred // help</code>\n\n"
                    f"{RLM}<b>راهنمای دستور</b>\n\n"
                    f"<blockquote>{RLM}{LRM}<code>{escape(prefix + cmd_key)}</code>\n"
                    f"{RLM}دسته: <b>{escape(cat)}</b>\n"
                    f"{RLM}{safe_desc}</blockquote>",
                    parse_mode="html",
                )
                return
            if arg in COMMAND_CATEGORIES:
                await event.edit(format_category_commands(prefix, arg), parse_mode="html")
                return
            await event.edit(
                f"<blockquote>{RLM}دستور یا دسته <code>{escape(arg)}</code> پیدا نشد.</blockquote>",
                parse_mode="html",
            )
            return

        pages = format_help_pages(prefix)
        await event.edit(pages[0], parse_mode="html")
        for extra_page in pages[1:]:
            await event.respond(extra_page, parse_mode="html")

    @register_outgoing(client, prefix, "id", "نمایش آیدی عددی چت و کاربر", category="عمومی")
    async def id_handler(event):
        lines = [
            f"{RLM}• آیدی چت: <code>{event.chat_id}</code>",
            f"{RLM}• آیدی شما: <code>{event.sender_id}</code>",
        ]
        if event.is_reply:
            reply = await event.get_reply_message()
            if reply and reply.sender_id:
                lines.append(f"{RLM}• آیدی کاربر: <code>{reply.sender_id}</code>")
        await event.edit(
            f"<code>sys.suyred // id</code>\n\n<blockquote>" + "\n".join(lines) + "</blockquote>",
            parse_mode="html",
        )
