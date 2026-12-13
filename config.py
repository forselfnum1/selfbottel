"""Configuration loader and proxy parser for the Telegram selfbot."""

from __future__ import annotations

import os
from dataclasses import dataclass
from urllib.parse import urlparse

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Config:
    """Validated runtime configuration."""

    api_id: int
    api_hash: str
    string_session: str
    session_name: str
    cmd_prefix: str
    proxy: tuple | None
    helper_bot_token: str = ""
    helper_bot_username: str = ""


def parse_proxy(proxy_url: str) -> tuple | None:
    """Parse a proxy URL (socks5/socks4/http) into a Telethon-compatible tuple."""
    raw = proxy_url.strip()
    if not raw:
        return None

    parsed = urlparse(raw)
    scheme = (parsed.scheme or "").lower()
    if scheme in ("socks5", "socks5h"):
        ptype = "socks5"
    elif scheme in ("socks4", "socks4a"):
        ptype = "socks4"
    elif scheme in ("http", "https"):
        ptype = "http"
    else:
        raise ValueError(
            f"Unsupported PROXY_URL scheme '{parsed.scheme}'. Use socks5://, socks4://, or http://."
        )

    try:
        port = parsed.port
    except ValueError as exc:
        raise ValueError("PROXY_URL contains an invalid port number.") from exc

    if not parsed.hostname or port is None or not (1 <= port <= 65535):
        raise ValueError(
            "PROXY_URL must include a valid hostname and port (1-65535, e.g. socks5://127.0.0.1:10808)."
        )

    return (
        ptype,
        parsed.hostname,
        port,
        True,
        parsed.username,
        parsed.password,
    )


def load_config() -> Config:
    """Load and validate environment variables into a Config instance."""
    api_id_raw = os.getenv("API_ID", "").strip()
    api_hash = os.getenv("API_HASH", "").strip()

    if not api_id_raw.isdigit() or int(api_id_raw) <= 0:
        raise RuntimeError("API_ID is missing or invalid. Set it in .env or environment variables.")
    if not api_hash or api_hash == "your_api_hash_here":
        raise RuntimeError("API_HASH is missing or invalid. Set it in .env or environment variables.")

    prefix = os.getenv("CMD_PREFIX", ".").strip() or "."
    return Config(
        api_id=int(api_id_raw),
        api_hash=api_hash,
        string_session=os.getenv("STRING_SESSION", "").strip(),
        session_name=os.getenv("SESSION_NAME", "selfbot").strip() or "selfbot",
        cmd_prefix=prefix,
        proxy=parse_proxy(os.getenv("PROXY_URL", "")),
        helper_bot_token=os.getenv("HELPER_BOT_TOKEN", "").strip(),
        helper_bot_username=os.getenv("HELPER_BOT_USERNAME", "").strip().lstrip("@"),
    )
