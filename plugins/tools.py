"""Message, utility, translator, calculator, reminder, whois, restricted saver, and filters."""

from __future__ import annotations

import ast
import asyncio
from html import escape
import json
import logging
import math
import operator
from pathlib import Path
import re
import time
import urllib.parse
import urllib.request

from telethon import events
from telethon.errors import FloodWaitError, MessageDeleteForbiddenError, RPCError
from telethon.tl.functions.users import GetFullUserRequest

from plugins import LRM, RLM, register_outgoing

logger = logging.getLogger(__name__)

CATEGORY = "ابزارها"
FILTERS_FILE = Path("data/filters.json")
FILTER_COOLDOWN = 3.0
MAX_MEDIA_BYTES = 50 * 1024 * 1024
MAX_ACTIVE_REMINDERS = 20

_SAFE_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
}
_SAFE_UNARY = {ast.UAdd: operator.pos, ast.USub: operator.neg}
_SAFE_FUNCS = {
    "sqrt": math.sqrt,
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "log": math.log10,
    "ln": math.log,
    "abs": abs,
    "round": round,
}
_SAFE_CONSTS = {"pi": math.pi, "e": math.e}


def safe_eval_math(expr: str) -> float | int:
    """Safely evaluate a bounded arithmetic expression via Python's AST."""
    cleaned = expr.replace("×", "*").replace("÷", "/").replace("^", "**").strip()
    if len(cleaned) > 120:
        raise ValueError("عبارت ریاضی بیش از حد طولانی است.")
    node = ast.parse(cleaned, mode="eval").body

    def _eval(n):
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)) and not isinstance(n.value, bool):
            if abs(n.value) > 1e12:
                raise ValueError("عدد ورودی بیش از حد بزرگ است.")
            return n.value
        if isinstance(n, ast.Name) and n.id in _SAFE_CONSTS:
            return _SAFE_CONSTS[n.id]
        if isinstance(n, ast.UnaryOp) and type(n.op) in _SAFE_UNARY:
            return _SAFE_UNARY[type(n.op)](_eval(n.operand))
        if isinstance(n, ast.BinOp):
            if isinstance(n.op, ast.Pow):
                base, exp = _eval(n.left), _eval(n.right)
                if abs(base) > 1e6 or abs(exp) > 100:
                    raise ValueError("محدوده توان مجاز نیست.")
                res = base**exp
            elif type(n.op) in _SAFE_OPS:
                res = _SAFE_OPS[type(n.op)](_eval(n.left), _eval(n.right))
            else:
                raise ValueError("عملگر غیرمجاز.")
            if isinstance(res, (int, float)) and abs(res) > 1e18:
                raise ValueError("نتیجه از محدوده مجاز بزرگ‌تر است.")
            return res
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in _SAFE_FUNCS:
            if len(n.args) != 1 or n.keywords:
                raise ValueError("تعداد آرگومان تابع نامعتبر است.")
            return _SAFE_FUNCS[n.func.id](_eval(n.args[0]))
        raise ValueError("عبارت یا عملگر غیرمجاز در محاسبه.")

    return _eval(node)


def _translate_sync(text: str, target_lang: str) -> str:
    params = urllib.parse.urlencode(
        {
            "client": "gtx",
            "sl": "auto",
            "tl": target_lang,
            "dt": "t",
            "q": text[:2000],
        }
    )
    url = f"https://translate.googleapis.com/translate_a/single?{params}"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=10) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return "".join(chunk[0] for chunk in data[0] if chunk and chunk[0])


def _parse_tg_link(link: str) -> tuple[str | int, int] | None:
    m_priv = re.match(r"^https?://t\.me/c/(\d+)/(\d+)", link.strip())
    if m_priv:
        return int(f"-100{m_priv.group(1)}"), int(m_priv.group(2))
    m_pub = re.match(r"^https?://t\.me/([A-Za-z0-9_]+)/(\d+)", link.strip())
    if m_pub:
        return m_pub.group(1), int(m_pub.group(2))
    return None


