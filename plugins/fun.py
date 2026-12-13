"""Fun, animation, mini-games, and stylish text commands."""

from __future__ import annotations

import asyncio
import hashlib
from html import escape
import random

from telethon.errors import FloodWaitError, MessageNotModifiedError

from plugins import LRM, RLM, register_outgoing

CATEGORY = "سرگرمی"

HEARTS = ["❤️", "🧡", "💛", "💚", "💙", "💜", "🤎", "🖤", "🤍", "💖", "💘", "💝"]
MOON_PHASES = ["🌑", "🌒", "🌓", "🌔", "🌕", "🌖", "🌗", "🌘", "🌑"]

BIG_HEART_TEMPLATE = [
    "⬜️{0}{0}⬜️⬜️{0}{0}⬜️",
    "{0}{0}{0}{0}{0}{0}{0}{0}",
    "{0}{0}{0}{0}{0}{0}{0}{0}",
    "⬜️{0}{0}{0}{0}{0}{0}⬜️",
    "⬜️⬜️{0}{0}{0}{0}⬜️⬜️",
    "⬜️⬜️⬜️{0}{0}⬜️⬜️⬜️",
]

EIGHT_BALL_ANSWERS = [
    "قطعا بله",
    "شانسش خیلی بالاست",
    "به نظر من آره",
    "الان مشخص نیست، دوباره بپرس",
    "بهتره الان نپرسی",
    "روش حساب نکن",
    "اصلا روش فکر نکن",
    "احتمالش زیاده",
]

TRUTH_QUESTIONS = [
    "بزرگ‌ترین سوتی‌ای که جلو جمع دادی چی بوده؟",
    "اگه مجبور باشی یک روز جای یکی از اعضای این چت باشی کی رو انتخاب می‌کنی؟",
    "آخرین باری که الکی گفتی «آره رسیدم» یا «در راهم» کی بوده؟",
    "عجیب‌ترین عادتی که داری چیه؟",
    "اگه الان بتونی یک پیام تو گذشته‌ت رو پاک کنی کدومه؟",
    "بیشترین تایمی که یک‌نفر رو آنلاین نگه داشتی و جواب ندادی چقدر بوده؟",
]

DARE_CHALLENGES = [
    "به آخرین نفری که بهت پیام داده یک قلب بفرست بدون هیچ توضیحی.",
    "۱۰ ثانیه ویس بفرست و با لحن گوینده اخبار بگو هوا عالیه.",
    "اسم یکی از ادمین‌ها یا دوستات رو با برعکس حروفش تایپ کن.",
    "استیکر سوم لیست استیکرات رو همین الان بفرست.",
    "یک جمله کاملا جدی رو با لحن طنز اینجا بنویس.",
    "تا ۵ دقیقه آینده آخر همه پیامات ایموجی اردک بذار.",
]

