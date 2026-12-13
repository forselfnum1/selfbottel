"""Interactive helper to generate a Telethon StringSession and save it to .env."""

from __future__ import annotations

import asyncio
import os
from pathlib import Path
import re

from telethon import TelegramClient
from telethon.sessions import StringSession

from config import load_config


def save_session_to_env(session_str: str) -> None:
    """Write or update STRING_SESSION inside the local .env file safely."""
    env_path = Path(".env")
    if not env_path.exists():
        return
    content = env_path.read_text(encoding="utf-8")
    if re.search(r"^STRING_SESSION=.*$", content, flags=re.MULTILINE):
        updated = re.sub(
            r"^STRING_SESSION=.*$",
            lambda _: f"STRING_SESSION={session_str}",
            content,
            flags=re.MULTILINE,
        )
    else:
        updated = content.rstrip() + f"\nSTRING_SESSION={session_str}\n"
    env_path.write_text(updated, encoding="utf-8")
    if os.name == "posix":
        os.chmod(env_path, 0o600)


async def generate() -> None:
    cfg = load_config()
    print("Connecting to Telegram to generate StringSession...")
    async with TelegramClient(StringSession(), cfg.api_id, cfg.api_hash, proxy=cfg.proxy) as client:
        session_str = client.session.save()
        save_session_to_env(session_str)
        print("\n=== LOGIN SUCCESSFUL! ===")
        print("STRING_SESSION has been automatically saved to your .env file.")
        print("Keep .env private and never share it.")
        print("You can now close this window and double-click 2_start_bot.bat.\n")


if __name__ == "__main__":
    asyncio.run(generate())
