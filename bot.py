"""TG Folder Links Bot — Telegram-бот, который достаёт ссылки на все группы и каналы из папки Telegram
(ссылка вида t.me/addlist/...). Работает через обычный Telegram-аккаунт (Telethon), бот — через aiogram.

Запуск:  python bot.py      (настройки — в файле .env рядом, см. .env.example)
Вход в аккаунт: владелец пишет боту /login и сканирует QR-код телефоном.
"""
import asyncio
import csv
import html
import io
import logging
import os
import re
import time
from pathlib import Path

from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.filters import Command, CommandStart
from aiogram.types import BotCommand, BufferedInputFile, InputMediaDocument, InputMediaPhoto, Message
from telethon import TelegramClient, errors, functions, types

VERSION = "1.0.0"
ROOT = Path(__file__).resolve().parent


# ---------------- настройки ----------------
def load_env(path: Path) -> None:
    """Простейшее чтение .env (KEY=VALUE), без лишних библиотек. Переменные окружения важнее файла."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


load_env(ROOT / ".env")


def need(name: str) -> str:
    v = os.environ.get(name, "").strip()
    if not v:
        raise SystemExit(f"Не задан {name}. Скопируйте .env.example в .env и заполните его (см. README).")
    return v


def ids(name: str) -> set[int]:
    return {int(x) for x in re.findall(r"-?\d+", os.environ.get(name, ""))}


BOT_TOKEN = need("BOT_TOKEN")
try:
    API_ID = int(need("API_ID"))
except ValueError:
    raise SystemExit("API_ID должен быть числом (см. https://my.telegram.org/apps)")
API_HASH = need("API_HASH")
need("ADMIN_IDS")
ADMINS = ids("ADMIN_IDS")              # кто может /login, /logout, /status
ALLOWED = ids("ALLOWED_USERS")         # пусто = бот отвечает всем
DATA = Path(os.environ.get("DATA_DIR", ROOT / "data"))
DATA.mkdir(parents=True, exist_ok=True)
SESSION = DATA / "account"

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("folder-bot")
logging.getLogger("telethon").setLevel(logging.WARNING)

def new_client() -> TelegramClient:
    return TelegramClient(str(SESSION), API_ID, API_HASH, device_model="TG Folder Links Bot",
                          system_version="Linux", app_version=VERSION)


client = new_client()
tg_lock = asyncio.Lock()   # запросы к Telegram — по одному, чтобы не ловить ограничения
login_state: dict[int, dict] = {}  # админ -> {"stage": "password", ...}

SLUG_RE = re.compile(r"(?:t\.me/addlist/|telegram\.me/addlist/|tg://addlist\?slug=)([\w-]+)", re.I)


# ---------------- работа с Telegram-аккаунтом ----------------
def human_error(e: Exception) -> str:
    s = str(e).upper()
    if "INVITE_SLUG_EXPIRED" in s:
        return "ссылка устарела или папку удалили"
    if "SLUG" in s:
        return "ссылка неверная"
    if isinstance(e, errors.FloodWaitError):
        return f"Telegram просит подождать {e.seconds} с"
    if isinstance(e, (ConnectionError, OSError)):
        return "нет связи с Telegram"
    return f"{type(e).__name__}: {e}"


async def authorized() -> bool:
    if not client.is_connected():
        await client.connect()
    return await client.is_user_authorized()


async def read_folder(slug: str) -> dict:
    """Состав папки по ссылке-приглашению. Ни во что не вступает — только смотрит превью."""
    async with tg_lock:
        for attempt in range(3):
            try:
                r = await client(functions.chatlists.CheckChatlistInviteRequest(slug=slug))
                break
            except errors.FloodWaitError as e:
                if e.seconds > 300 or attempt == 2:
                    raise
                log.warning("FloodWait %s с — ждём", e.seconds)
                await asyncio.sleep(e.seconds + 1)
        title = getattr(r, "title", None)
        title = getattr(title, "text", title)
        if not isinstance(title, str) and getattr(r, "filter_id", None) is not None:
            # папка уже добавлена у аккаунта — название берём из его папок
            fs = await client(functions.messages.GetDialogFiltersRequest())
            for f in getattr(fs, "filters", fs):
                if getattr(f, "id", None) == r.filter_id:
                    t = getattr(f, "title", "")
                    title = getattr(t, "text", t)
        await asyncio.sleep(1)  # небольшая пауза между папками
    title = title if isinstance(title, str) and title else f"Папка {slug}"
    rows = []
    for ch in r.chats:
        if isinstance(ch, (types.ChatForbidden, types.ChannelForbidden)):
            continue
        kind = "канал" if isinstance(ch, types.Channel) and ch.broadcast else "группа"
        un = getattr(ch, "username", None) or next(
            (u.username for u in (getattr(ch, "usernames", None) or []) if u.active), None)
        rows.append({"folder": title, "title": getattr(ch, "title", "") or "", "kind": kind,
                     "link": f"https://t.me/{un}" if un else ""})
    return {"title": title, "slug": slug, "rows": rows}


# ---------------- оформление ответа ----------------
def folder_text(f: dict) -> list[str]:
    """Текст по одной папке, порезанный на сообщения до ~3800 символов."""
    rows = f["rows"]
    public = [r for r in rows if r["link"]]
    head = (f"📂 <b>{html.escape(f['title'], quote=False)}</b>\n"
            f"Чатов: <b>{len(rows)}</b> · с открытой ссылкой: <b>{len(public)}</b>\n\n")
    lines = []
    for i, r in enumerate(rows, 1):
        icon = "📢" if r["kind"] == "канал" else "👥"
        name = html.escape(r["title"], quote=False) or "без названия"
        lines.append(f"{i}. {icon} {name}\n" + (f"    {r['link']}" if r["link"] else "    🔒 <i>приватный, нет открытой ссылки</i>"))
    parts, cur = [], head
    for ln in lines:
        if len(cur) + len(ln) + 1 > 3800:
            parts.append(cur)
            cur = ""
        cur += ln + "\n"
    parts.append(cur)
    return parts


def make_files(folders: list[dict]) -> list[BufferedInputFile]:
    stamp = time.strftime("%Y-%m-%d_%H-%M")
    txt = []
    for f in folders:
        txt += [f"Папка «{f['title']}» — {len(f['rows'])} чатов (https://t.me/addlist/{f['slug']})", ""]
        txt += [f"{r['link'] or '(приватный, нет ссылки)'}  —  {r['title']} [{r['kind']}]" for r in f["rows"]]
        txt.append("")
    links_only = "\n".join(r["link"] for f in folders for r in f["rows"] if r["link"]) + "\n"
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")
    w.writerow(["Папка", "Название", "Тип", "Ссылка"])
    for f in folders:
        for r in f["rows"]:
            w.writerow([r["folder"], r["title"], r["kind"], r["link"]])
    return [
        BufferedInputFile(links_only.encode("utf-8"), f"links_{stamp}.txt"),
        BufferedInputFile("\n".join(txt).encode("utf-8"), f"folders_{stamp}.txt"),
        BufferedInputFile(("﻿" + buf.getvalue()).encode("utf-8"), f"folders_{stamp}.csv"),  # BOM — чтобы Excel понял кириллицу
    ]


HELP = (
    "👋 <b>Привет! Я достаю ссылки на все группы и каналы из папки Telegram.</b>\n\n"
    "<b>Как пользоваться:</b>\n"
    "1. Скопируй ссылку на папку — она выглядит так:\n<code>https://t.me/addlist/AbCdEf123</code>\n"
    "2. Пришли её мне (можно сразу несколько — каждую с новой строки).\n"
    "3. Получишь список чатов со ссылками и файлы:\n"
    "   • <b>links.txt</b> — только ссылки, по одной на строку\n"
    "   • <b>folders.txt</b> — ссылки с названиями\n"
    "   • <b>folders.csv</b> — таблица для Excel\n\n"
    "🔒 Я ни во что не вступаю — только смотрю, что лежит в папке.\n"
    "У приватных чатов открытой ссылки нет — они помечены замком."
)


# ---------------- бот ----------------
bot = Bot(BOT_TOKEN, default=DefaultBotProperties(parse_mode="HTML", link_preview_is_disabled=True))
dp = Dispatcher()


def allowed(m: Message) -> bool:
    return not ALLOWED or m.from_user.id in ALLOWED or m.from_user.id in ADMINS


def is_admin(m: Message) -> bool:
    return m.from_user.id in ADMINS


@dp.message(CommandStart())
@dp.message(Command("help"))
async def cmd_start(m: Message):
    if not allowed(m):
        return await m.answer("⛔ Этот бот приватный.")
    text = HELP
    if is_admin(m):
        text += ("\n\n⚙️ <b>Для админа:</b> /status — состояние аккаунта, /login — войти в аккаунт по QR-коду, "
                 "/logout — выйти из аккаунта.")
    await m.answer(text)


@dp.message(Command("status"))
async def cmd_status(m: Message):
    if not is_admin(m):
        return
    if await authorized():
        me = await client.get_me()
        name = " ".join(x for x in (me.first_name, me.last_name) if x)
        await m.answer(f"✅ Аккаунт подключён: <b>{html.escape(name, quote=False)}</b>" + (f" (@{me.username})" if me.username else "")
                       + f"\nВерсия бота: {VERSION}")
    else:
        await m.answer("❌ Аккаунт не подключён. Нажми /login")


@dp.message(Command("logout"))
async def cmd_logout(m: Message):
    global client
    if not is_admin(m):
        return
    async with tg_lock:
        if await authorized():
            await client.log_out()          # Telethon сам удаляет файл сессии
        else:
            await client.disconnect()
            client.session.close()
        for p in DATA.glob("account.session*"):
            p.unlink(missing_ok=True)
        client = new_client()               # после выхода старый клиент непригоден — создаём новый
        login_state.pop(m.from_user.id, None)
    await m.answer("👋 Вышел из аккаунта, сессия удалена. Чтобы войти снова — /login")


@dp.message(Command("login"))
async def cmd_login(m: Message):
    if not is_admin(m):
        return await m.answer("⛔ Входить в аккаунт может только админ (ADMIN_IDS в .env).")
    if await authorized():
        return await m.answer("✅ Аккаунт уже подключён. /status — посмотреть какой, /logout — выйти.")
    import qrcode
    qr = await client.qr_login()
    msg = None
    for _ in range(6):  # QR-код живёт ~30 с — обновляем до 6 раз
        img = qrcode.make(qr.url)
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        caption = ("📱 <b>Вход в аккаунт по QR-коду</b>\n\n"
                   "На телефоне: <b>Telegram → Настройки → Устройства → Подключить устройство</b> "
                   "и наведи камеру на этот код.\n\n"
                   "⚠️ Используй <b>отдельный</b> аккаунт, не свой основной.\nКод обновляется каждые ~30 секунд.")
        photo = BufferedInputFile(buf.getvalue(), "qr.png")
        if msg is None:
            msg = await m.answer_photo(photo, caption=caption)
        else:
            try:
                await msg.edit_media(InputMediaPhoto(media=photo, caption=caption))
            except Exception:
                msg = await m.answer_photo(photo, caption=caption)
        try:
            await qr.wait(timeout=30)
            break
        except asyncio.TimeoutError:
            await qr.recreate()
        except errors.SessionPasswordNeededError:
            login_state[m.from_user.id] = {"stage": "password"}
            return await m.answer("🔐 На аккаунте включён облачный пароль (2FA). Пришли его следующим сообщением — "
                                  "я сразу удалю сообщение из чата.")
        except Exception as e:  # noqa: BLE001
            log.warning("Вход по QR: %s", e)
            return await m.answer(f"❌ Не получилось войти: {html.escape(human_error(e))}. Попробуй /login ещё раз.")
    else:
        return await m.answer("⌛ Время вышло. Нажми /login ещё раз.")
    await done_login(m)


async def done_login(m: Message):
    me = await client.get_me()
    name = " ".join(x for x in (me.first_name, me.last_name) if x)
    await m.answer(f"✅ Готово! Подключён аккаунт <b>{html.escape(name, quote=False)}</b>. Теперь присылай ссылки на папки.")


@dp.message(F.text, lambda m: login_state.get(m.from_user.id, {}).get("stage") == "password")
async def on_password(m: Message):
    pwd = m.text
    try:
        await m.delete()
    except Exception:
        pass
    try:
        await client.sign_in(password=pwd)
    except errors.PasswordHashInvalidError:
        return await m.answer("❌ Неверный пароль. Пришли ещё раз (или /login заново).")
    except Exception as e:  # noqa: BLE001
        login_state.pop(m.from_user.id, None)
        return await m.answer(f"❌ Не получилось войти: {html.escape(human_error(e))}. Нажми /login ещё раз.")
    login_state.pop(m.from_user.id, None)
    await done_login(m)


@dp.message(F.text | F.caption)
async def on_text(m: Message):
    if not allowed(m):
        return await m.answer("⛔ Этот бот приватный.")
    text = m.text or m.caption or ""
    # ссылки могут быть спрятаны в тексте-ссылке (entities) — достаём и их
    for ent in (m.entities or m.caption_entities or []):
        if ent.url:
            text += "\n" + ent.url
    slugs = list(dict.fromkeys(SLUG_RE.findall(text)))
    if not slugs:
        return await m.answer("🤔 Не вижу ссылки на папку. Нужна ссылка вида <code>https://t.me/addlist/XXXX</code>\n/help — инструкция")
    if not await authorized():
        await m.answer("⚠️ Бот ещё не подключён к аккаунту Telegram." +
                       (" Нажми /login." if is_admin(m) else " Напиши админу бота."))
        return
    wait = await m.answer(f"🔍 Смотрю папк{'у' if len(slugs) == 1 else 'и'} ({len(slugs)})…")
    folders, fails = [], []
    for slug in slugs:
        try:
            folders.append(await read_folder(slug))
        except Exception as e:  # noqa: BLE001
            log.info("Папка %s: %s", slug, e)
            fails.append(f"• <code>{html.escape(slug, quote=False)}</code> — {html.escape(human_error(e))}")
    try:
        await wait.delete()
    except Exception:
        pass
    for f in folders:
        for part in folder_text(f):
            await m.answer(part)
    if fails:
        await m.answer("❌ Не получилось:\n" + "\n".join(fails))
    if folders and any(f["rows"] for f in folders):
        total = sum(len(f["rows"]) for f in folders)
        links = sum(1 for f in folders for r in f["rows"] if r["link"])
        files = make_files(folders)
        cap = f"💾 Всего чатов: <b>{total}</b>, ссылок: <b>{links}</b>"
        media = [InputMediaDocument(media=x, caption=cap if i == len(files) - 1 else None, parse_mode="HTML")
                 for i, x in enumerate(files)]
        await m.answer_media_group(media)


async def main():
    from aiogram.exceptions import TelegramUnauthorizedError
    try:
        me = await bot.get_me()
    except TelegramUnauthorizedError:
        await bot.session.close()
        raise SystemExit("BOT_TOKEN неверный — возьмите токен у @BotFather и проверьте .env")
    await client.connect()
    log.info("Бот @%s запущен. Аккаунт подключён: %s", me.username, await client.is_user_authorized())
    await bot.set_my_commands([BotCommand(command="start", description="Как пользоваться"),
                               BotCommand(command="help", description="Инструкция")])
    try:
        await dp.start_polling(bot)
    finally:
        await client.disconnect()


if __name__ == "__main__":
    asyncio.run(main())