_ASCII_LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"
TEXT_FONTS: dict[str, str] = {
    "bold": "𝐀𝐁𝐂𝐃𝐄𝐅𝐆𝐇𝐈𝐉𝐊𝐋𝐌𝐍𝐎𝐏𝐐𝐑𝐒𝐓𝐔𝐕𝐖𝐗𝐘𝐙𝐚𝐛𝐜𝐝𝐞𝐟𝐠𝐡𝐢𝐣𝐤𝐥𝐦𝐧𝐨𝐩𝐪𝐫𝐬𝐭𝐮𝐯𝐰𝐱𝐲𝐳𝟎𝟏𝟐𝟑𝟒𝟓𝟔𝟕𝟖𝟗",
    "italic": "𝐴𝐵𝐶𝐷𝐸𝐹𝐺𝐻𝐼𝐽𝐾𝐿𝑀𝑁𝑂𝑃𝑄𝑅𝑆𝑇𝑈𝑉𝑊𝑋𝑌𝑍𝑎𝑏𝑐𝑑𝑒𝑓𝑔ℎ𝑖𝑗𝑘𝑙𝑚𝑛𝑜𝑝𝑞𝑟𝑠𝑡𝑢𝑣𝑤𝑥𝑦𝑧0123456789",
    "script": "𝓐𝓑𝓒𝓓𝓔𝓕𝓖𝓗𝓘𝓙𝓚𝓛𝓜𝓝𝓞𝓟𝓠𝓡𝓢𝓣𝓤𝓥𝓦𝓧𝓨𝓩𝓪𝓫𝓬𝓭𝓮𝓯𝓰𝓱𝓲𝓳𝓴𝓵𝓶𝓷𝓸𝓹𝓺𝓻𝓼𝓽𝓾𝓿𝔀𝔁𝔂𝔃0123456789",
    "gothic": "𝔄𝔅ℭ𝔇𝔈𝔉𝔊ℌℑ𝔍𝔎𝔏𝔐𝔑𝔒𝔓𝔔ℜ𝔖𝔗𝔘𝔙𝔚𝔛𝔜ℨ𝔞𝔟𝔠𝔡𝔢𝔣𝔤𝔥𝔦𝔧𝔨𝔩𝔪𝔫𝔬𝔭𝔮𝔯𝔰𝔱𝔲𝔳𝔴𝔵𝔶𝔷0123456789",
    "double": "𝔸𝔹ℂ𝔻𝔼𝔽𝔾ℍ𝕀𝕁𝕂𝕃𝕄ℕ𝕆ℙℚℝ𝕊𝕋𝕌𝕍𝕎𝕏𝕐ℤ𝕒𝕓𝕔𝕕𝕖𝕗𝕘𝕙𝕚𝕛𝕜𝕝𝕞𝕟𝕠𝕡𝕢𝕣𝕤𝕥𝕦𝕧𝕨𝕩𝕪𝕫𝟘𝟙𝟚𝟛𝟜𝟝𝟞𝟟𝟠𝟡",
    "mono": "𝙰𝙱𝙲𝙳𝙴𝙵𝙶𝙷𝙸𝙹𝙺𝙻𝙼𝙽𝙾𝙿𝚀𝚁𝚂𝚃𝚄𝚅𝚆𝚇𝚈𝚉𝚊𝚋𝚌𝚍𝚎𝚏𝚐𝚑𝚒𝚓𝚔𝚕𝚖𝚗𝚘𝚙𝚚𝚛𝚜𝚝𝚞𝚟𝚠𝚡𝚢𝚣𝟶𝟷𝟸𝟹𝟺𝟻𝟼𝟽𝟾𝟿",
    "sans": "𝗔𝗕𝗖𝗗𝗘𝗙𝗚𝗛𝗜𝗝𝗞𝗟𝗠𝗡𝗢𝗣𝗤𝗥𝗦𝗧𝗨𝗩𝗪𝗫𝗬𝗭𝗮𝗯𝗰𝗱𝗲𝗳𝗴𝗵𝗶𝗷𝗸𝗹𝗺𝗻𝗼𝗽𝗾𝗿𝘀𝘁𝘂𝘃𝘄𝘅𝘆𝘇𝟬𝟭𝟮𝟯𝟰𝟱𝟲𝟳𝟴𝟵",
    "bubble": "ⒶⒷⒸⒹⒺⒻⒼⒽⒾⒿⓀⓁⓂⓃⓄⓅⓆⓇⓈⓉⓊⓋⓌⓍⓎⓏⓐⓑⓒⓓⓔⓕⓖⓗⓘⓙⓚⓛⓜⓝⓞⓟⓠⓡⓢⓣⓤⓥⓦⓧⓨⓩ⓪①②③④⑤⑥⑦⑧⑨",
}


def _style_english(text: str, font_chars: str) -> str:
    return text.translate(str.maketrans(_ASCII_LETTERS, font_chars))


async def _animate_frames(event, frames: list[str], delay: float = 0.55) -> None:
    """Edit an event message through a sequence of frames safely."""
    for frame in frames:
        try:
            await event.edit(frame)
        except MessageNotModifiedError:
            pass
        except FloodWaitError as exc:
            await asyncio.sleep(exc.seconds + 1)
            await event.edit(frame)
        await asyncio.sleep(delay)


async def _get_text_or_reply(event, arg: str) -> str:
    text = arg.strip()
    if not text and event.is_reply:
        reply = await event.get_reply_message()
        text = (reply.raw_text or "").strip() if reply else ""
    return text


def _display_name(entity) -> str:
    name = " ".join(
        filter(None, [getattr(entity, "first_name", ""), getattr(entity, "last_name", "")])
    ).strip()
    return name or getattr(entity, "username", None) or "کاربر"


