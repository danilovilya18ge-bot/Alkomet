import asyncio
import sqlite3
from datetime import datetime, timedelta

from aiogram import Bot, Dispatcher, F
from aiogram.enums import ParseMode
from aiogram.filters import CommandStart
from aiogram.types import Message, ReplyKeyboardMarkup, KeyboardButton
from aiogram.client.default import DefaultBotProperties


TOKEN = "8647044398:AAGCVgzzmKEr38no4FVc6TM3ElpRQR0rvp0"

bot = Bot(
    token=TOKEN,
    default=DefaultBotProperties(parse_mode=ParseMode.HTML)
)

dp = Dispatcher()


# ========================= DB =========================
conn = sqlite3.connect("alco.db")
cur = conn.cursor()

cur.execute("""
CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY,
    weight REAL,
    state TEXT,
    session_id INTEGER
)
""")

cur.execute("""
CREATE TABLE IF NOT EXISTS sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    start_time TEXT,
    end_time TEXT
)
""")

cur.execute("""
CREATE TABLE IF NOT EXISTS drinks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id INTEGER,
    volume REAL,
    abv REAL,
    grams REAL,
    time TEXT
)
""")

conn.commit()


# ========================= KEYBOARDS =========================

main_menu = ReplyKeyboardMarkup(
    keyboard=[
        [KeyboardButton(text="🍷 Начать сессию")],
        [
            KeyboardButton(text="👤 Профиль"),
            KeyboardButton(text="⚖️ Изменить вес")
        ]
    ],
    resize_keyboard=True
)

session_menu = ReplyKeyboardMarkup(
    keyboard=[
        [
            KeyboardButton(text="🍺 Пиво"),
            KeyboardButton(text="🍷 Вино")
        ],
        [
            KeyboardButton(text="🥃 Шот"),
            KeyboardButton(text="➕ Свой напиток")
        ],
        [
            KeyboardButton(text="🚗 За руль"),
            KeyboardButton(text="📊 Состояние")
        ],
        [
            KeyboardButton(text="🛑 Завершить")
        ]
    ],
    resize_keyboard=True
)


DRINKS = {
    "🍺 Пиво": (500, 5),
    "🍷 Вино": (150, 12),
    "🥃 Шот": (50, 40)
}


# ========================= HELPERS =========================

def alc(v, a):
    return v * (a / 100) * 0.789


def get_user(uid):
    cur.execute("SELECT * FROM users WHERE user_id=?", (uid,))
    return cur.fetchone()


def create_user(uid):
    cur.execute("""
    INSERT OR IGNORE INTO users VALUES (?, ?, ?, ?)
    """, (uid, None, None, None))
    conn.commit()


def set_state(uid, s):
    cur.execute("UPDATE users SET state=? WHERE user_id=?", (s, uid))
    conn.commit()


def get_state(uid):
    cur.execute("SELECT state FROM users WHERE user_id=?", (uid,))
    return cur.fetchone()[0]


def set_weight(uid, w):
    cur.execute("UPDATE users SET weight=? WHERE user_id=?", (w, uid))
    conn.commit()


def get_weight(uid):
    cur.execute("SELECT weight FROM users WHERE user_id=?", (uid,))
    return cur.fetchone()[0]


def get_session(uid):
    cur.execute("SELECT session_id FROM users WHERE user_id=?", (uid,))
    return cur.fetchone()[0]


def start_session(uid):
    now = datetime.now().isoformat()

    cur.execute("""
    INSERT INTO sessions(user_id, start_time, end_time)
    VALUES (?, ?, NULL)
    """, (uid, now))

    sid = cur.lastrowid

    cur.execute("UPDATE users SET session_id=? WHERE user_id=?", (sid, uid))
    conn.commit()

    return sid


def end_session(uid):
    cur.execute("SELECT session_id FROM users WHERE user_id=?", (uid,))
    sid = cur.fetchone()[0]

    cur.execute("""
    UPDATE sessions SET end_time=?
    WHERE id=?
    """, (datetime.now().isoformat(), sid))

    conn.commit()
    return sid


