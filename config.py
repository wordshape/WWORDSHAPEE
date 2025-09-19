from dataclasses import dataclass
import os
from dotenv import load_dotenv

load_dotenv()

@dataclass
class Settings:
    bot_token: str = os.getenv("BOT_TOKEN", "")
    bot_username: str = os.getenv("BOT_USERNAME", "WordShapeBot")
    owner_id: int = int(os.getenv("OWNER_ID", "6480725029"))
    admin_group_id: int = int(os.getenv("ADMIN_GROUP_ID", "-1002944826921"))
    channel_link: str = os.getenv("CHANNEL_LINK", "https://t.me/ThePixelBots")

SETTINGS = Settings()
if not SETTINGS.bot_token:
    raise RuntimeError("BOT_TOKEN не указан. Заполните .env")