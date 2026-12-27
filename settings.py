import os
from dataclasses import dataclass
from dotenv import load_dotenv
load_dotenv()

@dataclass(frozen=True)
class Settings:
    bot_token: str = os.getenv("BOT_TOKEN", "")
    sellerist_api_key: str = os.getenv("SELLERIST_API_KEY", "").strip()
    sellerist_cache_ttl: int = int(os.getenv("SELLERIST_CACHE_TTL", "300"))
    sellerist_base_url: str = "https://sellerist.ru"

settings = Settings()
