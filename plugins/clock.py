"""Live clock & Shamsi date in bio/name, plus profile clone/revert."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from html import escape
import logging
from pathlib import Path

from telethon.errors import FloodWaitError, RPCError
from telethon.tl.functions.account import UpdateProfileRequest
from telethon.tl.functions.photos import DeletePhotosRequest, UploadProfilePhotoRequest
from telethon.tl.functions.users import GetFullUserRequest
from telethon.tl.types import InputPhoto, User

from plugins import LRM, RLM, register_outgoing

logger = logging.getLogger(__name__)

# Default Iran Standard Time (UTC+03:30)
DEFAULT_TZ = timezone(timedelta(hours=3, minutes=30))
CATEGORY = "ساعت و پروفایل"
BACKUP_PHOTO_PATH = Path("data/orig_profile_photo.jpg")

DIGIT_FONTS: dict[str, str] = {
    "normal": "0123456789",
    "bold": "𝟎𝟏𝟐𝟑𝟒𝟓𝟔𝟕𝟖𝟗",
    "mono": "𝟶𝟷𝟸𝟹𝟺𝟻𝟼𝟽𝟾𝟿",
    "double": "𝟘𝟙𝟚𝟛𝟜𝟝𝟞𝟟𝟠𝟡",
    "sans": "𝟢𝟣𝟤𝟥𝟦𝟧𝟨𝟩𝟪𝟫",
    "sansbold": "𝟬𝟭𝟮𝟯𝟰𝟱𝟲𝟳𝟴𝟵",
    "super": "⁰¹²³⁴⁵⁶⁷⁸⁹",
    "sub": "₀₁₂₃₄₅₆₇₈₉",
    "circle": "⓪①②③④⑤⑥⑦⑧⑨",
    "persian": "۰۱۲۳۴۵۶۷۸۹",
}


def gregorian_to_jalali(gy: int, gm: int, gd: int) -> tuple[int, int, int]:
    """Convert Gregorian date to Jalali (Shamsi) year, month, day."""
    g_d_m = [0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334]
    gy2 = gy + 1 if gm > 2 else gy
    days = (
        355666
        + (365 * gy)
        + ((gy2 + 3) // 4)
        - ((gy2 + 99) // 100)
        + ((gy2 + 399) // 400)
        + gd
        + g_d_m[gm - 1]
    )
    jy = -1595 + (33 * (days // 12053))
    days %= 12053
    jy += 4 * (days // 1461)
    days %= 1461
    if days > 365:
        jy += (days - 1) // 365
        days = (days - 1) % 365
    if days < 186:
        jm = 1 + (days // 31)
        jd = 1 + (days % 31)
    else:
        jm = 7 + ((days - 186) // 30)
        jd = 1 + ((days - 186) % 30)
    return jy, jm, jd


def style_digits(text: str, font_name: str) -> str:
    """Translate ASCII digits 0-9 into the selected Unicode digit font."""
    digits = DIGIT_FONTS.get(font_name, DIGIT_FONTS["normal"])
    return text.translate(str.maketrans("0123456789", digits))


def format_time_with_font(dt: datetime, font_name: str) -> str:
    """Format HH:MM using the selected Unicode digit font."""
    return style_digits(dt.strftime("%H:%M"), font_name)


def format_shamsi_with_font(dt: datetime, font_name: str) -> str:
    """Format Jalali YYYY/MM/DD using the selected Unicode digit font."""
    jy, jm, jd = gregorian_to_jalali(dt.year, dt.month, dt.day)
    return style_digits(f"{jy:04d}/{jm:02d}/{jd:02d}", font_name)


class ClockManager:
    """Manages background updates for clock/date in bio & name, plus clone backup."""

    def __init__(self, client) -> None:
        self.client = client
        self.font: str = "bold"
        self.bio_enabled: bool = False
        self.bio_with_date: bool = False
        self.bio_template: str = "{time}"
        self.orig_bio: str | None = None

        self.name_enabled: bool = False
        self.name_template: str = "{time}"
        self.orig_last_name: str | None = None

        self.clone_backup: dict | None = None

        self._task: asyncio.Task | None = None
        self._last_bio_sent: str | None = None
        self._last_name_sent: str | None = None

    def ensure_loop(self) -> None:
        if self._task is None or self._task.done():
            self._task = asyncio.create_task(self._worker())

    def render_bio(self, now: datetime) -> str:
        time_str = format_time_with_font(now, self.font)
        date_str = format_shamsi_with_font(now, self.font)
        if self.bio_with_date and "{date}" not in self.bio_template:
            text = f"{date_str} | {self.bio_template.replace('{time}', time_str)}"
        else:
            text = self.bio_template.replace("{time}", time_str).replace("{date}", date_str)
        return text[:70]

    async def _worker(self) -> None:
        while self.bio_enabled or self.name_enabled:
            try:
                now = datetime.now(DEFAULT_TZ)
                time_str = format_time_with_font(now, self.font)

                if self.bio_enabled:
                    new_bio = self.render_bio(now)
                    if new_bio != self._last_bio_sent:
                        await self.client(UpdateProfileRequest(about=new_bio))
                        self._last_bio_sent = new_bio

                if self.name_enabled:
                    new_last = self.name_template.replace("{time}", time_str)[:64]
                    if new_last != self._last_name_sent:
                        await self.client(UpdateProfileRequest(last_name=new_last))
                        self._last_name_sent = new_last

                sleep_secs = 61 - datetime.now(DEFAULT_TZ).second
                await asyncio.sleep(max(5, sleep_secs))
            except FloodWaitError as exc:
                logger.warning("FloodWait in clock worker: sleeping %ds", exc.seconds)
                await asyncio.sleep(exc.seconds + 2)
            except asyncio.CancelledError:
                break
            except Exception as exc:
                logger.exception("Clock worker error: %s", exc)
                await asyncio.sleep(30)


async def _resolve_user(client, event, arg: str):
    if event.is_reply:
        reply = await event.get_reply_message()
        if reply and reply.sender_id:
            return await client.get_entity(reply.sender_id)
    cleaned = arg.strip()
    if cleaned:
        target = int(cleaned) if cleaned.lstrip("-").isdigit() else cleaned
        return await client.get_entity(target)
    return None


def setup(client, prefix: str, start_time: float) -> None:
    """Register clock, Shamsi date, font, and profile clone commands."""
    mgr = ClockManager(client)

    @register_outgoing(
        client,
        prefix,
        "clockfonts",
        "نمایش لیست فونت‌های ساعت با پیش‌نمایش",
        category=CATEGORY,
    )
    async def clockfonts_handler(event):
        now = datetime.now(DEFAULT_TZ)
        lines = [
            f"{RLM}• <code>{name}</code> — {format_time_with_font(now, name)}"
            for name in DIGIT_FONTS
        ]
        await event.edit(
            f"<code>profile.suyred // clock-fonts</code>\n\n"
            f"{RLM}<b>فونت فعلی:</b> <code>{escape(mgr.font)}</code>\n\n"
            f"<blockquote>" + "\n".join(lines) + "</blockquote>",
            parse_mode="html",
        )

    @register_outgoing(
        client,
        prefix,
        "clockfont",
        "تغییر فونت ساعت (.clockfont <نام>)",
        has_args=True,
        category=CATEGORY,
    )
    async def clockfont_handler(event):
        name = (event.pattern_match.group(1) or "").strip().lower()
        if name not in DIGIT_FONTS:
            await event.edit(
                f"<blockquote>{RLM}فونت <code>{escape(name)}</code> پیدا نشد. از {LRM}<code>{escape(prefix)}clockfonts</code> استفاده کنید.</blockquote>",
                parse_mode="html",
            )
            return
        mgr.font = name
        mgr._last_bio_sent = None
        mgr._last_name_sent = None
        preview = format_time_with_font(datetime.now(DEFAULT_TZ), name)
        await event.edit(
            f"<code>profile.suyred // clock-font</code>\n\n"
            f"<blockquote>{RLM}فونت روی <code>{escape(name)}</code> ({preview}) تنظیم شد.</blockquote>",
            parse_mode="html",
        )

    @register_outgoing(
        client,
        prefix,
        "clockdate",
        "نمایش تاریخ شمسی کنار ساعت در بیو (.clockdate on|off)",
        has_args=True,
        category=CATEGORY,
    )
    async def clockdate_handler(event):
        val = (event.pattern_match.group(1) or "").strip().lower()
        if val not in ("on", "off"):
            state = "روشن" if mgr.bio_with_date else "خاموش"
            await event.edit(
                f"<blockquote>{RLM}تاریخ شمسی کنار ساعت: <code>{state}</code></blockquote>",
                parse_mode="html",
            )
            return
        mgr.bio_with_date = val == "on"
        mgr._last_bio_sent = None
        sample = format_shamsi_with_font(datetime.now(DEFAULT_TZ), mgr.font)
        await event.edit(
            f"<code>profile.suyred // shamsi-date</code>\n\n"
            f"<blockquote>{RLM}وضعیت: <code>{'روشن' if mgr.bio_with_date else 'خاموش'}</code> ({sample})</blockquote>",
            parse_mode="html",
        )

    @register_outgoing(
        client,
        prefix,
        "clockbio",
        "ساعت زنده در بیو (.clockbio on|off|<متن {time}>)",
        has_args=True,
        category=CATEGORY,
    )
    async def clockbio_handler(event):
        arg = (event.pattern_match.group(1) or "").strip()
        lower = arg.lower()

        if lower == "off":
            if not mgr.bio_enabled:
                await event.edit(f"<blockquote>{RLM}ساعت بیو از قبل خاموش است.</blockquote>", parse_mode="html")
                return
            mgr.bio_enabled = False
            mgr._last_bio_sent = None
            if mgr.orig_bio is not None:
                await client(UpdateProfileRequest(about=mgr.orig_bio[:70]))
                mgr.orig_bio = None
            await event.edit(
                f"<code>profile.suyred // clock-bio</code>\n\n"
                f"<blockquote>{RLM}ساعت بیو خاموش و بیوی قبلی بازیابی شد.</blockquote>",
                parse_mode="html",
            )
            return

        if mgr.orig_bio is None:
            full = await client(GetFullUserRequest("me"))
            mgr.orig_bio = getattr(full.full_user, "about", "") or ""

        if not arg or lower == "on":
            mgr.bio_template = "{time}"
        elif "{time}" in arg or "{date}" in arg:
            mgr.bio_template = arg
        else:
            mgr.bio_template = f"{arg} {{time}}"

        mgr.bio_enabled = True
        mgr._last_bio_sent = None
        mgr.ensure_loop()
        preview = mgr.render_bio(datetime.now(DEFAULT_TZ))
        await event.edit(
            f"<code>profile.suyred // clock-bio</code>\n\n"
            f"<blockquote>{RLM}ساعت بیو فعال شد: <code>{escape(preview)}</code></blockquote>",
            parse_mode="html",
        )

    @register_outgoing(
        client,
        prefix,
        "clockname",
        "ساعت زنده در نام پروفایل (.clockname on|off|<متن {time}>)",
        has_args=True,
        category=CATEGORY,
    )
    async def clockname_handler(event):
        arg = (event.pattern_match.group(1) or "").strip()
        lower = arg.lower()

        if lower == "off":
            if not mgr.name_enabled:
                await event.edit(f"<blockquote>{RLM}ساعت نام از قبل خاموش است.</blockquote>", parse_mode="html")
                return
            mgr.name_enabled = False
            mgr._last_name_sent = None
            if mgr.orig_last_name is not None:
                await client(UpdateProfileRequest(last_name=mgr.orig_last_name[:64]))
                mgr.orig_last_name = None
            await event.edit(
                f"<code>profile.suyred // clock-name</code>\n\n"
                f"<blockquote>{RLM}ساعت نام خاموش و نام قبلی بازیابی شد.</blockquote>",
                parse_mode="html",
            )
            return

        if mgr.orig_last_name is None:
            me = await client.get_me()
            mgr.orig_last_name = getattr(me, "last_name", "") or ""

        if not arg or lower == "on":
            mgr.name_template = "{time}"
        elif "{time}" in arg:
            mgr.name_template = arg
        else:
            mgr.name_template = f"{arg} {{time}}"

        mgr.name_enabled = True
        mgr._last_name_sent = None
        mgr.ensure_loop()
        preview = mgr.name_template.replace("{time}", format_time_with_font(datetime.now(DEFAULT_TZ), mgr.font))
        await event.edit(
            f"<code>profile.suyred // clock-name</code>\n\n"
            f"<blockquote>{RLM}ساعت نام فعال شد: <code>{escape(preview)}</code></blockquote>",
            parse_mode="html",
        )

    @register_outgoing(
        client,
        prefix,
        "clone",
        "کپی موقت نام، بیو و عکس پروفایل کاربر (ریپلای یا آیدی/یوزرنیم)",
        has_args=True,
        category=CATEGORY,
    )
    async def clone_handler(event):
        try:
            target = await _resolve_user(client, event, event.pattern_match.group(1) or "")
        except Exception as exc:
            await event.edit(
                f"<blockquote>{RLM}کاربر پیدا نشد: <code>{escape(str(exc))}</code></blockquote>",
                parse_mode="html",
            )
            return
        if target is None or not isinstance(target, User):
            await event.edit(
                f"<blockquote>{RLM}روی پیام یک کاربر ریپلای کنید یا یوزرنیم بدهید.</blockquote>",
                parse_mode="html",
            )
            return

        try:
            target_full = await client(GetFullUserRequest(target.id))
        except RPCError as exc:
            await event.edit(
                f"<blockquote>{RLM}خطا در دریافت پروفایل هدف: <code>{escape(str(exc))}</code></blockquote>",
                parse_mode="html",
            )
            return

        if mgr.clone_backup is None:
            me_full = await client(GetFullUserRequest("me"))
            me_user = await client.get_me()
            BACKUP_PHOTO_PATH.parent.mkdir(parents=True, exist_ok=True)
            downloaded_me = await client.download_profile_photo("me", file=str(BACKUP_PHOTO_PATH))
            mgr.clone_backup = {
                "first_name": getattr(me_user, "first_name", "") or "User",
                "last_name": getattr(me_user, "last_name", "") or "",
                "about": getattr(me_full.full_user, "about", "") or "",
                "had_photo": bool(downloaded_me),
                "uploaded_clone_photo": False,
            }

        first_name = (getattr(target, "first_name", "") or "User")[:64]
        last_name = (getattr(target, "last_name", "") or "")[:64]
        about = (getattr(target_full.full_user, "about", "") or "")[:70]

        try:
            await client(
                UpdateProfileRequest(first_name=first_name, last_name=last_name, about=about)
            )
        except (FloodWaitError, RPCError) as exc:
            await event.edit(
                f"<blockquote>{RLM}خطا در ویرایش پروفایل: <code>{escape(str(exc))}</code></blockquote>",
                parse_mode="html",
            )
            return

        tmp_photo = Path("data/clone_target_photo.jpg")
        tmp_photo.parent.mkdir(parents=True, exist_ok=True)
        dl_path = await client.download_profile_photo(target, file=str(tmp_photo))
        if dl_path:
            try:
                uploaded = await client.upload_file(dl_path)
                await client(UploadProfilePhotoRequest(file=uploaded))
                mgr.clone_backup["uploaded_clone_photo"] = True
            except RPCError as exc:
                logger.warning("Clone photo upload failed: %s", exc)
            finally:
                Path(dl_path).unlink(missing_ok=True)

        await event.edit(
            f"<code>profile.suyred // clone</code>\n\n"
            f"<blockquote>{RLM}پروفایل کپی شد. برای بازگشت بزنید: {LRM}<code>{escape(prefix)}revert</code></blockquote>",
            parse_mode="html",
        )

    @register_outgoing(
        client,
        prefix,
        "revert",
        "بازگرداندن پروفایل اصلی خودتان پس از .clone",
        category=CATEGORY,
    )
    async def revert_handler(event):
        if mgr.clone_backup is None:
            await event.edit(
                f"<blockquote>{RLM}پروفایل ذخیره‌شده‌ای برای بازگردانی وجود ندارد.</blockquote>",
                parse_mode="html",
            )
            return

        backup = mgr.clone_backup
        await client(
            UpdateProfileRequest(
                first_name=backup["first_name"][:64],
                last_name=backup["last_name"][:64],
                about=backup["about"][:70],
            )
        )

        if backup.get("uploaded_clone_photo"):
            photos = await client.get_profile_photos("me", limit=1)
            if photos:
                p = photos[0]
                await client(
                    DeletePhotosRequest(
                        id=[
                            InputPhoto(
                                id=p.id,
                                access_hash=p.access_hash,
                                file_reference=p.file_reference,
                            )
                        ]
                    )
                )

        if BACKUP_PHOTO_PATH.exists():
            BACKUP_PHOTO_PATH.unlink(missing_ok=True)

        mgr.clone_backup = None
        await event.edit(
            f"<code>profile.suyred // revert</code>\n\n"
            f"<blockquote>{RLM}پروفایل اصلی شما بازیابی شد.</blockquote>",
            parse_mode="html",
        )
