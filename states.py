from aiogram.fsm.state import StatesGroup, State

class PrintFlow(StatesGroup):
    picking_palette = State()
    picking_shape = State()
    waiting_files = State()
    picking_font = State()

class SupportFlow(StatesGroup):
    waiting_message = State()

class CustomPaletteFlow(StatesGroup):
    choosing_method = State()
    choosing_auto_type = State()
    waiting_hex_auto = State()
    waiting_hex_manual = State()
    waiting_palette_name = State()
    waiting_color_edit = State()
    editing_palette_name = State()

class FontFlow(StatesGroup):
    waiting_font = State()
    waiting_font_name = State()
    editing_font_name = State()

class AdminFlow(StatesGroup):
    managing_user = State()

class PrintFlow(StatesGroup):
    picking_palette = State()
    picking_shape = State()
    waiting_files = State()
    picking_font = State()
    choosing_format = State()  # Добавлено новое состояние