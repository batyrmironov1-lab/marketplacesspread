import asyncio
import time
from typing import Any
from urllib.parse import urlencode
import aiohttp
from config.settings import settings

ALLOWED_MARKETPLACES = {"ggsel", "plati", "funpay", "playerok", "starvell"}
ACCOUNT_WORDS = (
    "аккаунт", "аккаунты", "account", "accounts", "учетная запись",
    "steam account", "offline account", "оффлайн аккаунт", "аренда аккаунта"
)

class SelleristError(Exception):
    pass

class SelleristClient:
    def __init__(self):
        self._cache = {}
        self._lock = asyncio.Lock()

    async def search_lots(self, query: str, marketplaces=None, limit: int = 10):
        mp = [m for m in (marketplaces or sorted(ALLOWED_MARKETPLACES)) if m in ALLOWED_MARKETPLACES]
        if not mp:
            mp = sorted(ALLOWED_MARKETPLACES)
        limit = max(1, min(int(limit), 10 if not settings.sellerist_api_key else 50))
        key = (query.casefold(), tuple(mp), limit)
        now = time.monotonic()
        cached = self._cache.get(key)
        if cached and now - cached[0] < settings.sellerist_cache_ttl:
            return cached[1], cached[2]

        params = {"q": query, "mp": ",".join(mp), "limit": limit}
        headers = {"Accept": "application/json"}
        if settings.sellerist_api_key:
            headers["Authorization"] = f"Bearer {settings.sellerist_api_key}"
        timeout = aiohttp.ClientTimeout(total=20)
        try:
            async with aiohttp.ClientSession(timeout=timeout, headers=headers) as session:
                async with session.get(
                    f"{settings.sellerist_base_url}/v1/market/lots/search",
                    params=params
                ) as response:
                    if response.status == 429:
                        raise SelleristError("достигнут лимит запросов. Подожди немного и повтори.")
                    if response.status in (401, 403):
                        raise SelleristError("ключ Sellerist не принят или у него нет доступа.")
                    if response.status >= 400:
                        body = (await response.text())[:300]
                        raise SelleristError(f"API ответил кодом {response.status}: {body}")
                    payload = await response.json(content_type=None)
        except asyncio.TimeoutError:
            raise SelleristError("источник не ответил вовремя.")
        except aiohttp.ClientError as e:
            raise SelleristError(f"ошибка соединения: {e.__class__.__name__}")

        data = payload.get("data", [])
        if isinstance(data, dict):
            data = data.get("items", data.get("lots", []))
        offers = [self._normalize(item) for item in data if isinstance(item, dict)]
        offers = [o for o in offers if o and not self._looks_like_account(o["title"])]
        offers.sort(key=lambda o: (o["price_rub"] is None, o["price_rub"] or float("inf")))
        meta = payload.get("meta", {})
        self._cache[key] = (now, offers, meta)
        return offers, meta

    @staticmethod
    def _looks_like_account(title: str) -> bool:
        value = title.casefold()
        return any(word in value for word in ACCOUNT_WORDS)

    @staticmethod
    def _normalize(item: dict[str, Any]):
        title = item.get("title") or ""
        url = item.get("url") or ""
        if not title or not url:
            return None
        try:
            price = float(item["price_rub"]) if item.get("price_rub") is not None else None
        except (TypeError, ValueError):
            price = None
        return {
            "title": str(title),
            "url": str(url),
            "marketplace": str(item.get("mp") or "unknown").lower(),
            "price_rub": price,
            "seller": item.get("seller"),
            "sold_all_time": item.get("sold_all_time"),
            "sold_7d": item.get("sold_7d"),
            "is_estimate": bool(item.get("is_estimate", False)),
            "estimate_method": item.get("estimate_method"),
            "last_seen": item.get("last_seen"),
            "lot_id": item.get("lot_id"),
            "category": item.get("category"),
        }
