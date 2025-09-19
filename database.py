import aiosqlite
import os
from datetime import datetime, timezone

DB_PATH = os.path.join("data", "wordshape.db")

SCHEMA = """
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY,
  username TEXT,
  first_name TEXT,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  referrer_id INTEGER,
  bonus_credits INTEGER DEFAULT 0,
  unlimited INTEGER DEFAULT 0,
  vector_export INTEGER DEFAULT 0,
  custom_palette INTEGER DEFAULT 0,
  fonts_pack INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS generations (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  shape TEXT,
  palette TEXT,
  width INTEGER,
  height INTEGER,
  file_png TEXT,
  file_svg TEXT,
  words_count INTEGER
);
CREATE TABLE IF NOT EXISTS purchases (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL,
  feature TEXT NOT NULL,
  stars INTEGER NOT NULL,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  tg_charge_id TEXT,
  provider_charge_id TEXT
);
CREATE TABLE IF NOT EXISTS file_queue (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL,
  file_id TEXT NOT NULL,
  file_name TEXT,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS custom_palettes (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL,
  name TEXT NOT NULL,
  file_path TEXT NOT NULL,  -- НОВЫЙ СТОЛБЕЦ
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS custom_fonts (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL,
  name TEXT NOT NULL,
  path TEXT NOT NULL,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
"""

async def init_db():
    os.makedirs("data", exist_ok=True)
    async with aiosqlite.connect(DB_PATH) as db:
        await db.executescript(SCHEMA)
        await db.commit()

async def add_user(user_id:int, username:str, first_name:str, referrer_id:int|None):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""INSERT OR IGNORE INTO users(id,username,first_name,referrer_id) 
                            VALUES(?,?,?,?)""", (user_id, username, first_name, referrer_id))
        await db.commit()

async def get_user(user_id:int):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM users WHERE id=?", (user_id,))
        return await cur.fetchone()

async def get_all_users():
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM users ORDER BY created_at DESC")
        return await cur.fetchall()

async def inc_bonus(user_id:int, delta:int):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE users SET bonus_credits=COALESCE(bonus_credits,0)+? WHERE id=?", (delta, user_id))
        await db.commit()

async def set_flag(user_id:int, field:str, value:int):
    assert field in ("unlimited","vector_export","custom_palette","fonts_pack")
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(f"UPDATE users SET {field}=? WHERE id=?", (value, user_id))
        await db.commit()

async def add_generation(user_id:int, shape:str, palette:str, width:int, height:int, file_png:str, file_svg:str|None, words_count:int):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""INSERT INTO generations(user_id,shape,palette,width,height,file_png,file_svg,words_count)
                            VALUES(?,?,?,?,?,?,?,?)""",
                         (user_id,shape,palette,width,height,file_png,file_svg,words_count))
        await db.commit()

async def get_recent_generations_count(user_id:int, since_utc:datetime):
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("SELECT COUNT(*) FROM generations WHERE user_id=? AND datetime(created_at) >= datetime(?)",
                               (user_id, since_utc.isoformat()))
        row = await cur.fetchone()
        return row[0] if row else 0

async def list_gallery(user_id:int, limit:int=10, file_type:str="all"):
    async with aiosqlite.connect(DB_PATH) as db:
        if file_type == "png":
            cur = await db.execute("SELECT file_png, created_at FROM generations WHERE user_id=? AND file_png IS NOT NULL ORDER BY id DESC LIMIT ?", (user_id, limit))
        elif file_type == "svg":
            cur = await db.execute("SELECT file_svg, created_at FROM generations WHERE user_id=? AND file_svg IS NOT NULL ORDER BY id DESC LIMIT ?", (user_id, limit))
        else:
            cur = await db.execute("SELECT file_png, created_at FROM generations WHERE user_id=? ORDER BY id DESC LIMIT ?", (user_id, limit))
        return await cur.fetchall()

