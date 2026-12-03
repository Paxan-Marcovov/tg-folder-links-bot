"""Полный прогон бота без сети: подставной Bot API (записывает все ответы бота) и подставной Telegram-аккаунт.
Никаких токенов и аккаунтов не нужно.  Запуск из корня проекта:  python tests/test_offline.py"""
import asyncio, os, sys, tempfile, time, itertools
from pathlib import Path

BOT_DIR = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent).resolve()
TMP = Path(tempfile.mkdtemp())
os.environ.update(BOT_TOKEN="123456:TEST", API_ID="1", API_HASH="x", ADMIN_IDS="100", DATA_DIR=str(TMP))
sys.path.insert(0, str(BOT_DIR))

from aiogram.client.session.base import BaseSession
from aiogram.methods import (SendMessage, SendPhoto, EditMessageMedia, SendMediaGroup, DeleteMessage, GetMe,
                             SetMyCommands)
from aiogram.types import Message, Chat, User, Update
from telethon import errors, functions, types as tt

import bot as B

# ---------- подставной Bot API ----------
SENT = []
ids_ = itertools.count(1000)


class FakeSession(BaseSession):
    async def make_request(self, bot, method, timeout=None):
        SENT.append(method)
        chat = Chat(id=getattr(method, "chat_id", 0) or 0, type="private")
        msg = lambda: Message(message_id=next(ids_), date=int(time.time()), chat=chat).as_(bot)
        if isinstance(method, (SendMessage, SendPhoto, EditMessageMedia)):
            if FAIL_EDIT and isinstance(method, EditMessageMedia):
                raise RuntimeError("edit failed")
            return msg()
        if isinstance(method, SendMediaGroup):
            return [msg() for _ in method.media]
        if isinstance(method, GetMe):
            return User(id=1, is_bot=True, first_name="bot", username="test_bot")
        return True

    async def close(self): pass
    async def stream_content(self, *a, **k):
        yield b""


FAIL_EDIT = False
B.bot = B.Bot("123456:TEST", session=FakeSession(), default=B.DefaultBotProperties(parse_mode="HTML"))


# ---------- подставной Telegram-аккаунт ----------
def channel(i, title, broadcast, username=None, usernames=None):
    return tt.Channel(id=i, title=title, photo=tt.ChatPhotoEmpty(), date=None, broadcast=broadcast, megagroup=not broadcast,
                      username=username, usernames=usernames, access_hash=1)


FOLDERS = {
    "Good1": dict(title=tt.TextWithEntities("Папка <Один> & Ко", []), chats=[
        channel(1, "Канал А", True, "chan_a"),
        channel(2, "Группа Б", False, "group_b"),
        channel(3, "Приватный", True),
        channel(4, "Мульти-юзернейм", False, None, [tt.Username("old_name", active=False), tt.Username("new_name", active=True)]),
        tt.ChannelForbidden(id=5, access_hash=1, title="Закрытый"),
        tt.Chat(id=6, title="Старая группа", photo=tt.ChatPhotoEmpty(), participants_count=3, date=None, version=1),
    ]),
    "Already": dict(filter_id=7, chats=[channel(8, "Уже моя", True, "mine")]),
    "Big": dict(title=tt.TextWithEntities("Большая", []), chats=[channel(100 + i, f"Чат номер {i} с длинным названием", False, f"chat_{i}") for i in range(150)]),
    "Empty": dict(title=tt.TextWithEntities("Пустая", []), chats=[]),
}


class FakeQR:
    def __init__(self, plan): self.plan, self.n = plan, 0; self.url = "tg://login?token=AAA0"
    async def wait(self, timeout=None):
        step = self.plan[min(self.n, len(self.plan) - 1)]
        self.n += 1
        if step == "timeout": raise asyncio.TimeoutError()
        if step == "2fa": raise errors.SessionPasswordNeededError(request=None)
        FC.auth = True
        return "user"
    async def recreate(self): self.url = f"tg://login?token=AAA{self.n}"


