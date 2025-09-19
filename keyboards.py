from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from texts import PALETTES, PALETTE_NAMES, SHAPES

def kb_start():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🚀 Приступить", callback_data="start_go")]
    ])

def kb_main(is_owner=False):
    rows = [
        [InlineKeyboardButton(text="🎨 Принт", callback_data="menu_print")],
        [InlineKeyboardButton(text="🧩 Доп. возможности", callback_data="menu_paid")],
        [InlineKeyboardButton(text="🎁 Приобретенные", callback_data="menu_purchased")],
        [InlineKeyboardButton(text="📚 Инструкция", callback_data="menu_help")],
        [InlineKeyboardButton(text="🖼️ Галерея", callback_data="menu_gallery")],
        [InlineKeyboardButton(text="🆘 Поддержка", callback_data="menu_support")],
        [InlineKeyboardButton(text="🤝 Реферальная система", callback_data="menu_ref")]
    ]

    if is_owner:
        rows.append([InlineKeyboardButton(text="🛠️ Управление ботом", callback_data="menu_admin")])

    return InlineKeyboardMarkup(inline_keyboard=rows)

def kb_back(to:str="main"):
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data=f"back_{to}")]])

def kb_support():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="💬 Написать менеджеру", url="https://t.me/ThePixelSupport")],
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="back_main")]
    ])

def kb_palettes(has_custom=False):
    names = ["розовый","синий","черный","желтый","фиолетовый","бирюзовый","оранжевый","красный","зеленый","золотой","коричневый","серый"]
    emojis = {
        "розовый": "🌸", "синий": "🔵", "черный": "⚫", "желтый": "🟡",
        "фиолетовый": "🟣", "бирюзовый": "🟢", "оранжевый": "🟠", "красный": "🔴",
        "зеленый": "🟢", "золотой": "🟡", "коричневый": "🟤", "серый": "⚪"
    }

    rows = []
    for name in names:
        emoji = emojis.get(name, "🎨")
        rows.append([InlineKeyboardButton(text=f"{emoji} {name}", callback_data=f"palette_{name}")])

    if has_custom:
        rows.append([InlineKeyboardButton(text="🎨 Мои палитры", callback_data="palette_custom")])

    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="back_main")])
    return InlineKeyboardMarkup(inline_keyboard=rows)

def kb_custom_palettes(palettes):
    rows = []
    for palette in palettes:
        rows.append([InlineKeyboardButton(text=f"🎨 {palette['name']}", callback_data=f"custom_palette_{palette['id']}")])

    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="back_palette")])
    return InlineKeyboardMarkup(inline_keyboard=rows)

def kb_shapes():
    shapes = {
        "cat": "🐱 Кот",
        "circle": "🔵 Круг",
        "crown": "👑 Корона",
        "heart": "❤️ Сердце",
        "infinity": "♾️ Бесконечность",
        "klever": "🍀 Клевер",
        "music_note": "🎵 Нота",
        "oblako": "☁️ Облако",
        "planet": "🪐 Планета",
        "speech_bubble": "💬 Пузырь",
        "star": "⭐ Звезда",
        "telegram": "✈️ Телеграм"
    }

    rows = []
    for key, name in shapes.items():
        rows.append([InlineKeyboardButton(text=name, callback_data=f"shape_{key}")])

    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="back_palette")])
    return InlineKeyboardMarkup(inline_keyboard=rows)

def kb_fonts(default_font, custom_fonts):
    rows = []
    rows.append([InlineKeyboardButton(text=f"🔡 {default_font} (по умолчанию)", callback_data="select_font_default")])

    for font in custom_fonts:
        rows.append([InlineKeyboardButton(text=f"🔡 {font['name']}", callback_data=f"select_font_{font['id']}")])

    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="back_shape")])
    return InlineKeyboardMarkup(inline_keyboard=rows)

def kb_upload():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📤 Загрузить", callback_data="files_process"),
         InlineKeyboardButton(text="⬅️ Назад", callback_data="back_shape")]
    ])

def kb_palette_method():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🎨 Составить автоматически", callback_data="palette_auto")],
        [InlineKeyboardButton(text="✏️ Составить самостоятельно", callback_data="palette_manual")],
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="menu_purchased")]
    ])

def kb_back_palettes():
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="palette_auto")]])

def kb_auto_palette_type():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🎨 Гармоничные оттенки", callback_data="auto_type_mono")],
        [InlineKeyboardButton(text="🌈 Яркие контрасты", callback_data="auto_type_contrast")],
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="back_palettes")]
    ])

