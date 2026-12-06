import asyncio
import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlencode, urlparse
from urllib.request import Request, urlopen

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command, CommandStart
from aiogram.types import Message, WebAppInfo
from aiogram.utils.keyboard import InlineKeyboardBuilder

BOT_TOKEN = "9196543063:AAE2iTOUn-1ItBXPrpaFLWHNzjnKI3txhos"
MINI_APP_BASE_URL = "https://tymayma64-ux.github.io/tg-music-miniapp/"
RENDER_PUBLIC_URL = os.environ.get("RENDER_EXTERNAL_URL", "").rstrip("/")
DB_FILE = "library.json"

dp = Dispatcher()


def load_library() -> list[dict]:
    if not os.path.exists(DB_FILE):
        return []
    try:
        with open(DB_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []


def save_library(items: list[dict]) -> None:
    with open(DB_FILE, "w", encoding="utf-8") as f:
        json.dump(items, f, ensure_ascii=False, indent=2)


def add_track_to_library(track: dict) -> None:
    items = load_library()
    items = [t for t in items if t.get("file_id") != track.get("file_id")]
    items.insert(0, track)
    save_library(items)


def get_tg_file_url(file_id: str) -> str | None:
    api_url = f"https://api.telegram.org/bot{BOT_TOKEN}/getFile?file_id={file_id}"
    with urlopen(api_url, timeout=15) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    file_path = data.get("result", {}).get("file_path")
    if not file_path:
        return None
    return f"https://api.telegram.org/file/bot{BOT_TOKEN}/{file_path}"


class AppHandler(BaseHTTPRequestHandler):
    def _set_cors(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Range, Content-Type")

    def do_OPTIONS(self):
        self.send_response(204)
        self._set_cors()
        self.end_headers()

    def do_GET(self):
        parsed = urlparse(self.path)

        if parsed.path == "/library":
            items = load_library()
            payload = json.dumps(items, ensure_ascii=False).encode("utf-8")
            self.send_response(200)
            self._set_cors()
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            return

        if parsed.path.startswith("/stream/"):
            file_id = parsed.path.split("/stream/", 1)[1].strip()
            if not file_id:
                self.send_error(400, "Missing file_id")
                return
            try:
                tg_url = get_tg_file_url(file_id)
                if not tg_url:
                    self.send_error(404, "File not found")
                    return

                headers = {}
                if "Range" in self.headers:
                    headers["Range"] = self.headers["Range"]

                req = Request(tg_url, headers=headers)
                with urlopen(req, timeout=30) as upstream:
                    self.send_response(upstream.status)
                    self._set_cors()
                    for h in ("Content-Type", "Content-Length", "Content-Range", "Accept-Ranges"):
                        val = upstream.headers.get(h)
                        if val:
                            self.send_header(h, val)
                    if not upstream.headers.get("Content-Type"):
                        self.send_header("Content-Type", "audio/mpeg")
                    self.end_headers()
                    while True:
                        chunk = upstream.read(65536)
                        if not chunk:
                            break
                        self.wfile.write(chunk)
            except Exception as e:
                self.send_error(502, f"Stream error: {e}")
            return

        self.send_response(200)
        self._set_cors()
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.end_headers()
        self.wfile.write(b"VibeMusic server is running")

    def log_message(self, format, *args):
        return


def start_http_server():
    port = int(os.environ.get("PORT", 10000))
    server = ThreadingHTTPServer(("0.0.0.0", port), AppHandler)
    threading.Thread(target=server.serve_forever, daemon=True).start()


def build_player_url(track: dict) -> str:
    stream_base = RENDER_PUBLIC_URL or "https://tglolbot.onrender.com"
    stream_url = f"{stream_base}/stream/{track['file_id']}"
    query = urlencode({
        "id": track["file_id"],
        "title": track["title"],
        "artist": track["artist"],
        "vibe": track.get("vibe", "neon"),
        "audio": stream_url,
        "api": stream_base,
    })
    return f"{MINI_APP_BASE_URL}?{query}"


@dp.message(CommandStart())
async def cmd_start(message: Message):
    await message.answer(
        "Кидай или пересылай мне любые аудиофайлы (MP3) — я сохраню их в твою библиотеку "
        "и открою в красивом плеере целиком.\n\n"
        "Команды:\n"
        "/list — показать последние добавленные треки\n"
        "Или просто напиши название песни для поиска."
    )


@dp.message(F.audio)
async def handle_audio(message: Message):
    audio = message.audio
    raw_name = (audio.file_name or "Без названия").rsplit(".", 1)[0]
    title = audio.title or raw_name
    artist = audio.performer or "Мой трек"

    track = {
        "file_id": audio.file_id,
        "title": title,
        "artist": artist,
        "duration": audio.duration or 0,
        "vibe": "neon",
    }
    add_track_to_library(track)

    builder = InlineKeyboardBuilder()
    builder.button(
        text=f"▶️ Слушать: {title} — {artist}",
        web_app=WebAppInfo(url=build_player_url(track)),
    )
    await message.answer(
        f"Добавил в плеер: **{title}** — {artist}",
        parse_mode="Markdown",
        reply_markup=builder.as_markup(),
    )


@dp.message(Command("list"))
async def cmd_list(message: Message):
    items = load_library()
    if not items:
        await message.answer("Пока пусто. Перешли мне любой аудиофайл из Telegram!")
        return

    builder = InlineKeyboardBuilder()
    for track in items[:10]:
        builder.button(
            text=f"▶️ {track['title']} — {track['artist']}",
            web_app=WebAppInfo(url=build_player_url(track)),
        )
    builder.adjust(1)
    await message.answer("Твои сохранённые треки:", reply_markup=builder.as_markup())


@dp.message(F.text)
async def handle_search(message: Message):
    q = message.text.strip().lower()
    items = load_library()
    found = [
        t for t in items
        if q in t.get("title", "").lower() or q in t.get("artist", "").lower()
    ]
    if not found:
        await message.answer(
            "В твоей библиотеке такого трека пока нет. Просто перешли мне его аудиофайл сюда!"
        )
        return

    builder = InlineKeyboardBuilder()
    for track in found[:8]:
        builder.button(
            text=f"▶️ {track['title']} — {track['artist']}",
            web_app=WebAppInfo(url=build_player_url(track)),
        )
    builder.adjust(1)
    await message.answer(f"Нашёл в твоей библиотеке ({len(found)}):", reply_markup=builder.as_markup())


async def main():
    start_http_server()
    bot = Bot(token=BOT_TOKEN)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