async def log_purchase(user_id:int, feature:str, stars:int, tg_charge_id:str, provider_charge_id:str|None):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""INSERT INTO purchases(user_id,feature,stars,tg_charge_id,provider_charge_id) 
                            VALUES(?,?,?,?,?)""",
                         (user_id, feature, stars, tg_charge_id, provider_charge_id))
        await db.commit()

async def enqueue_file(user_id:int, file_id:str, file_name:str|None):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("INSERT INTO file_queue(user_id,file_id,file_name) VALUES(?,?,?)",
                         (user_id,file_id,file_name))
        await db.commit()

async def list_files(user_id:int):
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("SELECT id,file_id,file_name FROM file_queue WHERE user_id=?", (user_id,))
        return await cur.fetchall()

async def clear_files(user_id:int):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("DELETE FROM file_queue WHERE user_id=?", (user_id,))
        await db.commit()

async def get_purchased_features(user_id:int):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT feature FROM purchases WHERE user_id=?", (user_id,))
        return await cur.fetchall()

async def add_custom_palette(user_id:int, name:str, colors:list):
    # Теперь палитры сохраняются только в файлы
    from utils import save_palette_to_file
    file_path = save_palette_to_file(user_id, name, colors)
    
    # Сохраняем информацию о файле в базу для отслеживания
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("INSERT INTO custom_palettes(user_id, name, file_path) VALUES(?,?,?)",
                         (user_id, name, file_path))
        await db.commit()

async def get_custom_palettes(user_id:int):
    from utils import get_user_palettes
    palettes = get_user_palettes(user_id)
    
    # Дополняем данные из базы
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM custom_palettes WHERE user_id=?", (user_id,))
        db_palettes = await cur.fetchall()
    
    # Объединяем данные из файлов и базы
    result = []
    for palette in palettes:
        for db_palette in db_palettes:
            if db_palette['file_path'] == palette['file_path']:
                result.append({**dict(db_palette), **palette})
                break
    
    return result

async def get_custom_palette(palette_id:int):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM custom_palettes WHERE id=?", (palette_id,))
        db_palette = await cur.fetchone()
        
        if db_palette:
            from utils import load_palette_from_file
            file_data = load_palette_from_file(db_palette['file_path'])
            if file_data:
                return {**dict(db_palette), **file_data}
    
    return None

async def update_custom_palette_colors(palette_id:int, colors:list):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM custom_palettes WHERE id=?", (palette_id,))
        palette = await cur.fetchone()
        
        if palette:
            from utils import save_palette_to_file, delete_palette_file
            # Удаляем старый файл
            delete_palette_file(palette['file_path'])
            # Создаем новый файл
            new_file_path = save_palette_to_file(palette['user_id'], palette['name'], colors)
            # Обновляем путь в базе
            await db.execute("UPDATE custom_palettes SET file_path=? WHERE id=?", (new_file_path, palette_id))
            await db.commit()

async def add_custom_font(user_id:int, name:str, path:str):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("INSERT INTO custom_fonts(user_id, name, path) VALUES(?,?,?)",
                         (user_id, name, path))
        await db.commit()

async def get_custom_fonts(user_id:int):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM custom_fonts WHERE user_id=?", (user_id,))
        return await cur.fetchall()

async def get_custom_font(font_id:int):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM custom_fonts WHERE id=?", (font_id,))
        return await cur.fetchone()

async def delete_custom_palette(palette_id:int):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM custom_palettes WHERE id=?", (palette_id,))
        palette = await cur.fetchone()
        
        if palette:
            from utils import delete_palette_file
            # Удаляем файл палитры
            delete_palette_file(palette['file_path'])
            # Удаляем запись из базы
            await db.execute("DELETE FROM custom_palettes WHERE id=?", (palette_id,))
            await db.commit()

async def delete_custom_font(font_id:int):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("DELETE FROM custom_fonts WHERE id=?", (font_id,))
        await db.commit()

async def update_custom_palette_name(palette_id:int, new_name:str):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM custom_palettes WHERE id=?", (palette_id,))
        palette = await cur.fetchone()
        
        if palette:
            from utils import load_palette_from_file, save_palette_to_file, delete_palette_file
            # Загружаем данные палитры
            palette_data = load_palette_from_file(palette['file_path'])
            if palette_data:
                # Удаляем старый файл
                delete_palette_file(palette['file_path'])
                # Создаем новый файл с новым именем
                new_file_path = save_palette_to_file(palette['user_id'], new_name, palette_data['colors'])
                # Обновляем запись в базе
                await db.execute("UPDATE custom_palettes SET name=?, file_path=? WHERE id=?", (new_name, new_file_path, palette_id))
                await db.commit()

async def get_custom_palette_sync(palette_id:int):
    import sqlite3
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cur = conn.execute("SELECT * FROM custom_palettes WHERE id=?", (palette_id,))
    db_palette = cur.fetchone()
    
    if db_palette:
        from utils import load_palette_from_file
        file_data = load_palette_from_file(db_palette['file_path'])
        if file_data:
            return {**dict(db_palette), **file_data}
    
    return None

async def update_custom_font_name(font_id:int, new_name:str):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE custom_fonts SET name=? WHERE id=?", (new_name, font_id))
        await db.commit()

async def get_referrals_count(user_id: int) -> int:
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("SELECT COUNT(*) FROM users WHERE referrer_id=?", (user_id,))
        row = await cur.fetchone()
        return row[0] if row else 0
    
async def list_all_generations(user_id:int, file_type:str):
    async with aiosqlite.connect(DB_PATH) as db:
        if file_type.lower() == "png":
            cur = await db.execute("SELECT file_png, created_at FROM generations WHERE user_id=? AND file_png IS NOT NULL ORDER BY id DESC", (user_id,))
        elif file_type.lower() == "svg":
            cur = await db.execute("SELECT file_svg, created_at FROM generations WHERE user_id=? AND file_svg IS NOT NULL ORDER BY id DESC", (user_id,))
        else:
            return []
        return await cur.fetchall()
    
async def get_all_user_files(user_id: int):
    """Получает все файлы пользователя (PNG и SVG)"""
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "SELECT file_png, file_svg FROM generations WHERE user_id=?", 
            (user_id,)
        )
        return await cur.fetchall()

async def delete_all_user_generations(user_id: int):
    """Удаляет все генерации пользователя"""
    async with aiosqlite.connect(DB_PATH) as db:
        # Сначала получаем файлы для удаления
        files = await get_all_user_files(user_id)
        
        # Удаляем записи из базы
        await db.execute("DELETE FROM generations WHERE user_id=?", (user_id,))
        await db.commit()
        
        return files