def kb_admin_main():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📊 Список пользователей", callback_data="admin_users")],
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="back_main")]
    ])

def kb_admin_users(users, page=0, per_page=10):
    rows = []
    start_idx = page * per_page
    end_idx = start_idx + per_page

    for user in users[start_idx:end_idx]:
        username = f"@{user['username']}" if user['username'] else "Без username"
        rows.append([InlineKeyboardButton(
            text=f"👤 {user['first_name']} ({username})",
            callback_data=f"admin_user_{user['id']}"
        )])

    nav_buttons = []
    if page > 0:
        nav_buttons.append(InlineKeyboardButton(text="⬅️ Предыдущие", callback_data=f"admin_users_{page-1}"))
    if end_idx < len(users):
        nav_buttons.append(InlineKeyboardButton(text="Следующие ➡️", callback_data=f"admin_users_{page+1}"))

    if nav_buttons:
        rows.append(nav_buttons)

    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="menu_admin")])
    return InlineKeyboardMarkup(inline_keyboard=rows)

def kb_admin_user_features(user_id, user_data):
    # Features: key and human name
    features = [
        ("unlimited", "🔓 Безлимит"),
        ("vector_export", "📄 SVG-экспорт"),
        ("custom_palette", "🎨 Своя палитра"),
        ("fonts_pack", "🔡 Свой шрифт")
    ]

    rows = []
    for feature_key, feature_name in features:
        # Безопасное получение значения (по умолчанию 0)
        status = "✅" if user_data.get(feature_key, 0) == 1 else "❌"
        rows.append([InlineKeyboardButton(
            text=f"{status} {feature_name}",
            callback_data=f"admin_toggle_{user_id}_{feature_key}"  # Здесь важно использовать feature_key
        )])

    # Check if all features are enabled
    all_features = all(user_data.get(k, 0) == 1 for k, _ in features)
    status_all = "✅" if all_features else "❌"
    rows.append([InlineKeyboardButton(
        text=f"{status_all} Все включено",
        callback_data=f"admin_toggle_{user_id}_bundle"
    )])

    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="admin_users_0")])

    return InlineKeyboardMarkup(inline_keyboard=rows)

def kb_palette_management(palette_id):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="👀 Просмотр цветов", callback_data=f"view_palette_{palette_id}")],
        [InlineKeyboardButton(text="✏️ Изменить название", callback_data=f"rename_palette_{palette_id}")],
        [InlineKeyboardButton(text="🗑️ Удалить палитру", callback_data=f"delete_palette_{palette_id}")],
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="manage_palettes")]
    ])

def kb_palette_colors(palette_id, colors):
    rows = []
    for i, (name, r, g, b) in enumerate(colors):
        rows.append([InlineKeyboardButton(
            text=f"🎨 {name} (#{r:02x}{g:02x}{b:02x})",
            callback_data=f"edit_color_{palette_id}_{i}"
        )])

    rows.append([InlineKeyboardButton(text="✏️ Изменить название палитры", callback_data=f"rename_palette_{palette_id}")])
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data=f"edit_palette_{palette_id}")])
    return InlineKeyboardMarkup(inline_keyboard=rows)

def kb_manage_palettes():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🎨 Мои палитры", callback_data="view_my_palettes")],
        [InlineKeyboardButton(text="➕ Добавить палитру", callback_data="add_palette")],
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="back_main")]
    ])

# Новые функции для управления шрифтами
def kb_manage_fonts_main():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✏️ Мои шрифты", callback_data="fonts_list")],
        [InlineKeyboardButton(text="➕ Добавить шрифт", callback_data="add_font")],
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="back_main")]
    ])

def kb_fonts_list(fonts):
    rows = []
    for font in fonts:
        rows.append([InlineKeyboardButton(text=f"🔡 {font['name']}", callback_data=f"font_{font['id']}")])
    
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="manage_fonts")])
    return InlineKeyboardMarkup(inline_keyboard=rows)

def kb_font_management(font_id):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✏️ Сменить название", callback_data=f"rename_font_{font_id}")],
        [InlineKeyboardButton(text="🗑️ Удалить шрифт", callback_data=f"delete_font_{font_id}")],
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="fonts_list_back")]
    ])

def kb_back_to_manage_fonts():
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data="manage_fonts")]])

def kb_format_choice():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🖼️ PNG + SVG (оба формата)", callback_data="format_both")],
        [InlineKeyboardButton(text="🖼️ Только PNG", callback_data="format_png")],
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="back_format")]
    ])