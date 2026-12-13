"""Friend and Enemy target-list auto-reply plugin."""

from __future__ import annotations

from html import escape
import json
import logging
from pathlib import Path
import random
import time

from telethon import events
from telethon.errors import FloodWaitError, RPCError

from plugins import LRM, RLM, register_outgoing

logger = logging.getLogger(__name__)

DATA_FILE = Path("data/relations.json")
COOLDOWN_SECONDS = 2.0

DEFAULT_FRIEND_PHRASES = [
    "دمت گرم رفیق.",
    "همیشه باعث افتخاری.",
    "خوشحالم که هستی رفیق.",
    "بهترین رفیق دنیا.",
]

DEFAULT_ENEMY_PHRASES = [
    "باز تو اومدی؟",
    "حوصله‌ت سر رفته دوباره؟",
    "یه نفس عمیق بکش، آروم باش.",
    "باشه، تو راست میگی.",
]


class RelationsStore:
    """Persists friend/enemy user IDs, mode toggles, and custom reply phrases."""

    def __init__(self, path: Path = DATA_FILE) -> None:
        self.path = path
        self.friend_mode: bool = False
        self.enemy_mode: bool = False
        self.friends: list[int] = []
        self.enemies: list[int] = []
        self.friend_phrases: list[str] = list(DEFAULT_FRIEND_PHRASES)
        self.enemy_phrases: list[str] = list(DEFAULT_ENEMY_PHRASES)
        self._last_reply_at: dict[int, float] = {}
        self.load()

    def load(self) -> None:
        if not self.path.exists():
            return
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            self.friend_mode = bool(raw.get("friend_mode", False))
            self.enemy_mode = bool(raw.get("enemy_mode", False))
            self.friends = [int(x) for x in raw.get("friends", [])]
            self.enemies = [int(x) for x in raw.get("enemies", [])]
            if raw.get("friend_phrases"):
                self.friend_phrases = list(raw["friend_phrases"])
            if raw.get("enemy_phrases"):
                self.enemy_phrases = list(raw["enemy_phrases"])
        except Exception as exc:
            logger.warning("Could not load relations data: %s", exc)

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "friend_mode": self.friend_mode,
            "enemy_mode": self.enemy_mode,
            "friends": self.friends,
            "enemies": self.enemies,
            "friend_phrases": self.friend_phrases,
            "enemy_phrases": self.enemy_phrases,
        }
        self.path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


async def _resolve_target_id(event, arg: str) -> int | None:
    if event.is_reply:
        reply = await event.get_reply_message()
        if reply and reply.sender_id:
            return int(reply.sender_id)
    cleaned = arg.strip()
    if cleaned.lstrip("-").isdigit():
        return int(cleaned)
    return None


