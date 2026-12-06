import asyncio
import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import quote, urlencode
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


def load_local_tracks() -> list[dict]:
    try:
        with urlopen(TRACKS_URL, timeout=10) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception:
        return []


def search_itunes(query: str) -> list[dict]:
    params = urlencode({"term": query, "media": "music", "entity": "song", "limit": 8})
    url = f"https://itunes.apple.com/search?{params}"
    try:
        with urlopen(url, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        results = []
        for idx, item in enumerate(data.get("results", []), start=1):
            preview = item.get("previewUrl")
            title = item.get("trackName")
            artist = item.get("artistName")
            if preview and title and artist:
                results.append({
                    "id": str(item.get("trackId", idx)),
                    "title": title,
                    "artist": artist,
                    "audioUrl": preview,
                })
        return results
    except Exception:
        return []


def search_tracks(query: str) -> list[dict]:
    q = query.strip().lower()
    local = load_local_tracks()
    matched = [
        t for t in local
        if q in t.get("title", "").lower() or q in t.get("artist", "").lower()
    ]
    if matched:
        return matched
    return search_itunes(query.strip())


@dp.message(CommandStart())
async def cmd_start(message: Message):
    await message.answer(
        "Напиши название песни или исполнителя — поищу в каталоге и открою плеер."
    )


@dp.message(F.text)
async def handle_search(message: Message):
    found = search_tracks(message.text)
    if not found:
        await message.answer("Ничего не нашёл. Попробуй другой запрос.")
        return

    builder = InlineKeyboardBuilder()
    for track in found[:8]:
        query_str = urlencode({
            "id": track.get("id", ""),
            "title": track.get("title", ""),
            "artist": track.get("artist", ""),
            "audio": track.get("audioUrl", ""),
        })
        url = f"{MINI_APP_BASE_URL}?{query_str}"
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
