from zoneinfo import ZoneInfo
from datetime import datetime, timedelta
from texts import STOPWORDS
import os
import json
import re

MSK = ZoneInfo("Europe/Moscow")

def now_utc():
    return datetime.utcnow().replace(tzinfo=ZoneInfo("UTC"))

def msk_now():
    return datetime.now(tz=MSK)

def time_left_for_limit(created_times:list[datetime], limit:int):
    if len(created_times) < limit:
        return 0
    oldest = min(created_times)
    delta = (oldest + timedelta(hours=24) - now_utc()).total_seconds()
    return max(0, int(delta))

def ensure_dirs():
    for p in ("data/logs","data/outputs","assets/shapes/png","assets/shapes/svg","assets/fonts","data/tmp", "assets/colors"):
        os.makedirs(p, exist_ok=True)

def pick_font_path(font_id=None):
    # If custom font is selected
    if font_id:
        from database import get_custom_font
        font = None
        try:
            font =  asyncio_run_sync(get_custom_font(font_id))  # fallback helper if called outside async
        except Exception:
            # Try calling normally (in most cases pick_font_path is called from async context)
            try:
                from database import get_custom_font as _get
                import asyncio
                font = asyncio.get_event_loop().run_until_complete(_get(font_id))
            except Exception:
                font = None

        if font and os.path.exists(font['path']):
            return font['path']

    # Try system fonts (Windows typical)
    candidates = [
        r"C:\Windows\Fonts\arial.ttf",
        r"C:\Windows\Fonts\segoeui.ttf",
        r"C:\Windows\Fonts\calibri.ttf",
        r"C:\Windows\Fonts\tahoma.ttf",
    ]
    for c in candidates:
        if os.path.exists(c):
            return c
    # Try bundled fonts
    for root,dirs,files in os.walk("assets/fonts"):
        for f in files:
            if f.lower().endswith(".ttf") or f.lower().endswith(".otf"):
                return os.path.join(root,f)
    return None

def asyncio_run_sync(coro):
    """Run coroutine from sync context safely (small helper)."""
    import asyncio
    try:
        loop = asyncio.get_event_loop()
    except RuntimeError:
        loop = None
    if loop and loop.is_running():
        # not ideal, but try to run in new loop
        new_loop = asyncio.new_event_loop()
        try:
            return new_loop.run_until_complete(coro)
        finally:
            new_loop.close()
    else:
        if not loop:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
        return loop.run_until_complete(coro)

def clean_text(t:str)->str:
    bad = [
        "Не включено. Измените настройки экспорта данных для загрузния.",
        "Not included. Change data export settings to download."
    ]
    for b in bad:
        t = t.replace(b," ")
    return t

def save_log(event:str, payload:dict):
    os.makedirs("data/logs", exist_ok=True)
    rec = {"event":event, "ts":msk_now().isoformat(), **payload}
    with open("data/logs/bot.jsonl","a",encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")

def create_progress_bar(progress: float, length: int = 10) -> str:
    filled = min(length, int(progress * length))
    return "🟩" * filled + "⬜" * (length - filled)

def is_valid_hex(color_code):
    # Убираем решетку если есть
    if color_code.startswith('#'):
        color_code = color_code[1:]
    
    # Проверяем что это 3 или 6 hex-символов
    if len(color_code) not in (3, 6):
        return False
    
    # Проверяем что все символы являются hex-цифрами
    return all(c in '0123456789ABCDEFabcdef' for c in color_code)
    pattern = r'^#([A-Fa-f0-9]{6}|[A-Fa-f0-9]{3})$'
    return re.match(pattern, color_code) is not None

def hex_to_rgb(hex_code):
    hex_code = hex_code.lstrip('#')
    return tuple(int(hex_code[i:i+2], 16) for i in (0, 2, 4))

def rgb_to_hex(r, g, b):
    return f"#{r:02x}{g:02x}{b:02x}"

# --- helpers for saving incoming text messages as local files (so bot can treat them same as docs) ---
def save_text_to_tmp(user_id:int, text:str, suffix="txt") -> str:
    ensure_dirs()
    safe_name = f"{user_id}_{int(msk_now().timestamp())}.{suffix}"
    path = os.path.join("data","tmp", safe_name)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    return path

def save_palette_to_file(user_id: int, palette_name: str, colors: list) -> str:
    """Сохраняет палитру в файл и возвращает путь к файлу"""
    ensure_dirs()
    safe_name = f"{user_id}_{palette_name}_{int(msk_now().timestamp())}.json"
    path = os.path.join("assets", "colors", safe_name)
    
    # Убедимся, что colors имеет правильный формат
    palette_data = {
        "name": palette_name,
        "colors": colors,  # Должен быть список кортежей (name, r, g, b)
        "created_at": msk_now().isoformat()
    }
    
    with open(path, "w", encoding="utf-8") as f:
        json.dump(palette_data, f, ensure_ascii=False, indent=2)
    
    return path

def load_palette_from_file(file_path: str) -> dict:
    """Загружает палитру из файла"""
    if os.path.exists(file_path):
        with open(file_path, "r", encoding="utf-8") as f:
            return json.load(f)
    return None

def get_user_palettes(user_id: int) -> list:
    """Возвращает список палитр пользователя"""
    palettes = []
    colors_dir = os.path.join("assets", "colors")
    
    if not os.path.exists(colors_dir):
        return palettes
    
    for filename in os.listdir(colors_dir):
        if filename.startswith(f"{user_id}_"):
            file_path = os.path.join(colors_dir, filename)
            palette_data = load_palette_from_file(file_path)
            if palette_data:
                palette_data["file_path"] = file_path
                palette_data["filename"] = filename
                palettes.append(palette_data)
    
    return palettes

def delete_palette_file(file_path: str) -> bool:
    """Удаляет файл палитры"""
    try:
        if os.path.exists(file_path):
            os.remove(file_path)
            return True
    except:
        pass
    return False