"""Plugin registry, secure command guards, and minimalist HTML UI formatter."""

from __future__ import annotations

from functools import wraps
from html import escape
import importlib
import logging
import pkgutil
import re
from typing import Dict, List

from telethon import TelegramClient, events

logger = logging.getLogger(__name__)

# BiDi marks for Telegram mobile: RLM aligns paragraph right, LRM keeps '.' before command
RLM = "\u200f"
LRM = "\u200e"

# Maps command name (without prefix) -> (category, description)
COMMAND_HELP: Dict[str, tuple[str, str]] = {}
COMMAND_CATEGORIES: Dict[str, List[str]] = {}

CATEGORY_ORDER = [
    "عمومی",
    "ابزارها",
    "ساعت و پروفایل",
    "ضدحذف و امنیت",
    "دوست و دشمن",
    "مدیریت گروه",
    "سرگرمی",
]


def ordered_categories() -> list[str]:
    """Return categories in display order, followed by any extra categories."""
    known = [c for c in CATEGORY_ORDER if c in COMMAND_CATEGORIES]
    extra = [c for c in COMMAND_CATEGORIES if c not in CATEGORY_ORDER]
    return known + sorted(extra)


def format_category_commands(prefix: str, category: str, expandable: bool = False) -> str:
    """Format one category using clean minimalist typography and native blockquotes."""
    cmds = sorted(COMMAND_CATEGORIES.get(category, []))
    tag = "blockquote expandable" if expandable else "blockquote"

    blocks: list[str] = []
    for cmd in cmds:
        _, desc = COMMAND_HELP[cmd]
        safe_desc = escape(desc).replace(escape(prefix), f"{LRM}{escape(prefix)}")
        blocks.append(
            f"{RLM}{LRM}<code>{escape(prefix + cmd)}</code>\n"
            f"{RLM}{safe_desc}"
        )

    body = "\n\n".join(blocks)
    if expandable:
        return (
            f"<{tag}>{RLM}<b>{escape(category)}</b> — {len(cmds)} دستور\n\n"
            f"{body}</blockquote>"
        )

    return (
        f"<code>suyred // {escape(category)}</code>\n\n"
        f"{RLM}<b>دسته {escape(category)}</b> ({len(cmds)})\n\n"
        f"<{tag}>{body}</blockquote>"
    )


def format_help_pages(prefix: str, max_len: int = 3600) -> list[str]:
    """Split full help HTML cards into Telegram-safe message chunks (<4096 chars)."""
    header = (
        f"<code>sys.suyred // help</code>\n\n"
        f"{RLM}<b>Suyred Panel</b>\n"
        f"<blockquote>{RLM}روی هر دسته بزنید تا باز شود؛ روی دستور بزنید تا کپی شود.\n"
        f"{RLM}نمایش یک دسته: {LRM}<code>{escape(prefix)}help سرگرمی</code></blockquote>"
    )
    pages: list[str] = []
    current = header

    for cat in ordered_categories():
        card = format_category_commands(prefix, cat, expandable=True)
        candidate = f"{current}\n\n{card}" if current else card
        if len(candidate) > max_len and current:
            pages.append(current)
            current = card
        else:
            current = candidate

    if current:
        pages.append(current)
    return pages


def format_full_help(prefix: str) -> str:
    """Return the first help page."""
    return format_help_pages(prefix)[0]


def cmd_pattern(prefix: str, command: str, has_args: bool = False) -> str:
    """Build a regex pattern for an outgoing command with the configured prefix."""
    escaped = re.escape(prefix)
    if has_args:
        return rf"^{escaped}{command}(?:\s+([\s\S]+))?$"
    return rf"^{escaped}{command}$"


def register_help(command: str, description: str, category: str = "عمومی") -> None:
    """Register help text and category for a command."""
    COMMAND_HELP[command] = (category, description)
    cmds = COMMAND_CATEGORIES.setdefault(category, [])
    if command not in cmds:
        cmds.append(command)


def register_outgoing(
    client: TelegramClient,
    prefix: str,
    command: str,
    description: str,
    has_args: bool = False,
    category: str = "عمومی",
):
    """Decorator to register an outgoing command handler with security guards."""
    register_help(command, description, category=category)
    pattern = cmd_pattern(prefix, command, has_args=has_args)

    def decorator(func):
        @wraps(func)
        async def guarded(event):
            # Prevent accidental execution on forwarded messages or inline-bot results.
            if getattr(event.message, "fwd_from", None) or getattr(event.message, "via_bot_id", None):
                return
            await func(event)

        client.add_event_handler(
            guarded,
            events.NewMessage(outgoing=True, forwards=False, pattern=pattern),
        )
        return func

    return decorator


def load_plugins(client: TelegramClient, prefix: str, start_time: float) -> list[str]:
    """Discover and initialize all plugin modules inside the plugins package."""
    loaded: list[str] = []
    for module_info in pkgutil.iter_modules(__path__):
        if module_info.name.startswith("_"):
            continue
        full_name = f"{__name__}.{module_info.name}"
        module = importlib.import_module(full_name)
        setup_fn = getattr(module, "setup", None)
        if callable(setup_fn):
            setup_fn(client, prefix, start_time)
            loaded.append(module_info.name)
            logger.info("Loaded plugin: %s", module_info.name)
    return loaded