def setup(client, prefix: str, start_time: float) -> None:
    """Register fun, animation, and mini-game commands."""

    @register_outgoing(
        client,
        prefix,
        "heart",
        "انیمیشن قلب‌های رنگی با پیام پایانی (مثلاً .heart یا .heart دوستت دارم)",
        has_args=True,
        category=CATEGORY,
    )
    async def heart_handler(event):
        ending = (event.pattern_match.group(1) or "").strip() or "I love you ❤️"
        frames = [h for h in HEARTS]
        frames.append("".join(HEARTS))
        frames.append(f"{''.join(HEARTS)}\n\n**{ending}**")
        await _animate_frames(event, frames, delay=0.55)

    @register_outgoing(
        client,
        prefix,
        "bigheart",
        "انیمیشن قلب بزرگ رنگی با پیام پایانی (.bigheart [متن])",
        has_args=True,
        category=CATEGORY,
    )
    async def bigheart_handler(event):
        ending = (event.pattern_match.group(1) or "").strip() or "I love you ❤️"
        cycle = ["❤️", "🧡", "💛", "💚", "💙", "💜", "💖"]
        frames = ["\n".join(BIG_HEART_TEMPLATE).format(h) for h in cycle]
        frames.append("\n".join(BIG_HEART_TEMPLATE).format("❤️") + f"\n\n**{ending}**")
        await _animate_frames(event, frames, delay=0.6)

    @register_outgoing(client, prefix, "bomb", "انیمیشن بمب ساعتی و انفجار", category=CATEGORY)
    async def bomb_handler(event):
        frames = [
            "💣 بمب فعال شد!\n⏱ `3...`",
            "💣 بمب در حال انفجار!\n⏱ `2...`",
            "💣 فرار کن!\n⏱ `1...`",
            "💥 **بووووم!!** 🔥💨",
        ]
        await _animate_frames(event, frames, delay=0.7)

    @register_outgoing(client, prefix, "police", "انیمیشن آژیر چشمک‌زن پلیس", category=CATEGORY)
    async def police_handler(event):
        frames = [
            "🔵🔵🔵 🚨 🔴🔴🔴\nویو ویو ویو...",
            "🔴🔴🔴 🚨 🔵🔵🔵\nویو ویو ویو...",
            "🔵🔵🔵 🚨 ⚪️⚪️⚪️\nایست پلیس! 🚓",
            "🔴🔴🔴 🚨 🔵🔵🔵\nدست‌ها بالا! 🚓💨",
        ] * 2
        await _animate_frames(event, frames, delay=0.5)

    @register_outgoing(client, prefix, "rocket", "انیمیشن پرتاب موشک به فضا", category=CATEGORY)
    async def rocket_handler(event):
        frames = [
            "🌍\n\n\n🚀 آماده پرتاب...",
            "🌍\n\n🚀🔥 در حال اوج‌گیری...",
            "🌍\n🚀✨ عبور از جو...",
            "🚀 ━━━ 🌕 به ماه رسیدیم!",
        ]
        await _animate_frames(event, frames, delay=0.65)

    @register_outgoing(client, prefix, "rain", "انیمیشن بارش باران و رعدوبرق", category=CATEGORY)
    async def rain_handler(event):
        frames = [
            "☁️☁️☁️☁️\n💧   💧\n  💧   💧",
            "🌩☁️🌩☁️\n💧 ⚡ 💧\n  💧 💧",
            "⛈⛈⛈⛈\n⚡💧⚡💧\n💧⚡💧⚡",
            "🌈 هوا صاف شد! ☀️",
        ]
        await _animate_frames(event, frames, delay=0.65)

    @register_outgoing(client, prefix, "moon", "انیمیشن چرخش فازهای ماه", category=CATEGORY)
    async def moon_handler(event):
        frames = [f"{m} در حال چرخش..." for m in MOON_PHASES[:-1]]
        frames.append("🌕 ماه کامل شد!")
        await _animate_frames(event, frames, delay=0.5)

    @register_outgoing(
        client,
        prefix,
        "loading",
        "نوار لودینگ انیمیشنی (.loading [متن])",
        has_args=True,
        category=CATEGORY,
    )
    async def loading_handler(event):
        label = (event.pattern_match.group(1) or "").strip() or "در حال پردازش"
        steps = [10, 25, 45, 65, 85, 100]
        frames = []
        for pct in steps:
            filled = pct // 10
            bar = "▓" * filled + "░" * (10 - filled)
            status = "تکمیل شد" if pct == 100 else "..."
            frames.append(f"**{label}**\n`[{bar}] {pct}%` {status}")
        await _animate_frames(event, frames, delay=0.55)

    @register_outgoing(
        client,
        prefix,
        "hack",
        "انیمیشن شوخی هک شدن (.hack [اسم])",
        has_args=True,
        category=CATEGORY,
    )
    async def hack_handler(event):
        target = (event.pattern_match.group(1) or "").strip() or "سیستم"
        frames = [
            f"`sys // init`\nشروع اسکن **{target}**...",
            f"`sys // probe`\nبررسی پورت‌های **{target}** (`25%`)",
            f"`sys // bypass`\nعبور از لایه امنیتی **{target}** (`60%`)",
            f"`sys // dump`\nاستخراج داده‌های **{target}** (`90%`)",
            f"`sys // done`\nعملیات روی **{target}** تکمیل شد (شوخی).",
        ]
        await _animate_frames(event, frames, delay=0.7)

    @register_outgoing(
        client,
        prefix,
        "love",
        "محاسبه درصد عشق بین دو اسم (.love اسم۱ اسم۲)",
        has_args=True,
        category=CATEGORY,
    )
    async def love_handler(event):
        args = (event.pattern_match.group(1) or "").strip().split(maxsplit=1)
        if len(args) < 2:
            await event.edit(
                f"<blockquote>{RLM}روش استفاده: {LRM}<code>{escape(prefix)}love علی سارا</code></blockquote>",
                parse_mode="html",
            )
            return
        name1, name2 = args[0], args[1]
        pair_key = "|".join(sorted([name1.lower(), name2.lower()]))
        score = int(hashlib.sha256(pair_key.encode("utf-8")).hexdigest(), 16) % 101
        await event.edit(
            f"<code>fun.suyred // love</code>\n\n"
            f"<blockquote>{RLM}• {escape(name1)} + {escape(name2)}\n"
            f"{RLM}• نتیجه: <code>{score}%</code></blockquote>",
            parse_mode="html",
        )

    @register_outgoing(client, prefix, "coin", "انداختن سکه (شیر یا خط)", category=CATEGORY)
    async def coin_handler(event):
        result = random.choice(["شیر", "خط"])
        await event.edit(
            f"<code>fun.suyred // coin</code>\n\n<blockquote>{RLM}نتیجه: <b>{result}</b></blockquote>",
            parse_mode="html",
        )

    @register_outgoing(
        client,
        prefix,
        "roll",
        "انداختن تاس یا عدد تصادفی (.roll [حداکثر])",
        has_args=True,
        category=CATEGORY,
    )
    async def roll_handler(event):
        arg = (event.pattern_match.group(1) or "").strip()
        upper = min(int(arg), 1_000_000) if arg.isdigit() and int(arg) >= 2 else 6
        num = random.randint(1, upper)
        await event.edit(
            f"<code>fun.suyred // roll</code>\n\n"
            f"<blockquote>{RLM}عدد تصادفی (1 تا {upper}): <code>{num}</code></blockquote>",
            parse_mode="html",
        )

    @register_outgoing(
        client,
        prefix,
        "8ball",
        "توپ جادویی پیشگو (.8ball <سوال>)",
        has_args=True,
        category=CATEGORY,
    )
    async def eight_ball_handler(event):
        question = (event.pattern_match.group(1) or "").strip()
        if not question:
            await event.edit(
                f"<blockquote>{RLM}سوال بپرسید: {LRM}<code>{escape(prefix)}8ball امروز روز خوبیه؟</code></blockquote>",
                parse_mode="html",
            )
            return
        ans = random.choice(EIGHT_BALL_ANSWERS)
        await event.edit(
            f"<code>fun.suyred // 8ball</code>\n\n"
            f"<blockquote>{RLM}• سوال: {escape(question)}\n{RLM}• پاسخ: <b>{escape(ans)}</b></blockquote>",
            parse_mode="html",
        )

    @register_outgoing(client, prefix, "truth", "ارسال سوال تصادفی بازی حقیقت", category=CATEGORY)
    async def truth_handler(event):
        await event.edit(
            f"<code>fun.suyred // truth</code>\n\n"
            f"<blockquote>{RLM}{escape(random.choice(TRUTH_QUESTIONS))}</blockquote>",
            parse_mode="html",
        )

    @register_outgoing(client, prefix, "dare", "ارسال چالش تصادفی بازی جرات", category=CATEGORY)
    async def dare_handler(event):
        await event.edit(
            f"<code>fun.suyred // dare</code>\n\n"
            f"<blockquote>{RLM}{escape(random.choice(DARE_CHALLENGES))}</blockquote>",
            parse_mode="html",
        )

    @register_outgoing(client, prefix, "iq", "تست درصد هوش تصادفی (خودتان یا فرد ریپلای‌شده)", category=CATEGORY)
    async def iq_handler(event):
        target = "شما"
        if event.is_reply:
            reply = await event.get_reply_message()
            sender = await reply.get_sender() if reply else None
            if sender:
                target = _display_name(sender)
        score = random.randint(45, 195)
        await event.edit(
            f"<code>fun.suyred // iq</code>\n\n"
            f"<blockquote>{RLM}تست هوش <b>{escape(target)}</b>: <code>{score} IQ</code></blockquote>",
            parse_mode="html",
        )

    @register_outgoing(client, prefix, "luck", "تست درصد شانس امروز", category=CATEGORY)
    async def luck_handler(event):
        pct = random.randint(1, 100)
        await event.edit(
            f"<code>fun.suyred // luck</code>\n\n"
            f"<blockquote>{RLM}شانس امروز شما: <code>{pct}%</code></blockquote>",
            parse_mode="html",
        )

    @register_outgoing(client, prefix, "ship", "مچ کردن دو نفر تصادفی در گروه", category=CATEGORY)
    async def ship_handler(event):
        if event.is_private:
            await event.edit(f"<blockquote>{RLM}این دستور مخصوص گروه‌هاست.</blockquote>", parse_mode="html")
            return
        users = []
        async for member in client.iter_participants(event.chat_id, limit=40):
            if not getattr(member, "bot", False) and not getattr(member, "deleted", False):
                users.append(member)
        if len(users) < 2:
            await event.edit(f"<blockquote>{RLM}تعداد اعضای قابل انتخاب کافی نیست.</blockquote>", parse_mode="html")
            return
        u1, u2 = random.sample(users, 2)
        pct = random.randint(10, 100)
        n1 = escape(_display_name(u1))
        n2 = escape(_display_name(u2))
        await event.edit(
            f"<code>fun.suyred // ship</code>\n\n"
            f"<blockquote>{RLM}• <a href=\"tg://user?id={u1.id}\">{n1}</a> + <a href=\"tg://user?id={u2.id}\">{n2}</a>\n"
            f"{RLM}• میزان تفاهم: <code>{pct}%</code></blockquote>",
            parse_mode="html",
        )

    @register_outgoing(
        client,
        prefix,
        "mock",
        "تبدیل متن به حالت طنز (.mock <متن>)",
        has_args=True,
        category=CATEGORY,
    )
    async def mock_handler(event):
        text = await _get_text_or_reply(event, event.pattern_match.group(1) or "")
        if not text:
            await event.edit(f"<blockquote>{RLM}متن وارد کنید یا ریپلای کنید.</blockquote>", parse_mode="html")
            return
        mocked = "".join(ch.upper() if i % 2 else ch.lower() for i, ch in enumerate(text))
        await event.edit(mocked)

    @register_outgoing(
        client,
        prefix,
        "reverse",
        "برعکس کردن متن (.reverse <متن> یا ریپلای)",
        has_args=True,
        category=CATEGORY,
    )
    async def reverse_handler(event):
        text = await _get_text_or_reply(event, event.pattern_match.group(1) or "")
        if not text:
            await event.edit(f"<blockquote>{RLM}متن وارد کنید یا ریپلای کنید.</blockquote>", parse_mode="html")
            return
        await event.edit(text[::-1])

    @register_outgoing(
        client,
        prefix,
        "spoiler",
        "مخفی کردن متن به‌صورت اسپویلر (.spoiler <متن>)",
        has_args=True,
        category=CATEGORY,
    )
    async def spoiler_handler(event):
        text = await _get_text_or_reply(event, event.pattern_match.group(1) or "")
        if not text:
            await event.edit(f"<blockquote>{RLM}متن وارد کنید یا ریپلای کنید.</blockquote>", parse_mode="html")
            return
        await event.edit(f"<tg-spoiler>{escape(text)}</tg-spoiler>", parse_mode="html")

    @register_outgoing(
        client,
        prefix,
        "font",
        "تبدیل متن انگلیسی به ۸ فونت شیک (.font <text>)",
        has_args=True,
        category=CATEGORY,
    )
    async def font_handler(event):
        text = await _get_text_or_reply(event, event.pattern_match.group(1) or "")
        if not text:
            await event.edit(f"<blockquote>{RLM}متن انگلیسی وارد کنید.</blockquote>", parse_mode="html")
            return
        lines = [
            f"• <b>{escape(name)}:</b> <code>{escape(_style_english(text, charset))}</code>"
            for name, charset in TEXT_FONTS.items()
        ]
        await event.edit(
            f"<code>fun.suyred // fonts</code>\n\n"
            f"<blockquote>" + "\n".join(lines) + "</blockquote>",
            parse_mode="html",
        )