class FilterStore:
    """Persists keyword auto-reply triggers."""

    def __init__(self, path: Path = FILTERS_FILE) -> None:
        self.path = path
        self.filters: dict[str, str] = {}
        self.load()

    def load(self) -> None:
        if not self.path.exists():
            return
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                self.filters = {str(k).lower(): str(v) for k, v in raw.items()}
        except Exception as exc:
            logger.warning("Could not load filters: %s", exc)

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            json.dumps(self.filters, ensure_ascii=False, indent=2), encoding="utf-8"
        )


def setup(client, prefix: str, start_time: float) -> None:
    """Register message utilities, translator, calculator, reminders, whois, steal, and filters."""
    filter_store = FilterStore()
    filter_cooldowns: dict[int, float] = {}
    reminder_tasks: set[asyncio.Task] = set()

    @register_outgoing(client, prefix, "del", "حذف پیام ریپلای‌شده و دستور", category=CATEGORY)
    async def del_handler(event):
        if event.is_reply:
            reply = await event.get_reply_message()
            if reply:
                try:
                    await reply.delete()
                except MessageDeleteForbiddenError:
                    pass
        await event.delete()

    @register_outgoing(
        client,
        prefix,
        "purge",
        "پاکسازی دسته‌جمعی پیام‌ها (ریپلای یا .purge <تعداد>)",
        has_args=True,
        category=CATEGORY,
    )
    async def purge_handler(event):
        arg = (event.pattern_match.group(1) or "").strip()
        ids_to_delete = [event.id]

        if event.is_reply:
            reply = await event.get_reply_message()
            if reply:
                async for msg in client.iter_messages(
                    event.chat_id, min_id=reply.id - 1, max_id=event.id
                ):
                    ids_to_delete.append(msg.id)
        elif arg.isdigit():
            count = min(int(arg), 100)
            async for msg in client.iter_messages(event.chat_id, limit=count + 1):
                ids_to_delete.append(msg.id)
        else:
            await event.edit(
                f"<blockquote>{RLM}روی پیام ریپلای کنید یا بزنید: {LRM}<code>{escape(prefix)}purge 10</code></blockquote>",
                parse_mode="html",
            )
            return

        unique_ids = list(dict.fromkeys(ids_to_delete))
        for i in range(0, len(unique_ids), 100):
            chunk = unique_ids[i : i + 100]
            try:
                await client.delete_messages(event.chat_id, chunk)
            except MessageDeleteForbiddenError:
                await event.edit(f"<blockquote>{RLM}دسترسی حذف برخی پیام‌ها وجود ندارد.</blockquote>", parse_mode="html")
                return

    @register_outgoing(
        client, prefix, "save", "ذخیره پیام ریپلای‌شده در Saved Messages", category=CATEGORY
    )
    async def save_handler(event):
        if not event.is_reply:
            await event.edit(
                f"<blockquote>{RLM}روی پیام ریپلای کنید و {LRM}<code>{escape(prefix)}save</code> بزنید.</blockquote>",
                parse_mode="html",
            )
            return
        reply = await event.get_reply_message()
        if not reply:
            await event.edit(f"<blockquote>{RLM}پیام پیدا نشد.</blockquote>", parse_mode="html")
            return
        await reply.forward_to("me")
        await event.edit(
            f"<code>tools.suyred // save</code>\n\n<blockquote>{RLM}در Saved Messages ذخیره شد.</blockquote>",
            parse_mode="html",
        )

    @register_outgoing(
        client,
        prefix,
        "steal",
        "ذخیره محتوا از کانال‌های قفل‌فوروارد (.steal <لینک پیام> یا ریپلای)",
        has_args=True,
        category=CATEGORY,
    )
    async def steal_handler(event):
        arg = (event.pattern_match.group(1) or "").strip()
        target_msg = None

        if arg:
            parsed = _parse_tg_link(arg)
            if not parsed:
                await event.edit(
                    f"<blockquote>{RLM}لینک معتبر تلگرام وارد کنید (مثال: <code>https://t.me/c/12345/67</code>).</blockquote>",
                    parse_mode="html",
                )
                return
            chat_ref, msg_id = parsed
            try:
                target_msg = await client.get_messages(chat_ref, ids=msg_id)
            except RPCError as exc:
                await event.edit(f"<blockquote>{RLM}خطا در دریافت پیام: <code>{escape(str(exc))}</code></blockquote>", parse_mode="html")
                return
        elif event.is_reply:
            target_msg = await event.get_reply_message()
        else:
            await event.edit(
                f"<blockquote>{RLM}لینک پیام بدهید یا ریپلای کنید: {LRM}<code>{escape(prefix)}steal</code></blockquote>",
                parse_mode="html",
            )
            return

        if not target_msg:
            await event.edit(f"<blockquote>{RLM}پیام پیدا نشد یا دسترسی به آن ندارید.</blockquote>", parse_mode="html")
            return

        caption = target_msg.text or ""
        if target_msg.media:
            file_size = getattr(getattr(target_msg, "file", None), "size", 0) or 0
            if file_size > MAX_MEDIA_BYTES:
                await event.edit(
                    f"<blockquote>{RLM}حجم فایل بیش از سقف مجاز (۵۰ مگابایت) است.</blockquote>",
                    parse_mode="html",
                )
                return
            await event.edit("<code>tools.suyred // downloading...</code>", parse_mode="html")
            tmp_dir = Path("data/tmp_steal")
            tmp_dir.mkdir(parents=True, exist_ok=True)
            path = await client.download_media(target_msg, file=str(tmp_dir))
            if not path:
                await event.edit(f"<blockquote>{RLM}دانلود مدیا ناموفق بود.</blockquote>", parse_mode="html")
                return
            try:
                await client.send_file("me", path, caption=caption[:1024])
            finally:
                Path(path).unlink(missing_ok=True)
        elif caption:
            await client.send_message("me", caption)
        else:
            await event.edit(f"<blockquote>{RLM}این پیام محتوای قابل ذخیره‌ای ندارد.</blockquote>", parse_mode="html")
            return

        await event.edit(
            f"<code>tools.suyred // steal</code>\n\n<blockquote>{RLM}محتوا در Saved Messages ذخیره شد.</blockquote>",
            parse_mode="html",
        )

    @register_outgoing(
        client,
        prefix,
        "type",
        "نمایش تایپ تدریجی متن (.type <متن>)",
        has_args=True,
        category=CATEGORY,
    )
    async def type_handler(event):
        text = (event.pattern_match.group(1) or "").strip()
        if not text:
            await event.edit(f"<blockquote>{RLM}متن را وارد کنید.</blockquote>", parse_mode="html")
            return
        if len(text) > 120:
            await event.edit(f"<blockquote>{RLM}حداکثر ۱۲۰ کاراکتر مجاز است.</blockquote>", parse_mode="html")
            return

        current = ""
        for ch in text:
            current += ch
            if ch != " ":
                await event.edit(current + "▌")
                await asyncio.sleep(0.06)
        await event.edit(text)

    @register_outgoing(
        client,
        prefix,
        "tr",
        "مترجم فوری متن یا پیام ریپلای‌شده (.tr [fa|en|...] [متن])",
        has_args=True,
        category=CATEGORY,
    )
    async def tr_handler(event):
        arg = (event.pattern_match.group(1) or "").strip()
        target_lang = "fa"
        text = ""
        lang_pattern = re.compile(r"^[a-z]{2}(?:-[a-z]{2})?$", re.IGNORECASE)

        if event.is_reply:
            reply = await event.get_reply_message()
            text = (reply.raw_text or "").strip() if reply else ""
            if arg and lang_pattern.match(arg):
                target_lang = arg.lower()
            elif arg:
                text = arg
        else:
            parts = arg.split(maxsplit=1)
            if len(parts) == 2 and lang_pattern.match(parts[0]):
                target_lang, text = parts[0].lower(), parts[1]
            else:
                text = arg

        if not text:
            await event.edit(
                f"<blockquote>{RLM}روی پیام ریپلای کنید ({LRM}<code>{escape(prefix)}tr fa</code>) یا متن بنویسید.</blockquote>",
                parse_mode="html",
            )
            return

        await event.edit("<code>tools.suyred // translating...</code>", parse_mode="html")
        try:
            translated = await asyncio.to_thread(_translate_sync, text, target_lang)
        except Exception as exc:
            await event.edit(
                f"<blockquote>{RLM}خطا در ترجمه: <code>{escape(str(exc))}</code></blockquote>",
                parse_mode="html",
            )
            return

        await event.edit(
            f"<code>tools.suyred // translate ({escape(target_lang)})</code>\n\n"
            f"<blockquote>{RLM}{escape(translated)}</blockquote>",
            parse_mode="html",
        )

    @register_outgoing(
        client,
        prefix,
        "calc",
        "ماشین‌حساب فوری (.calc 25*4+10)",
        has_args=True,
        category=CATEGORY,
    )
    async def calc_handler(event):
        expr = (event.pattern_match.group(1) or "").strip()
        if not expr:
            await event.edit(
                f"<blockquote>{RLM}مثال: {LRM}<code>{escape(prefix)}calc (25 * 4) + sqrt(81)</code></blockquote>",
                parse_mode="html",
            )
            return
        try:
            result = safe_eval_math(expr)
        except Exception as exc:
            await event.edit(
                f"<blockquote>{RLM}خطا در محاسبه: <code>{escape(str(exc))}</code></blockquote>",
                parse_mode="html",
            )
            return
        await event.edit(
            f"<code>tools.suyred // calc</code>\n\n"
            f"<blockquote><code>{escape(expr)}</code>\n= <b><code>{escape(str(result))}</code></b></blockquote>",
            parse_mode="html",
        )

    @register_outgoing(
        client,
        prefix,
        "remind",
        "یادآور شخصی در Saved Messages (.remind <دقیقه> <متن>)",
        has_args=True,
        category=CATEGORY,
    )
    async def remind_handler(event):
        arg = (event.pattern_match.group(1) or "").strip()
        parts = arg.split(maxsplit=1)
        if len(parts) < 2 or not parts[0].replace(".", "", 1).isdigit():
            await event.edit(
                f"<blockquote>{RLM}روش استفاده: {LRM}<code>{escape(prefix)}remind 15 تماس</code></blockquote>",
                parse_mode="html",
            )
            return

        if len(reminder_tasks) >= MAX_ACTIVE_REMINDERS:
            await event.edit(
                f"<blockquote>{RLM}حداکثر {MAX_ACTIVE_REMINDERS} یادآور هم‌زمان مجاز است.</blockquote>",
                parse_mode="html",
            )
            return

        minutes = float(parts[0])
        if minutes <= 0 or minutes > 10080:
            await event.edit(
                f"<blockquote>{RLM}زمان یادآور باید بین ۰.۱ تا ۱۰۰۸۰ دقیقه باشد.</blockquote>",
                parse_mode="html",
            )
            return
        note = parts[1].strip()

        async def _send_later() -> None:
            try:
                await asyncio.sleep(minutes * 60)
                await client.send_message(
                    "me",
                    f"<code>tools.suyred // reminder</code>\n\n<blockquote>{RLM}{escape(note)}</blockquote>",
                    parse_mode="html",
                )
            except asyncio.CancelledError:
                pass
            except Exception as exc:
                logger.warning("Reminder send failed: %s", exc)

        task = asyncio.create_task(_send_later())
        reminder_tasks.add(task)
        task.add_done_callback(reminder_tasks.discard)
        await event.edit(
            f"<code>tools.suyred // reminder</code>\n\n"
            f"<blockquote>{RLM}یادآور برای <code>{escape(parts[0])}</code> دقیقه دیگر تنظیم شد.</blockquote>",
            parse_mode="html",
        )

    @register_outgoing(
        client,
        prefix,
        "info",
        "نمایش اطلاعات کاربر ریپلای‌شده یا چت فعلی",
        category=CATEGORY,
    )
    async def info_handler(event):
        if event.is_reply:
            reply = await event.get_reply_message()
            sender = await reply.get_sender() if reply else None
            if sender:
                name = " ".join(
                    filter(None, [getattr(sender, "first_name", ""), getattr(sender, "last_name", "")])
                )
                username = f"@{sender.username}" if getattr(sender, "username", None) else "ندارد"
                await event.edit(
                    f"<code>tools.suyred // info</code>\n\n"
                    f"<blockquote>{RLM}• نام: {escape(name or 'نامشخص')}\n"
                    f"{RLM}• یوزرنیم: <code>{escape(username)}</code>\n"
                    f"{RLM}• آیدی: <code>{sender.id}</code>\n"
                    f"{RLM}• ربات: <code>{'بله' if getattr(sender, 'bot', False) else 'خیر'}</code></blockquote>",
                    parse_mode="html",
                )
                return

        chat = await event.get_chat()
        title = getattr(chat, "title", None) or getattr(chat, "first_name", "چت")
        username = f"@{chat.username}" if getattr(chat, "username", None) else "ندارد"
        await event.edit(
            f"<code>tools.suyred // chat-info</code>\n\n"
            f"<blockquote>{RLM}• عنوان: {escape(title)}\n"
            f"{RLM}• یوزرنیم: <code>{escape(username)}</code>\n"
            f"{RLM}• آیدی: <code>{event.chat_id}</code></blockquote>",
            parse_mode="html",
        )

    @register_outgoing(
        client,
        prefix,
        "whois",
        "اطلاعات کامل اکانت کاربر (ریپلای یا @username یا آیدی)",
        has_args=True,
        category=CATEGORY,
    )
    async def whois_handler(event):
        arg = (event.pattern_match.group(1) or "").strip()
        target = None
        try:
            if event.is_reply:
                reply = await event.get_reply_message()
                if reply and reply.sender_id:
                    target = await client.get_entity(reply.sender_id)
            elif arg:
                ref = int(arg) if arg.lstrip("-").isdigit() else arg
                target = await client.get_entity(ref)
            elif event.is_private:
                target = await event.get_chat()
        except Exception as exc:
            await event.edit(
                f"<blockquote>{RLM}کاربر پیدا نشد: <code>{escape(str(exc))}</code></blockquote>",
                parse_mode="html",
            )
            return

        if target is None:
            await event.edit(
                f"<blockquote>{RLM}روی کاربر ریپلای کنید یا بزنید: {LRM}<code>{escape(prefix)}whois @username</code></blockquote>",
                parse_mode="html",
            )
            return

        try:
            full = await client(GetFullUserRequest(target.id))
            bio = getattr(full.full_user, "about", "") or "ندارد"
            common = getattr(full.full_user, "common_chats_count", 0)
        except Exception:
            bio = "نامشخص"
            common = 0

        photos = await client.get_profile_photos(target.id, limit=0)
        photo_count = getattr(photos, "total", len(photos))
        name = " ".join(
            filter(None, [getattr(target, "first_name", ""), getattr(target, "last_name", "")])
        ).strip() or "نامشخص"
        username = f"@{target.username}" if getattr(target, "username", None) else "ندارد"
        dc_id = getattr(getattr(target, "photo", None), "dc_id", "نامشخص")

        await event.edit(
            f"<code>tools.suyred // whois</code>\n\n"
            f"{RLM}<b>مشخصات کاربر</b>\n\n"
            f"<blockquote>"
            f"{RLM}• نام: {escape(name)}\n"
            f"{RLM}• یوزرنیم: <code>{escape(username)}</code>\n"
            f"{RLM}• آیدی عددی: <code>{target.id}</code>\n"
            f"{RLM}• عکس پروفایل: <code>{photo_count}</code>\n"
            f"{RLM}• دیتاسنتر: <code>{dc_id}</code>\n"
            f"{RLM}• گروه‌های مشترک: <code>{common}</code>\n"
            f"{RLM}• ربات: <code>{'بله' if getattr(target, 'bot', False) else 'خیر'}</code>\n"
            f"{RLM}• بیو: {escape(bio)}"
            f"</blockquote>",
            parse_mode="html",
        )

    @register_outgoing(
        client,
        prefix,
        "filter",
        "پاسخ خودکار به کلمه خاص (.filter کلمه | پاسخ)",
        has_args=True,
        category=CATEGORY,
    )
    async def filter_handler(event):
        arg = (event.pattern_match.group(1) or "").strip()
        if "|" not in arg:
            await event.edit(
                f"<blockquote>{RLM}روش استفاده: {LRM}<code>{escape(prefix)}filter سلام | علیکم</code></blockquote>",
                parse_mode="html",
            )
            return
        trigger, reply_text = [part.strip() for part in arg.split("|", maxsplit=1)]
        if not trigger or not reply_text:
            await event.edit(f"<blockquote>{RLM}هم کلمه و هم متن پاسخ را بنویسید.</blockquote>", parse_mode="html")
            return
        filter_store.filters[trigger.lower()] = reply_text
        filter_store.save()
        await event.edit(
            f"<code>tools.suyred // filter</code>\n\n"
            f"<blockquote>{RLM}فیلتر برای <code>{escape(trigger)}</code> ذخیره شد.</blockquote>",
            parse_mode="html",
        )

    @register_outgoing(
        client,
        prefix,
        "delfilter",
        "حذف فیلتر کلمه (.delfilter <کلمه>)",
        has_args=True,
        category=CATEGORY,
    )
    async def delfilter_handler(event):
        trigger = (event.pattern_match.group(1) or "").strip().lower()
        if trigger in filter_store.filters:
            del filter_store.filters[trigger]
            filter_store.save()
            await event.edit(
                f"<code>tools.suyred // filter</code>\n\n"
                f"<blockquote>{RLM}فیلتر <code>{escape(trigger)}</code> حذف شد.</blockquote>",
                parse_mode="html",
            )
        else:
            await event.edit(
                f"<blockquote>{RLM}فیلتری برای <code>{escape(trigger)}</code> وجود ندارد.</blockquote>",
                parse_mode="html",
            )

    @register_outgoing(
        client, prefix, "filters", "نمایش لیست فیلترهای فعال", category=CATEGORY
    )
    async def filters_handler(event):
        if not filter_store.filters:
            await event.edit(f"<blockquote>{RLM}هیچ فیلتری تنظیم نشده است.</blockquote>", parse_mode="html")
            return
        lines = [
            f"{RLM}• <code>{escape(k)}</code> ← {escape(v[:40])}"
            for k, v in filter_store.filters.items()
        ]
        await event.edit(
            f"<code>tools.suyred // filters</code>\n\n<blockquote>" + "\n".join(lines) + "</blockquote>",
            parse_mode="html",
        )

    @client.on(events.NewMessage(incoming=True))
    async def filter_listener(event):
        if event.out or (event.is_channel and not event.is_group):
            return
        if not filter_store.filters or not event.raw_text:
            return
        sender = await event.get_sender()
        if getattr(sender, "bot", False):
            return
        text_lower = event.raw_text.strip().lower()
        matched_reply = None
        for trigger, resp in filter_store.filters.items():
            if text_lower == trigger or f" {trigger} " in f" {text_lower} ":
                matched_reply = resp
                break
        if not matched_reply:
            return
        now = time.monotonic()
        if now - filter_cooldowns.get(event.chat_id, 0.0) < FILTER_COOLDOWN:
            return
        filter_cooldowns[event.chat_id] = now
        try:
            await event.reply(matched_reply)
        except FloodWaitError as exc:
            filter_cooldowns[event.chat_id] = now + exc.seconds
        except RPCError as exc:
            logger.warning("Filter reply failed: %s", exc)