class FakeClient:
    def __init__(self): self.auth, self.conn, self.calls, self.qr_plan, self.flood = False, False, [], ["ok"], []
    def is_connected(self): return self.conn
    async def connect(self): self.conn = True
    async def disconnect(self): self.conn = False
    async def is_user_authorized(self): return self.auth
    async def get_me(self): return tt.User(id=555, first_name="Сервис", last_name="Акк", username="svc_acc")
    async def log_out(self):
        self.auth = False
        self.session = None   # как в Telethon: после выхода клиент непригоден
        return True
    async def qr_login(self):
        self.qr = FakeQR(self.qr_plan)
        return self.qr
    async def sign_in(self, password=None):
        if password != "secret":
            raise errors.PasswordHashInvalidError(request=None)
        self.auth = True
    async def __call__(self, req):
        assert self.session is not None, "клиент после выхода использован повторно!"
        self.calls.append(type(req).__name__)
        if isinstance(req, functions.chatlists.CheckChatlistInviteRequest):
            if self.flood:
                raise errors.FloodWaitError(request=None, capture=self.flood.pop(0))
            if req.slug == "Expired":
                raise errors.RPCError(request=None, message="INVITE_SLUG_EXPIRED", code=400)
            if req.slug == "NoNet":
                raise ConnectionError("x")
            f = FOLDERS.get(req.slug)
            if f is None:
                raise errors.RPCError(request=None, message="INVITE_SLUG_INVALID", code=400)
            if "filter_id" in f:
                return tt.chatlists.ChatlistInviteAlready(filter_id=f["filter_id"], missing_peers=[], already_peers=[], chats=f["chats"], users=[])
            return tt.chatlists.ChatlistInvite(title=f["title"], peers=[], chats=f["chats"], users=[])
        if isinstance(req, functions.messages.GetDialogFiltersRequest):
            return tt.messages.DialogFilters(filters=[tt.DialogFilterDefault(), tt.DialogFilterChatlist(
                id=7, title=tt.TextWithEntities("Моя папка", []), pinned_peers=[], include_peers=[])])
        raise AssertionError(req)


class FakeSess:
    def close(self): pass


FC = FakeClient()
FC.session = FakeSess()
B.client.session.close()      # закрыть файл сессии настоящего клиента, созданного при импорте
B.client = FC
NEWC = []
def _new():
    NEWC.append(1); FC.session = FakeSess(); return FC
B.new_client = _new
_sleep = asyncio.sleep
async def fast_sleep(s, *a): await _sleep(0)
B.asyncio.sleep = fast_sleep  # не ждать паузы/флуд-вейты по-настоящему

# ---------- отправка «сообщений» боту ----------
uid_ = itertools.count(1)


async def say(user, text=None, entities=None, caption=None, photo=False):
    SENT.clear()
    m = {"message_id": next(uid_), "date": int(time.time()), "chat": {"id": user, "type": "private"},
         "from": {"id": user, "is_bot": False, "first_name": "U"}}
    if text is not None:
        m["text"] = text
        if entities: m["entities"] = entities
        if text.startswith("/"):
            m.setdefault("entities", []).append({"type": "bot_command", "offset": 0, "length": len(text.split()[0])})
    if caption is not None:
        m["caption"] = caption
    if photo:
        m["photo"] = [{"file_id": "f", "file_unique_id": "u", "width": 1, "height": 1}]
    upd = Update.model_validate({"update_id": next(uid_), "message": m}, context={"bot": B.bot})
    await B.dp.feed_update(B.bot, upd)
    return list(SENT)


def texts(calls):
    out = []
    for c in calls:
        if isinstance(c, SendMessage): out.append(c.text)
        elif isinstance(c, SendPhoto): out.append("[PHOTO] " + (c.caption or ""))
        elif isinstance(c, EditMessageMedia): out.append("[EDIT] " + (c.media.caption or ""))
        elif isinstance(c, SendMediaGroup): out.append("[FILES] " + ",".join(x.media.filename for x in c.media) + " | " + (c.media[-1].caption or ""))
        elif isinstance(c, DeleteMessage): out.append("[DELETE]")
    return out


RESULTS = []


def check(name, cond, info=""):
    RESULTS.append((name, bool(cond)))
    print(("✅" if cond else "❌"), name, ("" if cond else f"\n     → {info}"))


ADMIN, USER = 100, 200