def add_drink(sid, v, a):
    grams = alc(v, a)

    cur.execute("""
    INSERT INTO drinks(session_id, volume, abv, grams, time)
    VALUES (?, ?, ?, ?, ?)
    """, (sid, v, a, grams, datetime.now().isoformat()))

    conn.commit()
    return grams


def session_total(sid):
    cur.execute("SELECT COALESCE(SUM(grams),0) FROM drinks WHERE session_id=?", (sid,))
    return cur.fetchone()[0]


def session_count(sid):
    cur.execute("SELECT COUNT(*) FROM drinks WHERE session_id=?", (sid,))
    return cur.fetchone()[0]


def session_start(sid):
    cur.execute("SELECT start_time FROM sessions WHERE id=?", (sid,))
    return datetime.fromisoformat(cur.fetchone()[0])


def calc(total, weight, hours):
    r = 0.68
    beta = 0.15
    return max((total / (weight * r)) - (beta * hours), 0)


# ========================= START =========================

@dp.message(CommandStart())
async def start(m: Message):

    uid = m.from_user.id
    create_user(uid)

    set_state(uid, "weight")

    await m.answer(
        "👋 <b>Добро пожаловать!</b>\n\n"
        "Я — твой помощник по контролю алкоголя.\n\n"
        "📊 Я оцениваю уровень опьянения\n"
        "🚗 подсказываю когда можно за руль\n"
        "⏱ считаю время восстановления\n\n"
        "⚠️ Все расчёты ориентировочные и не заменяют здравый смысл.\n\n"
        "👉 Введи свой вес в килограммах:"
    )


# ========================= MAIN =========================

@dp.message(F.text == "🍷 Начать сессию")
async def start_s(m: Message):

    uid = m.from_user.id
    start_session(uid)

    await m.answer(
        "🍷 <b>Сессия начата</b>\n\n"
        "Я начал отслеживать употребление алкоголя.\n"
        "Добавляй напитки — я буду считать состояние.",
        reply_markup=session_menu
    )


@dp.message(F.text == "👤 Профиль")
async def profile(m: Message):

    u = get_user(m.from_user.id)

    await m.answer(
        "👤 <b>Профиль</b>\n\n"
        f"⚖️ Вес: <b>{u[1]} кг</b>"
    )


@dp.message(F.text == "⚖️ Изменить вес")
async def change_weight(m: Message):

    uid = m.from_user.id
    set_state(uid, "weight")

    await m.answer("⚖️ Введи новый вес (кг):")


# ========================= DRINKS =========================

@dp.message(F.text.in_(DRINKS.keys()))
async def drink(m: Message):

    uid = m.from_user.id
    sid = get_session(uid)

    if not sid:
        await m.answer("❌ Сначала начни сессию")
        return

    v, a = DRINKS[m.text]
    grams = add_drink(sid, v, a)

    total = session_total(sid)
    count = session_count(sid)

    weight = get_weight(uid)
    start = session_start(sid)

    hours = (datetime.now() - start).total_seconds() / 3600

    bac = calc(total, weight, hours)

    await m.answer(
        f"🍷 <b>{m.text}</b>\n\n"
        f"➕ Добавлено: <b>{round(grams,1)} г чистого спирта</b>\n"
        f"📊 Всего напитков: <b>{count}</b>\n"
        f"📦 Всего спирта: <b>{round(total,1)} г</b>\n\n"
        f"🧠 Текущий уровень: <b>{round(bac,2)}‰</b>"
    )


# ========================= CUSTOM DRINK =========================

@dp.message(F.text == "➕ Свой напиток")
async def custom(m: Message):

    set_state(m.from_user.id, "custom")

    await m.answer(
        "➕ <b>Свой напиток</b>\n\n"
        "Введите в формате:\n"
        "<b>объём(мл) крепость(%)</b>\n\n"
        "Пример: 500 5"
    )