def setup(client, prefix: str, start_time: float) -> None:
    """Register friend and enemy mode commands and incoming listener."""
    store = RelationsStore()

    async def _add_target(event, kind: str, arg: str) -> None:
        uid = await _resolve_target_id(event, arg)
        if uid is None or uid <= 0 or uid == event.sender_id:
            await event.edit(
                f"<blockquote>{RLM}روی پیام کاربر ریپلای کنید یا آیدی معتبر وارد کنید.</blockquote>",
                parse_mode="html",
            )
            return

        target_list = store.friends if kind == "friend" else store.enemies
        other_list = store.enemies if kind == "friend" else store.friends

        if uid in other_list:
            other_list.remove(uid)
        if uid not in target_list:
            target_list.append(uid)
        store.save()
        label = "دوستان" if kind == "friend" else "دشمنان"
        await event.edit(
            f"<code>rel.suyred // {kind}</code>\n\n"
            f"<blockquote>{RLM}کاربر <code>{uid}</code> به لیست {label} اضافه شد.</blockquote>",
            parse_mode="html",
        )

    async def _remove_target(event, kind: str, arg: str) -> None:
        uid = await _resolve_target_id(event, arg)
        if uid is None or uid <= 0:
            await event.edit(
                f"<blockquote>{RLM}روی پیام کاربر ریپلای کنید یا آیدی وارد کنید.</blockquote>",
                parse_mode="html",
            )
            return

        target_list = store.friends if kind == "friend" else store.enemies
        label = "دوستان" if kind == "friend" else "دشمنان"
        if uid in target_list:
            target_list.remove(uid)
            store.save()
            await event.edit(
                f"<code>rel.suyred // un{kind}</code>\n\n"
                f"<blockquote>{RLM}کاربر <code>{uid}</code> از لیست {label} حذف شد.</blockquote>",
                parse_mode="html",
            )
        else:
            await event.edit(
                f"<blockquote>{RLM}کاربر <code>{uid}</code> در لیست {label} نیست.</blockquote>",
                parse_mode="html",
            )

    async def _toggle_mode(event, kind: str, arg: str) -> None:
        val = arg.strip().lower()
        label = "حالت دوست" if kind == "friend" else "حالت دشمن"
        if val not in ("on", "off"):
            current = store.friend_mode if kind == "friend" else store.enemy_mode
            await event.edit(
                f"<code>rel.suyred // {kind}mode</code>\n\n"
                f"<blockquote>{RLM}وضعیت <b>{label}</b>: <code>{'روشن' if current else 'خاموش'}</code></blockquote>",
                parse_mode="html",
            )
            return

        enabled = val == "on"
        if kind == "friend":
            store.friend_mode = enabled
        else:
            store.enemy_mode = enabled
        store.save()
        await event.edit(
            f"<code>rel.suyred // {kind}mode</code>\n\n"
            f"<blockquote>{RLM}<b>{label}</b> روی <code>{'روشن' if enabled else 'خاموش'}</code> تنظیم شد.</blockquote>",
            parse_mode="html",
        )

    @register_outgoing(client, prefix, "friend", "افزودن کاربر به لیست دوستان (ریپلای یا آیدی)", has_args=True, category="دوست و دشمن")
    async def friend_handler(event):
        await _add_target(event, "friend", event.pattern_match.group(1) or "")

    @register_outgoing(client, prefix, "unfriend", "حذف کاربر از لیست دوستان", has_args=True, category="دوست و دشمن")
    async def unfriend_handler(event):
        await _remove_target(event, "friend", event.pattern_match.group(1) or "")

    @register_outgoing(client, prefix, "friendmode", "روشن/خاموش کردن حالت دوست (.friendmode on|off)", has_args=True, category="دوست و دشمن")
    async def friendmode_handler(event):
        await _toggle_mode(event, "friend", event.pattern_match.group(1) or "")

    @register_outgoing(client, prefix, "friendlist", "نمایش لیست آیدی دوستان", category="دوست و دشمن")
    async def friendlist_handler(event):
        ids = ", ".join(f"<code>{u}</code>" for u in store.friends) or "خالی"
        await event.edit(
            f"<code>rel.suyred // friends</code>\n\n"
            f"<blockquote>{RLM}وضعیت: <code>{'روشن' if store.friend_mode else 'خاموش'}</code>\n{RLM}{ids}</blockquote>",
            parse_mode="html",
        )

    @register_outgoing(client, prefix, "friendadd", "افزودن جمله دلخواه به پاسخ دوستانه", has_args=True, category="دوست و دشمن")
    async def friendadd_handler(event):
        text = (event.pattern_match.group(1) or "").strip()
        if not text:
            await event.edit(f"<blockquote>{RLM}متن پیام را وارد کنید: {LRM}<code>{escape(prefix)}friendadd سلام</code></blockquote>", parse_mode="html")
            return
        store.friend_phrases.append(text)
        store.save()
        await event.edit(f"<blockquote>{RLM}جمله به لیست پاسخ دوستان اضافه شد.</blockquote>", parse_mode="html")

    @register_outgoing(client, prefix, "enemy", "افزودن کاربر به لیست دشمنان (ریپلای یا آیدی)", has_args=True, category="دوست و دشمن")
    async def enemy_handler(event):
        await _add_target(event, "enemy", event.pattern_match.group(1) or "")

    @register_outgoing(client, prefix, "unenemy", "حذف کاربر از لیست دشمنان", has_args=True, category="دوست و دشمن")
    async def unenemy_handler(event):
        await _remove_target(event, "enemy", event.pattern_match.group(1) or "")

    @register_outgoing(client, prefix, "enemymode", "روشن/خاموش کردن حالت دشمن (.enemymode on|off)", has_args=True, category="دوست و دشمن")
    async def enemymode_handler(event):
        await _toggle_mode(event, "enemy", event.pattern_match.group(1) or "")

    @register_outgoing(client, prefix, "enemylist", "نمایش لیست آیدی دشمنان", category="دوست و دشمن")
    async def enemylist_handler(event):
        ids = ", ".join(f"<code>{u}</code>" for u in store.enemies) or "خالی"
        await event.edit(
            f"<code>rel.suyred // enemies</code>\n\n"
            f"<blockquote>{RLM}وضعیت: <code>{'روشن' if store.enemy_mode else 'خاموش'}</code>\n{RLM}{ids}</blockquote>",
            parse_mode="html",
        )

    @register_outgoing(client, prefix, "enemyadd", "افزودن جمله دلخواه به پاسخ حالت دشمن", has_args=True, category="دوست و دشمن")
    async def enemyadd_handler(event):
        text = (event.pattern_match.group(1) or "").strip()
        if not text:
            await event.edit(f"<blockquote>{RLM}متن پیام را وارد کنید: {LRM}<code>{escape(prefix)}enemyadd ...</code></blockquote>", parse_mode="html")
            return
        store.enemy_phrases.append(text)
        store.save()
        await event.edit(f"<blockquote>{RLM}جمله به لیست پاسخ دشمنان اضافه شد.</blockquote>", parse_mode="html")

    @client.on(events.NewMessage(incoming=True))
    async def relations_auto_reply(event):
        if event.out or (event.is_channel and not event.is_group):
            return
        uid = event.sender_id
        if not uid:
            return

        phrases: list[str] | None = None
        if store.enemy_mode and uid in store.enemies:
            phrases = store.enemy_phrases
        elif store.friend_mode and uid in store.friends:
            phrases = store.friend_phrases

        if not phrases:
            return

        now = time.monotonic()
        last = store._last_reply_at.get(uid, 0.0)
        if now - last < COOLDOWN_SECONDS:
            return

        store._last_reply_at[uid] = now
        try:
            await event.reply(random.choice(phrases))
        except FloodWaitError as exc:
            logger.warning("FloodWait in relations auto-reply: %ds", exc.seconds)
            store._last_reply_at[uid] = now + exc.seconds
        except RPCError as exc:
            logger.warning("Relations reply failed: %s", exc)