async def main():
    # --- без входа ---
    r = texts(await say(ADMIN, "/start"))
    check("/start у админа: инструкция + раздел админа", r and "Как пользоваться" in r[0] and "/login" in r[0], r)
    r = texts(await say(USER, "/start"))
    check("/start у обычного: без раздела админа", r and "Как пользоваться" in r[0] and "/login" not in r[0], r)
    r = texts(await say(USER, "/help"))
    check("/help работает", r and "Как пользоваться" in r[0], r)
    r = texts(await say(USER, "привет"))
    check("текст без ссылки → подсказка", r and "Не вижу ссылки" in r[0], r)
    r = texts(await say(USER, "https://t.me/addlist/Good1"))
    check("ссылка до входа (обычный) → «напиши админу»", r and "не подключён" in r[0] and "админу" in r[0], r)
    r = texts(await say(ADMIN, "https://t.me/addlist/Good1"))
    check("ссылка до входа (админ) → «/login»", r and "/login" in r[0], r)
    r = texts(await say(ADMIN, "/status"))
    check("/status до входа", r and "не подключён" in r[0], r)
    r = texts(await say(USER, "/status")) + texts(await say(USER, "/logout"))
    check("/status и /logout недоступны обычному", r == [], r)
    r = texts(await say(USER, "/login"))
    check("/login обычному → отказ", r and "только админ" in r[0], r)

    # --- вход по QR: два раза истёк код, потом отсканировали ---
    FC.qr_plan = ["timeout", "timeout", "ok"]
    r = texts(await say(ADMIN, "/login"))
    check("QR: фото + 2 обновления + «Готово»", r and r[0].startswith("[PHOTO]") and sum(x.startswith("[EDIT]") for x in r) == 2 and "Готово" in r[-1] and FC.auth, r)
    r = texts(await say(ADMIN, "/login"))
    check("/login когда уже вошли", r and "уже подключён" in r[0], r)
    r = texts(await say(ADMIN, "/status"))
    check("/status после входа показывает аккаунт", r and "Сервис Акк" in r[0] and "@svc_acc" in r[0], r)

    # --- ссылки ---
    r = texts(await say(USER, "вот папка https://t.me/addlist/Good1 смотри"))
    body = "\n".join(r)
    check("папка: заголовок экранирован", "Папка &lt;Один&gt; &amp; Ко" in body, body[:300])
    check("папка: публичные ссылки", all(x in body for x in ["https://t.me/chan_a", "https://t.me/group_b", "https://t.me/new_name"]), body)
    check("папка: неактивный юзернейм не взят", "old_name" not in body, body)
    check("папка: приватный помечен замком", "🔒" in body and "Приватный" in body, body)
    check("папка: недоступный чат пропущен", "Закрытый" not in body, body)
    check("папка: обычная группа учтена", "Старая группа" in body, body)
    check("папка: канал/группа значки", "📢 Канал А" in body and "👥 Группа Б" in body, body)
    check("папка: счётчик 5 чатов / 3 ссылки", "Чатов: <b>5</b>" in body and "ссылкой: <b>3</b>" in body, body)
    check("папка: «Смотрю…» удалено, файлы пришли", "[DELETE]" in r and any(x.startswith("[FILES]") and ".csv" in x and "ссылок: <b>3</b>" in x for x in r), r)
    calls = SENT
    files = next(c for c in calls if isinstance(c, SendMediaGroup))
    data = {x.media.filename.split("_")[0]: x.media.data.decode("utf-8-sig") for x in files.media}
    check("links.txt — только 3 ссылки", data["links"].split() == ["https://t.me/chan_a", "https://t.me/group_b", "https://t.me/new_name"], data["links"])
    check("folders.csv — заголовок и 5 строк", data["folders"].count("\n") >= 5, data)

    r = texts(await say(USER, "https://t.me/addlist/Good1\nt.me/addlist/Good1\ntg://addlist?slug=Empty https://t.me/addlist/Nope"))
    body = "\n".join(r)
    check("несколько ссылок: повтор убран, пустая папка, ошибка неверной", body.count("Папка &lt;Один&gt;") == 1 and "Пустая" in body
          and "Nope" in body and "ссылка неверная" in body, body[:500])

    r = texts(await say(USER, "папка", entities=[{"type": "text_link", "offset": 0, "length": 5, "url": "https://t.me/addlist/Good1"}]))
    check("ссылка, спрятанная в тексте-гиперссылке", any("chan_a" in x for x in r), r)
    r = texts(await say(USER, caption="смотри https://t.me/addlist/Good1", photo=True))
    check("ссылка в подписи к фото", any("chan_a" in x for x in r), r)

    r = texts(await say(USER, "https://t.me/addlist/Already"))
    check("папка уже добавлена у аккаунта → название из его папок", any("Моя папка" in x for x in r), r)

    r = texts(await say(USER, "https://t.me/addlist/Big"))
    msgs = [x for x in r if x.startswith("📂") or x[:1].isdigit()]
    check("большая папка (150 чатов) режется на части < 4096", len(msgs) >= 2 and all(len(x) < 4096 for x in r) and "150." in "\n".join(r), [len(x) for x in r])

    r = texts(await say(USER, "https://t.me/addlist/Expired t.me/addlist/NoNet"))
    body = "\n".join(r)
    check("ошибки: устарела / нет связи", "устарела" in body and "нет связи" in body and not any(x.startswith("[FILES]") for x in r), body)

    FC.flood = [5]
    r = texts(await say(USER, "https://t.me/addlist/Good1"))
    check("FloodWait 5 с → подождал и выдал", any("chan_a" in x for x in r), r)
    FC.flood = [5000]
    r = texts(await say(USER, "https://t.me/addlist/Good1"))
    check("FloodWait 5000 с → понятная ошибка", any("подождать 5000" in x for x in r), r)

    # --- доступ только для списка ---
    B.ALLOWED = {300}
    r1 = texts(await say(USER, "https://t.me/addlist/Good1")); r2 = texts(await say(300, "https://t.me/addlist/Good1")); r3 = texts(await say(ADMIN, "/start"))
    check("ALLOWED_USERS: чужой не пускается, свой и админ — да", r1 and "приватный" in r1[0] and any("chan_a" in x for x in r2) and "Как пользоваться" in r3[0], (r1, r2[:1], r3[:1]))
    B.ALLOWED = set()

    # --- выход ---
    (TMP / "account.session").write_text("x")
    r = texts(await say(ADMIN, "/logout"))
    check("/logout: выход + файл сессии удалён + клиент пересоздан", r and "Вышел" in r[0] and not FC.auth and not (TMP / "account.session").exists() and NEWC and FC.session, r)
    r = texts(await say(USER, "https://t.me/addlist/Good1"))
    check("после выхода ссылки не работают, понятное сообщение", r and "не подключён" in r[0], r)

    # --- вход с облачным паролем ---
    FC.qr_plan = ["2fa"]
    r = texts(await say(ADMIN, "/login"))
    check("QR + 2FA → просит пароль", any("облачный пароль" in x for x in r), r)
    r = texts(await say(ADMIN, "wrong"))
    check("неверный пароль: сообщение удалено, просит ещё раз", r and r[0] == "[DELETE]" and "Неверный пароль" in r[1] and not FC.auth, r)
    r = texts(await say(ADMIN, "secret"))
    check("верный пароль: сообщение удалено, «Готово»", r and r[0] == "[DELETE]" and "Готово" in r[-1] and FC.auth, r)
    r = texts(await say(ADMIN, "https://t.me/addlist/Good1"))
    check("после входа с 2FA ссылки снова работают", any("chan_a" in x for x in r), r)

    r = texts(await say(ADMIN, "/logout")) + texts(await say(ADMIN, "/logout"))
    check("/logout дважды подряд (уже не вошли) — без ошибок", len(r) == 2 and all("Вышел" in x for x in r), r)

    # --- QR так и не отсканировали ---
    FC.auth = False
    FC.qr_plan = ["timeout"]
    r = texts(await say(ADMIN, "/login"))
    check("QR не отсканировали 6 раз → «Время вышло»", r and "Время вышло" in r[-1] and sum(x.startswith("[EDIT]") for x in r) == 5, r)

    # --- если Telegram не дал отредактировать фото QR ---
    global FAIL_EDIT
    FAIL_EDIT = True
    FC.qr_plan = ["timeout", "ok"]
    r = texts(await say(ADMIN, "/login"))
    check("не вышло обновить фото QR → шлёт новое", sum(x.startswith("[PHOTO]") for x in r) == 2 and "Готово" in r[-1], r)
    FAIL_EDIT = False

    # --- параллельно несколько людей ---
    SENT.clear()
    await asyncio.gather(*(say(1000 + i, "https://t.me/addlist/Good1") for i in range(5)))
    check("5 человек одновременно — все получили файлы", sum(isinstance(c, SendMediaGroup) for c in SENT) == 5, len(SENT))

    ok = sum(x[1] for x in RESULTS)
    print(f"\nИТОГО: {ok} из {len(RESULTS)} проверок прошли")
    sys.exit(0 if ok == len(RESULTS) else 1)

asyncio.run(main())
