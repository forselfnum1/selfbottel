"""Interactive clickable inline panel (Suyred Panel) via optional BotFather helper bot."""

from __future__ import annotations

import logging
import os

from telethon import Button, events

from plugins import (
    COMMAND_CATEGORIES,
    COMMAND_HELP,
    RLM,
    format_category_commands,
    format_help_pages,
    ordered_categories,
    register_outgoing,
)

logger = logging.getLogger(__name__)

PANEL_HEADER = (
    f"<code>sys.suyred // panel</code>\n\n"
    f"{RLM}<b>Suyred Panel</b>\n\n"
    f"<blockquote>{RLM}دسته‌بندی مورد نظر را از دکمه‌های زیر انتخاب کنید.</blockquote>"
)


def _panel_buttons() -> list[list]:
    """Build a balanced 2-column inline keyboard without emoji clutter."""
    cats = ordered_categories()
    rows: list[list] = []
    row: list = []
    for idx, cat in enumerate(cats):
        count = len(COMMAND_CATEGORIES.get(cat, []))
        row.append(Button.inline(f"{cat} ({count})", data=f"panel:cat:{idx}".encode("utf-8")))
        if len(row) == 2:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    rows.append([Button.inline("بستن پنل", data=b"panel:close")])
    return rows


def setup(client, prefix: str, start_time: float) -> None:
    """Register the .panel command on the user selfbot."""

    @register_outgoing(
        client,
        prefix,
        "panel",
        "باز کردن پنل دکمه‌دار Suyred Panel",
        category="عمومی",
    )
    async def panel_handler(event):
        helper_username = os.getenv("HELPER_BOT_USERNAME", "").strip().lstrip("@")
        helper_token = os.getenv("HELPER_BOT_TOKEN", "").strip()

        if helper_username and helper_token:
            try:
                results = await client.inline_query(helper_username, "suyred_panel")
                if results:
                    await results[0].click(event.chat_id, reply_to=event.reply_to_msg_id)
                    await event.delete()
                    return
            except Exception as exc:
                logger.warning("Inline panel failed, falling back to text menu: %s", exc)

        pages = format_help_pages(prefix)
        hint = (
            f"\n\n<blockquote>{RLM}برای فعال‌سازی دکمه‌ها، توکن ربات <b>@BotFather</b> را در "
            "<code>HELPER_BOT_TOKEN</code> و یوزرنیم را در <code>HELPER_BOT_USERNAME</code> قرار دهید.</blockquote>"
        )
        await event.edit(pages[0] + (hint if len(pages) == 1 else ""), parse_mode="html")
        for idx, extra_page in enumerate(pages[1:], start=1):
            suffix = hint if idx == len(pages) - 1 else ""
            await event.respond(extra_page + suffix, parse_mode="html")


def setup_bot(bot_client, owner_id: int, prefix: str) -> None:
    """Register InlineQuery and CallbackQuery handlers on the helper bot."""

    @bot_client.on(events.InlineQuery)
    async def inline_handler(event):
        if event.sender_id != owner_id:
            return
        if event.text.strip() != "suyred_panel":
            return
        builder = event.builder
        result = builder.article(
            title="Suyred Panel",
            description=f"{len(COMMAND_HELP)} دستور در {len(COMMAND_CATEGORIES)} دسته",
            text=PANEL_HEADER,
            parse_mode="html",
            buttons=_panel_buttons(),
        )
        await event.answer([result], cache_time=0)

    @bot_client.on(events.CallbackQuery(pattern=b"^panel:"))
    async def callback_handler(event):
        if event.sender_id != owner_id:
            await event.answer("دسترسی فقط برای مالک ربات مجاز است.", alert=True)
            return

        data = event.data.decode("utf-8")
        if data == "panel:home":
            await event.edit(PANEL_HEADER, parse_mode="html", buttons=_panel_buttons())
            return

        if data == "panel:close":
            await event.edit(
                f"<code>sys.suyred // closed</code>\n\n"
                f"<blockquote>{RLM}پنل <b>Suyred Panel</b> بسته شد.</blockquote>",
                parse_mode="html",
            )
            return

        if data.startswith("panel:cat:"):
            idx_str = data.split(":")[-1]
            cats = ordered_categories()
            if not idx_str.isdigit() or int(idx_str) >= len(cats):
                await event.answer("دسته مورد نظر یافت نشد.", alert=True)
                return
            cat = cats[int(idx_str)]
            text = format_category_commands(prefix, cat)
            buttons = [
                [
                    Button.inline("← بازگشت", data=b"panel:home"),
                    Button.inline("بستن", data=b"panel:close"),
                ]
            ]
            await event.edit(text, parse_mode="html", buttons=buttons)
