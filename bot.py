import asyncio
import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import quote
from urllib.request import urlopen

from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart
from aiogram.types import Message, WebAppInfo
from aiogram.utils.keyboard import InlineKeyboardBuilder

BOT_TOKEN = "9196543063:AAE2iTOUn-1ItBXPrpaFLWHNzjnKI3txhos"
MINI_APP_BASE_URL = "https://tymayma64-ux.github.io/tg-music-miniapp/"
TRACKS_URL = f"{MINI_APP_BASE_URL}tracks.json"

dp = Dispatcher()


class HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-type", "text/plain; charset=utf-8")
        self.end_headers()
        self.wfile.write(b"Bot is running")

    def log_message(self, format, *args):
        return


def start_health_server():
    port = int(os.environ.get("PORT", 10000))
    server = ThreadingHTTPServer(("0.0.0.0", port), HealthHandler)
    threading.Thread(target=server.serve_forever, daemon=True).start()


def load_tracks() -> list[dict]:
    try:
        with urlopen(TRACKS_URL, timeout=10) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception:
        return []


def search_tracks(query: str) -> list[dict]:
    q = query.strip().lower()
    tracks = load_tracks()
    if not q:
        return tracks
    return [
        t for t in tracks
        if q in t.get("title", "").lower() or q in t.get("artist", "").lower()
    ]


@dp.message(CommandStart())
async def cmd_start(message: Message):
    await message.answer(
        "Напиши название песни или исполнителя — я найду трек и открою его в плеере."
    )


@dp.message(F.text)
async def handle_search(message: Message):
    found = search_tracks(message.text)
    if not found:
        await message.answer("Ничего не нашёл. Попробуй другое название или исполнителя.")
        return

    builder = InlineKeyboardBuilder()
    for track in found[:10]:
        track_id = quote(track["id"])
        url = f"{MINI_APP_BASE_URL}?track={track_id}"
        builder.button(
            text=f"▶️ {track['title']} — {track['artist']}",
            web_app=WebAppInfo(url=url),
        )
    builder.adjust(1)

    await message.answer(
        f"Нашёл треков: {len(found)}. Нажми на нужный, чтобы открыть плеер:",
        reply_markup=builder.as_markup(),
    )


async def main():
    start_health_server()
    bot = Bot(token=BOT_TOKEN)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
