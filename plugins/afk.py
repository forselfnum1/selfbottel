"""AFK (Away From Keyboard) auto-reply plugin."""

from __future__ import annotations

from html import escape
import logging
import time

from telethon import events
from telethon.errors import FloodWaitError, RPCError

from plugins import RLM, register_outgoing

logger = logging.getLogger(__name__)


class AFKState:
    """In-memory AFK state."""

    def __init__(self) -> None:
        self.enabled: bool = False
        self.reason: str = ""
        self.since: float = 0.0
        self.replied_chats: set[int] = set()

    def enable(self, reason: str) -> None:
        self.enabled = True
        self.reason = reason.strip()
        self.since = time.time()
        self.replied_chats.clear()

    def disable(self) -> float:
        duration = time.time() - self.since if self.since else 0.0
        self.enabled = False
        self.reason = ""
        self.since = 0.0
        self.replied_chats.clear()
        return duration


def _fmt_duration(seconds: float) -> str:
    total = max(1, int(seconds))
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    parts = []
    if hours:
        parts.append(f"{hours}h")
    if minutes:
        parts.append(f"{minutes}m")
    parts.append(f"{secs}s")
    return " ".join(parts)


def setup(client, prefix: str, start_time: float) -> None:
    """Register AFK commands and incoming auto-reply listener."""
    state = AFKState()

    @register_outgoing(client, prefix, "afk", "فعال کردن حالت آفلاین/مشغول (.afk [دلیل])", has_args=True, category="ابزارها")
    async def afk_handler(event):
        reason = (event.pattern_match.group(1) or "").strip()
        state.enable(reason)
        reason_line = f"\n{RLM}• دلیل: {escape(reason)}" if reason else ""
        await event.edit(
            f"<code>tools.suyred // afk</code>\n\n"
            f"<blockquote>{RLM}حالت AFK فعال شد.{reason_line}</blockquote>",
            parse_mode="html",
        )

    @register_outgoing(client, prefix, "unafk", "غیرفعال کردن حالت AFK", category="ابزارها")
    async def unafk_handler(event):
        if not state.enabled:
            await event.edit(f"<blockquote>{RLM}حالت AFK فعال نیست.</blockquote>", parse_mode="html")
            return
        dur = _fmt_duration(state.disable())
        await event.edit(
            f"<code>tools.suyred // afk</code>\n\n"
            f"<blockquote>{RLM}حالت AFK پس از <code>{escape(dur)}</code> خاموش شد.</blockquote>",
            parse_mode="html",
        )

    @client.on(events.NewMessage(outgoing=True, forwards=False))
    async def auto_unafk(event):
        if not state.enabled:
            return
        text = (event.raw_text or "").strip()
        if text.startswith(f"{prefix}afk") or text == f"{prefix}unafk":
            return
        state.disable()

    @client.on(events.NewMessage(incoming=True))
    async def afk_auto_reply(event):
        if not state.enabled or event.out:
            return
        if not (event.is_private or event.mentioned):
            return
        sender = await event.get_sender()
        if getattr(sender, "bot", False):
            return
        if event.chat_id in state.replied_chats:
            return

        state.replied_chats.add(event.chat_id)
        dur = _fmt_duration(time.time() - state.since)
        reason_line = f"\n{RLM}• دلیل: {escape(state.reason)}" if state.reason else ""
        try:
            await event.reply(
                f"<code>sys.suyred // afk</code>\n\n"
                f"<blockquote>{RLM}در حال حاضر آنلاین نیستم (از <code>{escape(dur)}</code> پیش).{reason_line}</blockquote>",
                parse_mode="html",
            )
        except (FloodWaitError, RPCError) as exc:
            logger.warning("AFK reply failed: %s", exc)
