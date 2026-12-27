import re
from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message
from sources.sellerist import SelleristClient, SelleristError
from services.search import format_offers
from services.pricing import calculate_roi

router = Router()
client = SelleristClient()

@router.message(Command("start"))
async def start(message: Message):
    await message.answer(
        "Привет! Я MarketplaceSpread — поиск игровых товаров по доступным публичным объявлениям.\n\n"
        "Просто отправь название товара, например: <b>GTA 5 key</b>.\n"
        "Команды: /help, /about, /calc"
    )

@router.message(Command("help"))
async def help_cmd(message: Message):
    await message.answer(
        "Поиск: отправь запрос, например <code>GTA 5 key</code>.\n"
        "Можно ограничить площадки: <code>GTA 5 key mp:ggsel,plati</code>.\n"
        "Калькулятор: <code>/calc 500 750</code> — закупка и цена продажи в рублях."
    )

@router.message(Command("about"))
async def about(message: Message):
    await message.answer(
        "<b>MarketplaceSpread — MVP</b>\n"
        "Сейчас подключён Sellerist API для поиска индексируемых публичных лотов.\n"
        "Это не полный каталог рынка и не гарантия наличия каждого объявления. "
        "Партнёрские контракты и доход пока не заявляются. "
        "Часть статистики продаж у источника может быть оценочной."
    )

@router.message(Command("calc"))
async def calc(message: Message):
    parts = message.text.split()
    if len(parts) != 3:
        await message.answer("Формат: <code>/calc цена_закупки цена_продажи</code>\nНапример: <code>/calc 500 750</code>")
        return
    try:
        buy, sell = map(float, parts[1:])
        result = calculate_roi(buy, sell)
        await message.answer(
            f"Закупка: {buy:.2f} ₽\nПродажа: {sell:.2f} ₽\n"
            f"Прибыль до комиссий: {result['profit']:.2f} ₽\nROI: {result['roi']:.1f}%"
        )
    except ValueError:
        await message.answer("Нужно указать два числа. Например: /calc 500 750")

@router.message()
async def search(message: Message):
    query = (message.text or "").strip()
    if not query or query.startswith("/"):
        return
    mp_match = re.search(r"\bmp:([a-z,]+)", query, re.I)
    marketplaces = mp_match.group(1).lower().split(",") if mp_match else None
    if mp_match:
        query = (query[:mp_match.start()] + query[mp_match.end():]).strip()
    if len(query) < 2:
        await message.answer("Напиши название товара для поиска.")
        return
    await message.answer("Ищу доступные объявления…")
    try:
        offers, meta = await client.search_lots(query, marketplaces=marketplaces, limit=10)
        text = format_offers(offers, meta)
        await message.answer(text, disable_web_page_preview=True)
    except SelleristError as e:
        await message.answer(f"Не удалось получить данные Sellerist: {e}")
    except Exception:
        await message.answer("Произошла ошибка при поиске. Попробуй ещё раз позже.")