# ========================= DRIVE =========================

@dp.message(F.text == "🚗 За руль")
async def drive(m: Message):

    uid = m.from_user.id
    sid = get_session(uid)

    total = session_total(sid)
    weight = get_weight(uid)
    start = session_start(sid)

    hours = (datetime.now() - start).total_seconds() / 3600

    bac = calc(total, weight, hours)

    hours_left = bac / 0.15
    ready = datetime.now() + timedelta(hours=hours_left)

    await m.answer(
        "🚗 <b>Расчёт готовности к вождению</b>\n\n"
        f"⏳ Время до полного выведения: <b>{round(hours_left,1)} часов</b>\n"
        f"🕒 Можно сесть за руль примерно в: <b>{ready.strftime('%H:%M %d.%m')}</b>"
    )


# ========================= STATE =========================

@dp.message(F.text == "📊 Состояние")
async def state(m: Message):

    uid = m.from_user.id
    sid = get_session(uid)

    total = session_total(sid)
    weight = get_weight(uid)
    start = session_start(sid)

    hours = (datetime.now() - start).total_seconds() / 3600

    bac = calc(total, weight, hours)

    if bac < 0.3:
        mood = "🟢 Вы в нормальном состоянии"
        advice = "Можно продолжать спокойно."
    elif bac < 0.8:
        mood = "🟡 Лёгкое опьянение"
        advice = "Лучше не ускоряться."
    elif bac < 1.5:
        mood = "🟠 Сильное опьянение"
        advice = "Рекомендуется остановиться."
    else:
        mood = "🔴 Опасный уровень"
        advice = "Полная остановка употребления!"

    await m.answer(
        "📊 <b>Текущее состояние</b>\n\n"
        f"🧠 BAC: <b>{round(bac,2)}‰</b>\n"
        f"{mood}\n\n"
        f"💬 Рекомендация: {advice}"
    )


# ========================= END SESSION =========================

@dp.message(F.text == "🛑 Завершить")
async def end_s(m: Message):

    uid = m.from_user.id
    sid = end_session(uid)

    total = session_total(sid)
    count = session_count(sid)

    weight = get_weight(uid)
    start = session_start(sid)

    hours = (datetime.now() - start).total_seconds() / 3600

    bac = calc(total, weight, hours)

    hours_left = bac / 0.15
    ready = datetime.now() + timedelta(hours=hours_left)

    await m.answer(
        "🛑 <b>Сессия завершена</b>\n\n"
        "📊 <b>Итоги употребления</b>\n"
        f"🍷 Напитков: <b>{count}</b>\n"
        f"🍺 Общее количество спирта: <b>{round(total,1)} г</b>\n\n"
        "🧠 <b>Финальное состояние</b>\n"
        f"Уровень алкоголя: <b>{round(bac,2)}‰</b>\n\n"
        "🚗 <b>Когда можно за руль</b>\n"
        f"⏳ Через: <b>{round(hours_left,1)} часов</b>\n"
        f"🕒 Примерно: <b>{ready.strftime('%H:%M %d.%m')}</b>",
        reply_markup=main_menu
    )


# ========================= STATE HANDLER =========================

@dp.message()
async def state_handler(m: Message):

    uid = m.from_user.id
    create_user(uid)

    state = get_state(uid)

    if state == "weight":
        try:
            set_weight(uid, float(m.text))
            set_state(uid, None)
            await m.answer("✅ Вес сохранён", reply_markup=main_menu)
        except:
            await m.answer("Введите число")
        return

    if state == "custom":
        try:
            v, a = map(float, m.text.split())

            sid = get_session(uid)
            grams = add_drink(sid, v, a)

            set_state(uid, None)

            await m.answer(f"➕ Добавлено {round(grams,1)} г спирта")
        except:
            await m.answer("Формат: 500 5")
        return


# ========================= RUN =========================

async def main():
    print("BOT RUNNING")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())