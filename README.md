<div align="center">

<img src="docs/icon.png" width="110" alt="TG Folder Links Bot">

# TG Folder Links Bot

**Telegram-бот, который достаёт ссылки на все группы и каналы из папки Telegram**

Отправляете боту ссылку `t.me/addlist/...` → получаете список всех чатов папки с открытыми ссылками
и файлы TXT / Excel. Ставится на ваш сервер за 5 минут.

![Python](https://img.shields.io/badge/Python-3.10+-3776AB?logo=python&logoColor=white)
![aiogram](https://img.shields.io/badge/aiogram-3-2CA5E0?logo=telegram&logoColor=white)
![Telethon](https://img.shields.io/badge/Telethon-1.4x-26A5E4?logo=telegram&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-ready-2496ED?logo=docker&logoColor=white)
![Tests](https://img.shields.io/badge/tests-42%20passed-brightgreen)
![License](https://img.shields.io/badge/license-MIT-green)

<img src="docs/chat.png" width="640" alt="Пример работы бота">

</div>

---

## 📌 Зачем это нужно

В Telegram можно поделиться целой **папкой** чатов — одной ссылкой `t.me/addlist/...`. Но посмотреть, какие именно
группы в ней лежат, и забрать их ссылки нельзя: Telegram предлагает только «добавить папку» и вступить во все чаты сразу.

Этот бот показывает состав папки **без вступления** — название, тип (группа / канал) и открытую ссылку каждого чата.
Это бот-версия программы [TG Folder Links](https://github.com/Paxan-Marcovov/tg-folder-links) для Windows:
пользоваться можно с телефона, и сразу нескольким людям.

## ✨ Возможности

| | |
|---|---|
| 🔍 **Без вступления** | Бот только читает состав папки — не вступает в чаты, ничего не пишет |
| 📚 **Несколько папок сразу** | Пришлите несколько ссылок одним сообщением — бот разберёт каждую |
| 💾 **3 файла на выходе** | `links.txt` — только ссылки · `folders.txt` — ссылки с названиями · `folders.csv` — таблица для Excel |
| 🔒 **Приватные чаты** | Чаты без открытой ссылки помечены замком — их видно, но ссылки у них нет |
| 📱 **Вход по QR-коду прямо в боте** | Не нужна консоль: админ пишет `/login` и сканирует код телефоном. Облачный пароль (2FA) поддерживается |
| 👥 **Для всех или только для своих** | По умолчанию бот отвечает всем; можно ограничить списком ID |
| ⏳ **Бережёт аккаунт** | Запросы к Telegram идут по очереди; если Telegram просит подождать — бот ждёт сам |
| 🐳 **Docker** | Запуск одной командой, бот сам поднимается после перезагрузки сервера |

## ⚙️ Как это устроено

Обычный бот Telegram **не может** смотреть папки — это умеют только аккаунты. Поэтому за ботом стоит
обычный Telegram-аккаунт (лучше отдельный), через который бот и смотрит состав папок:

```mermaid
sequenceDiagram
    autonumber
    participant U as 🧑 Пользователь
    participant B as 🤖 Бот
    participant A as 👤 Сервисный аккаунт
    participant T as ✈️ Telegram

    U->>B: t.me/addlist/XXXX
    B->>A: что в этой папке?
    A->>T: chatlists.checkChatlistInvite (только чтение)
    T-->>A: список групп и каналов
    A-->>B: названия + ссылки
    B-->>U: список + links.txt / folders.txt / folders.csv
```

`chatlists.checkChatlistInvite` — тот же официальный метод, которым приложение Telegram показывает превью папки
перед добавлением. В чаты аккаунт не вступает.

## 🚀 Установка

### Что понадобится

| Что | Где взять |
|---|---|
| 🖥 Сервер или компьютер, который работает 24/7 | любой VPS с Linux (подойдёт самый дешёвый) или свой ПК |
| 🤖 Токен бота | [@BotFather](https://t.me/BotFather) → `/newbot` → придумайте имя → скопируйте токен |
| 🔑 `API_ID` и `API_HASH` | [my.telegram.org/apps](https://my.telegram.org/apps) → войти по номеру → создать приложение (название любое, платформа *Desktop*) |
| 🆔 Ваш Telegram ID | напишите [@userinfobot](https://t.me/userinfobot) — он пришлёт число |
| 👤 Отдельный Telegram-аккаунт | через него бот будет смотреть папки (можно и свой, но отдельный — надёжнее) |

### Шаг 1. Скачать бота

```bash
git clone https://github.com/Paxan-Marcovov/tg-folder-links-bot.git
cd tg-folder-links-bot
```

### Шаг 2. Заполнить настройки

```bash
cp .env.example .env
nano .env
```

```ini
BOT_TOKEN=1234567890:AAAbbbCCCdddEEEfff   # от @BotFather
API_ID=1234567                            # с my.telegram.org
API_HASH=0123456789abcdef0123456789abcdef # с my.telegram.org
ADMIN_IDS=123456789                       # ваш ID от @userinfobot
ALLOWED_USERS=                            # пусто = бот для всех
```

### Шаг 3. Запустить

<details open>
<summary><b>🐳 Вариант А — Docker (рекомендуется)</b></summary>

```bash
docker compose up -d --build
docker compose logs -f        # посмотреть, что бот запустился (выход — Ctrl+C)
```
Бот сам перезапускается при сбоях и после перезагрузки сервера. Сессия аккаунта хранится в папке `data/`.
</details>

<details>
<summary><b>🐍 Вариант Б — без Docker (Python 3.10+)</b></summary>

```bash
python3 -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt
python bot.py
```
Чтобы бот работал постоянно на Linux, можно сделать службу systemd:

```ini
# /etc/systemd/system/folder-bot.service
[Unit]
Description=TG Folder Links Bot
After=network-online.target

[Service]
WorkingDirectory=/opt/tg-folder-links-bot
ExecStart=/opt/tg-folder-links-bot/venv/bin/python bot.py
Restart=always

[Install]
WantedBy=multi-user.target
```
```bash
sudo systemctl enable --now folder-bot
```
</details>

### Шаг 4. Подключить аккаунт (один раз)

1. Откройте своего бота в Telegram и напишите **`/login`**.
2. Бот пришлёт **QR-код**.
3. На телефоне, где открыт сервисный аккаунт: **Настройки → Устройства → Подключить устройство** → наведите камеру на код.
4. Если на аккаунте включён облачный пароль — бот попросит его. Сообщение с паролем бот сразу удалит из чата.
5. Готово — бот напишет «✅ Готово!». Проверить можно командой **`/status`**.

> [!TIP]
> QR-код обновляется каждые ~30 секунд — если не успели, просто сканируйте новый.

## 💬 Как пользоваться

Просто пришлите боту ссылку на папку (или несколько ссылок — каждую с новой строки):

```
https://t.me/addlist/AbCdEf123
```

Бот ответит списком чатов и тремя файлами. Ссылки находятся и внутри текста, и в подписях к фото,
и в «спрятанных» ссылках (когда ссылка вшита в слово).

### Команды

| Команда | Кто | Что делает |
|---|---|---|
| `/start`, `/help` | все | инструкция |
| `/login` | админ | подключить аккаунт по QR-коду |
| `/status` | админ | какой аккаунт подключён |
| `/logout` | админ | выйти из аккаунта и удалить сессию |

## 🔐 Безопасность

> [!IMPORTANT]
> Файл `data/account.session` — это **вход в аккаунт**. Никому его не передавайте и не выкладывайте.
> Файлы `.env` и `data/` уже добавлены в `.gitignore`, чтобы случайно не попасть в git.

- В коде нет ничьих ключей и токенов — всё берётся из вашего `.env`.
- Бот не отправляет данные никуда, кроме серверов Telegram. Нет аналитики и «облака» разработчика.
- Аккаунт только читает состав папок: не вступает в чаты и ничего не пишет.
- Сессию видно в Telegram: *Настройки → Устройства* («TG Folder Links Bot») — оттуда её можно завершить в любой момент.
- Используйте отдельный аккаунт: если кто-то будет слать боту тысячи ссылок, Telegram может временно ограничить
  именно этот аккаунт, а не ваш основной.

## ❓ Частые вопросы

<details>
<summary><b>Почему у некоторых чатов нет ссылки?</b></summary>

Это приватные группы/каналы — у них нет публичного @юзернейма. Попасть в них можно только через саму папку
или пригласительную ссылку от их админа.
</details>

<details>
<summary><b>«Ссылка устарела или папку удалили»</b></summary>

Владелец папки удалил её или отозвал ссылку, либо в ссылке опечатка. Нужна ссылка вида `https://t.me/addlist/XXXX`.
</details>

<details>
<summary><b>«Telegram просит подождать N с»</b></summary>

Слишком много запросов подряд. Короткие паузы (до 5 минут) бот выжидает сам, о длинных — сообщает.
Ограничение снимается само.
</details>

<details>
<summary><b>Бот пишет «не подключён к аккаунту Telegram»</b></summary>

Админ ещё не выполнил `/login` (или сделал `/logout`). Напишите боту `/login` с аккаунта, чей ID указан в `ADMIN_IDS`.
</details>

<details>
<summary><b>Как сделать бота только для себя / своей команды?</b></summary>

Впишите ID через запятую в `ALLOWED_USERS=` в `.env` и перезапустите бота (`docker compose restart`).
Админы из `ADMIN_IDS` имеют доступ всегда.
</details>

<details>
<summary><b>Как обновить бота?</b></summary>

```bash
git pull
docker compose up -d --build
```
Сессия аккаунта в `data/` сохранится — входить заново не нужно.
</details>

## 🧪 Тесты

```bash
pip install -r requirements.txt
python tests/test_offline.py
```
42 проверки без сети и без аккаунтов: подставной Telegram «играет» пользователей и аккаунт — вход по QR и с паролем,
выход, разбор ссылок, большие папки, ошибки, ограничения Telegram, доступ, одновременные запросы.

## 📁 Файлы

| Файл | Что внутри |
|---|---|
| `bot.py` | весь бот: команды, вход по QR, чтение папок, файлы |
| `.env.example` | пример настроек |
| `Dockerfile`, `docker-compose.yml` | запуск в Docker |
| `tests/test_offline.py` | тесты |

## ⚠️ Отказ от ответственности

Проект неофициальный и не связан с Telegram. Используется пользовательский API Telegram через библиотеку Telethon.
Соблюдайте [правила Telegram](https://telegram.org/tos) и не используйте собранные ссылки для спама.

## 📄 Лицензия

[MIT](LICENSE) — можно свободно использовать, менять и распространять.
