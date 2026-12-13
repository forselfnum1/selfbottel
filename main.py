"""Main entry point for the Telegram selfbot and optional inline helper bot."""

from __future__ import annotations

import asyncio
import logging
import time

from telethon import TelegramClient
from telethon.sessions import StringSession

from config import load_config
from plugins import load_plugins
from plugins.panel import setup_bot

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
)
logger = logging.getLogger("selfbot")


async def run_bot() -> None:
    """Initialize TelegramClient, optional helper bot, load plugins, and run."""
    cfg = load_config()
    start_time = time.time()

    session = StringSession(cfg.string_session) if cfg.string_session else cfg.session_name
    client = TelegramClient(session, cfg.api_id, cfg.api_hash, proxy=cfg.proxy)

    loaded = load_plugins(client, cfg.cmd_prefix, start_time)
    logger.info("Loaded %d plugin(s): %s", len(loaded), ", ".join(loaded))

    await client.start()
    me = await client.get_me()
    logger.info(
        "Selfbot connected as id=%s | prefix='%s'",
        me.id,
        cfg.cmd_prefix,
    )

    tasks = [client.run_until_disconnected()]
    bot_client = None

    if cfg.helper_bot_token and cfg.helper_bot_username:
        # Use in-memory StringSession for bot_token auth to avoid leaving extra session files on disk.
        bot_client = TelegramClient(StringSession(), cfg.api_id, cfg.api_hash, proxy=cfg.proxy)
        await bot_client.start(bot_token=cfg.helper_bot_token)
        setup_bot(bot_client, me.id, cfg.cmd_prefix)
        logger.info("Suyred Panel helper bot connected as @%s", cfg.helper_bot_username)
        tasks.append(bot_client.run_until_disconnected())

    try:
        await asyncio.gather(*tasks)
    finally:
        if bot_client is not None:
            await bot_client.disconnect()


def main() -> None:
    try:
        asyncio.run(run_bot())
    except KeyboardInterrupt:
        logger.info("Selfbot stopped by user.")


if __name__ == "__main__":
    main()
