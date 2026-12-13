# Telegram Selfbot (Telethon) — Suyred Panel

A modular, lightweight Telegram selfbot ready to run locally (with SOCKS5/HTTP proxy support) or on cloud worker hosts (Railway, Docker, VPS) using `StringSession`.

## Quick Start (Windows)

1. Double-click `1_login.bat` (or run `.\.venv\Scripts\python.exe session_gen.py`) to log in and save `STRING_SESSION` automatically to `.env`.
2. Double-click `2_start_bot.bat` (or run `.\.venv\Scripts\python.exe main.py`).
3. Optional: to enable clickable inline buttons in **Suyred Panel** (`.panel`), create a bot with `@BotFather`, enable `/setinline`, and set `HELPER_BOT_TOKEN` and `HELPER_BOT_USERNAME` in `.env`.

## Command Categories

Run `.help` or `.panel` in Telegram for the categorized minimalist menu:

- **عمومی (`general.py`, `panel.py`)**: `.ping`, `.alive`, `.help`, `.id`, `.panel`
- **ابزارها (`tools.py`, `afk.py`)**: `.del`, `.purge`, `.save`, `.steal`, `.type`, `.tr`, `.calc`, `.remind`, `.info`, `.whois`, `.filter`, `.delfilter`, `.filters`, `.afk`, `.unafk`
- **ساعت و پروفایل (`clock.py`)**: `.clockfonts`, `.clockfont`, `.clockdate`, `.clockbio`, `.clockname`, `.clone`, `.revert`
- **ضدحذف و امنیت (`security.py`)**: `.antidel`, `.antiedit`, `.dl`, `.pmguard`, `.approve`, `.disapprove`, `.typing`, `.recording`
- **دوست و دشمن (`relations.py`)**: `.friend`, `.unfriend`, `.friendmode`, `.friendlist`, `.friendadd`, `.enemy`, `.unenemy`, `.enemymode`, `.enemylist`, `.enemyadd`
- **مدیریت گروه (`group.py`)**: `.ban`, `.unban`, `.mute`, `.unmute`, `.pin`, `.unpin`, `.welcome`, `.tagall`
- **سرگرمی (`fun.py`)**: `.heart`, `.bigheart`, `.bomb`, `.police`, `.rocket`, `.rain`, `.moon`, `.loading`, `.hack`, `.love`, `.coin`, `.roll`, `.8ball`, `.truth`, `.dare`, `.iq`, `.luck`, `.ship`, `.mock`, `.reverse`, `.spoiler`, `.font`
