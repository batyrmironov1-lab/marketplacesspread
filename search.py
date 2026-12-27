from html import escape

def format_offers(offers, meta):
    if not offers:
        return "Подходящих объявлений не найдено. Попробуй изменить запрос."
    tier = escape(str(meta.get("tier", "неизвестен")))
    as_of = escape(str(meta.get("data_as_of", "не указано")))
    lines = [f"<b>Найдено предложений:</b> {len(offers)}", f"<i>Тариф источника: {tier}; данные на: {as_of}</i>", ""]
    for i, offer in enumerate(offers, 1):
        price = f"{offer['price_rub']:.2f} ₽" if offer["price_rub"] is not None else "цена не указана"
        mp = escape(offer["marketplace"].upper())
        title = escape(offer["title"])
        url = escape(offer["url"], quote=True)
        seller = f"\nПродавец: {escape(str(offer['seller']))}" if offer.get("seller") else ""
        sales = ""
        if offer.get("sold_all_time") is not None:
            sales = f"\nПродаж всего: {offer['sold_all_time']}"
        if offer.get("sold_7d") is not None:
            sales += f"; за 7 дней: {offer['sold_7d']}"
        estimate = "\n⚠️ Статистика продаж оценочная" if offer.get("is_estimate") else ""
        lines.append(f"<b>{i}. {title}</b>\nПлощадка: {mp}\nЦена: <b>{price}</b>{seller}{sales}{estimate}\n<a href=\"{url}\">Открыть объявление</a>")
    if meta.get("truncated") or meta.get("index_partial"):
        lines.append("\n<i>Внимание: выдача может быть неполной или ограниченной тарифом/индексом.</i>")
    lines.append("\nПроверяй версию, регион, тип товара и условия перед покупкой. Цена может измениться.")
    return "\n\n".join(lines)
