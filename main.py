import asyncio
import logging
import os
import re
from typing import Any

import aiohttp
from aiogram import Bot, Dispatcher
from aiogram.filters import Command
from aiogram.types import Message

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
SELLERIST_API_KEY = os.getenv("SELLERIST_API_KEY", "").strip()
SELLERIST_URL = "https://sellerist.ru/v1/market/lots/search"

logging.basicConfig(level=logging.INFO)
dp = Dispatcher()

ACCOUNT_WORDS = (
    "аккаунт", "акк", "account", "аккаунта", "аккаунтом",
    "steam account", "social club account", "учётная запись",
)
MARKETPLACES = {"ggsel", "plati", "funpay", "playerok", "starvell"}


def is_account_offer(title: str) -> bool:
    value = (title or "").lower()
    return any(word in value for word in ACCOUNT_WORDS)


def format_price(value: Any) -> str:
    try:
        return f"{float(value):,.0f} ₽".replace(",", " ")
    except (TypeError, ValueError):
        return "цена не указана"


async def sellerist_search(query: str, limit: int = 10) -> tuple[list[dict], str | None]:
    params = {"q": query, "mp": ",".join(sorted(MARKETPLACES)), "limit": str(limit)}
    headers = {"Accept": "application/json"}
    if SELLERIST_API_KEY:
        headers["Authorization"] = f"Bearer {SELLERIST_API_KEY}"

    timeout = aiohttp.ClientTimeout(total=20)
    try:
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.get(SELLERIST_URL, params=params, headers=headers) as response:
                if response.status == 429:
                    return [], "Sellerist временно ограничил частоту запросов. Попробуй немного позже."
                if response.status in (401, 403):
                    return [], "Sellerist отклонил доступ. Проверь API-ключ или доступность тарифа."
                if response.status >= 400:
                    return [], f"Sellerist вернул ошибку HTTP {response.status}."
                payload = await response.json(content_type=None)
    except asyncio.TimeoutError:
        return [], "Sellerist не ответил вовремя. Попробуй ещё раз."
    except aiohttp.ClientError:
        return [], "Не удалось связаться с Sellerist. Проверь соединение и попробуй позже."
    except ValueError:
        return [], "Sellerist вернул ответ, который не удалось прочитать."

    # API обычно возвращает список в data; предусмотрены и распространённые варианты.
    items = payload.get("data", []) if isinstance(payload, dict) else []
    if isinstance(items, dict):
        items = items.get("items", items.get("lots", []))
    if not isinstance(items, list):
        items = []

    results = []
    for item in items:
        if not isinstance(item, dict):
            continue
        title = str(item.get("title") or "Без названия")
        if is_account_offer(title):
            continue
        url = item.get("url")
        if not url or not str(url).startswith(("https://", "http://")):
            continue
        results.append(item)

    return results, None


@dp.message(Command("start"))
async def start(message: Message):
    await message.answer(
        "Привет! Я MarketplaceSpread — помощник для поиска игровых товаров и сравнения цен.\n\n"
        "Напиши /search название товара, например:\n"
        "/search GTA 5 key\n\n"
        "Игровые аккаунты бот старается исключать из результатов."
    )


@dp.message(Command("help"))
async def help_command(message: Message):
    await message.answer(
        "Команды:\n"
        "/search запрос — поиск предложений на площадках\n"
        "/calc цена_покупки цена_продажи комиссия_процентов — расчёт прибыли\n"
        "/about — информация о проекте"
    )


@dp.message(Command("about"))
async def about(message: Message):
    await message.answer(
        "MarketplaceSpread — стартовый MVP для сравнения игровых товаров.\n"
        "Источником поисковых данных служит Sellerist API. Доступность и полнота объявлений "
        "зависят от источника и его тарифа. Партнёрские договоры и гарантированные выплаты "
        "пока не подключены. Данные о надёжности продавцов не являются гарантией сделки."
    )


@dp.message(Command("search"))
async def search(message: Message):
    query = (message.text or "").partition(" ")[2].strip()
    if not query:
        await message.answer("Напиши запрос после команды. Например: /search GTA 5 key")
        return

    await message.answer("Ищу предложения на доступных площадках…")
    items, error = await sellerist_search(query, limit=10)
    if error:
        await message.answer(error)
        return
    if not items:
        await message.answer(
            "Подходящих предложений не найдено. Возможно, запрос слишком узкий "
            "или в выдаче были объявления с аккаунтами."
        )
        return

    items.sort(key=lambda x: float(x.get("price_rub") or 10**18))
    lines = [f"Найдено предложений: {len(items)}"]
    for item in items[:10]:
        title = str(item.get("title") or "Без названия")
        mp = str(item.get("mp") or "площадка").upper()
        price = format_price(item.get("price_rub"))
        seller = str(item.get("seller") or "не указан")
        url = str(item.get("url"))
        sales_note = ""
        if item.get("is_estimate") is True:
            method = item.get("estimate_method") or "метод не указан"
            sales_note = f"\nСтатистика продаж: оценочная ({method})"
        elif item.get("sold_7d") is not None:
            sales_note = f"\nПродаж за 7 дней: {item.get('sold_7d')}"
        lines.append(
            f"\n{mp} · {price}\n{title[:180]}\nПродавец: {seller[:70]}"
            f"{sales_note}\n{url}"
        )

    await message.answer("\n".join(lines), disable_web_page_preview=True)


@dp.message(Command("calc"))
async def calc(message: Message):
    parts = (message.text or "").split()
    if len(parts) != 4:
        await message.answer(
            "Формат: /calc цена_покупки цена_продажи комиссия_процентов\n"
            "Пример: /calc 500 700 5"
        )
        return
    try:
        buy, sell, fee_pct = map(float, parts[1:])
        if buy < 0 or sell < 0 or not 0 <= fee_pct <= 100:
            raise ValueError
    except ValueError:
        await message.answer("Укажи корректные положительные числа и комиссию от 0 до 100.")
        return
    fee = sell * fee_pct / 100
    profit = sell - buy - fee
    roi = (profit / buy * 100) if buy else 0
    await message.answer(
        f"Цена покупки: {buy:.2f} ₽\nЦена продажи: {sell:.2f} ₽\n"
        f"Комиссия: {fee:.2f} ₽\nПрибыль: {profit:.2f} ₽\nROI: {roi:.2f}%"
    )


async def main():
    if not BOT_TOKEN:
        raise RuntimeError("Не задан BOT_TOKEN. Добавь токен Telegram-бота в переменные окружения.")
    bot = Bot(token=BOT_TOKEN)
    try:
        await dp.start_polling(bot)
    finally:
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
