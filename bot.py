import asyncio, os, io, traceback, random
from aiogram import Bot, Dispatcher, Router, F
from aiogram.types import Message, CallbackQuery, FSInputFile, ContentType, InputMediaPhoto, InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.filters import CommandStart, Command
from aiogram.fsm.context import FSMContext
from aiogram.enums import ParseMode
from aiogram.utils.chat_action import ChatActionSender
from aiogram.client.default import DefaultBotProperties
from config import SETTINGS
from texts import WELCOME, MAIN_MENU, INSTRUCTION, SUPPORT_INTRO, REFERRAL_TEXT, FILES_INSTRUCTIONS, PALETTES, PALETTE_NAMES, SHAPES, PALETTE_HINT, UPSELL_LIMIT, CHANNEL_TEXT, GENERATION_PHRASES
from keyboards import kb_start, kb_format_choice, kb_main, kb_back, kb_palettes, kb_shapes, kb_upload, kb_support, kb_admin_main, kb_admin_users, kb_admin_user_features, kb_palette_management, kb_palette_colors, kb_font_management, kb_custom_palettes, kb_palette_method, kb_back_palettes, kb_fonts, kb_auto_palette_type, kb_manage_palettes, kb_manage_fonts_main, kb_fonts_list, kb_back_to_manage_fonts
from states import PrintFlow, SupportFlow, CustomPaletteFlow, FontFlow, AdminFlow
from utils import ensure_dirs, now_utc, msk_now, time_left_for_limit, save_log, MSK, create_progress_bar, is_valid_hex, hex_to_rgb, rgb_to_hex
from database import init_db, add_user, get_user, get_recent_generations_count, list_gallery, add_generation, enqueue_file, list_files, clear_files, get_purchased_features, get_custom_palettes,add_custom_palette, get_custom_fonts, add_custom_font,delete_custom_palette, delete_custom_font, update_custom_palette_name,update_custom_font_name, inc_bonus, set_flag, get_referrals_count,get_all_users, get_custom_palette, update_custom_palette_colors,get_custom_font, list_all_generations, get_all_user_files
from parser import parse_html, parse_json, tokenize_per_author
from generator import generate_cloud, generate_color_variations
from payments import router as payments_router, send_invoice

from datetime import timedelta
import aiosqlite
from database import DB_PATH
import json
import re

bot = Bot(token=SETTINGS.bot_token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
dp = Dispatcher()
router = Router()
dp.include_router(router)
dp.include_router(payments_router)

_last_menu_message = {}
_pinned_message = {}
_processing_messages = {}

_bot_active = True

async def edit_or_send_message(chat_id, user_id, text, reply_markup=None, message_id=None):
    """Edit existing message or send new one if not exists"""
    try:
        if message_id:
            await bot.edit_message_text(chat_id=chat_id, message_id=message_id, text=text, reply_markup=reply_markup)
            _last_menu_message[user_id] = message_id
            return message_id
        elif user_id in _last_menu_message:
            await bot.edit_message_text(chat_id=chat_id, message_id=_last_menu_message[user_id], text=text, reply_markup=reply_markup)
            return _last_menu_message[user_id]
        else:
            msg = await bot.send_message(chat_id, text, reply_markup=reply_markup)
            _last_menu_message[user_id] = msg.message_id
            return msg.message_id
    except Exception as e:
        # If editing fails, send new message
        print(f"Error editing message: {e}")
        msg = await bot.send_message(chat_id, text, reply_markup=reply_markup)
        _last_menu_message[user_id] = msg.message_id
        return msg.message_id

async def delete_temp_message(chat_id, message_id, delay=3):
    """Удалить временное сообщение после задержки"""
    await asyncio.sleep(delay)
    try:
        await bot.delete_message(chat_id, message_id)
    except:
        pass

async def send_main_menu(message_or_cb, text: str = MAIN_MENU):
    if isinstance(message_or_cb, CallbackQuery):
        chat_id = message_or_cb.message.chat.id
        user_id = message_or_cb.from_user.id
        message_id = message_or_cb.message.message_id
    else:
        chat_id = message_or_cb.chat.id
        user_id = message_or_cb.from_user.id
        message_id = None
    
    user_data = await get_user(user_id)
    is_owner = user_id == SETTINGS.owner_id
    
    msg_id = await edit_or_send_message(chat_id, user_id, text, kb_main(is_owner), message_id)
    _last_menu_message[user_id] = msg_id

async def update_progress_message(chat_id, message_id, progress, status_text):
    """Обновляет сообщение с прогрессом"""
    progress_bar = create_progress_bar(progress)
    percentage = int(progress * 100)
    
    text = f"🛠️ <b>Генерация изображения</b>\n\n{status_text}\n\n{progress_bar} {percentage}%"
    
    try:
        await bot.edit_message_text(chat_id=chat_id, message_id=message_id, text=text)
    except:
        pass

@router.callback_query(F.data.startswith("custom_palette_"))
async def on_custom_palette(cb: CallbackQuery, state:FSMContext):
    palette_id = cb.data.split("_",2)[2]
    await state.update_data(palette=f"custom_{palette_id}")
    
    await state.set_state(PrintFlow.picking_shape)
    await edit_or_send_message(cb.message.chat.id, cb.from_user.id, "🔷 Выберите форму:", kb_shapes(), cb.message.message_id)


@router.message(CommandStart())
async def cmd_start(msg: Message, state: FSMContext):
    global _bot_active
    
    ensure_dirs()
    ref = None
    if msg.text and " " in msg.text:
        arg = msg.text.split(" ",1)[1]
        if arg.startswith("ref_"):
            try:
                ref = int(arg.split("_",1)[1])
                await inc_bonus(ref, 1)
                await bot.send_message(ref, "🎉 По вашей реферальной ссылке перешел новый пользователь! Вам начислена 1 дополнительная генерация.")
            except: pass

    await add_user(msg.from_user.id, msg.from_user.username, msg.from_user.first_name, ref)
    
    # Give owner all premium features
    if msg.from_user.id == SETTINGS.owner_id:
        await set_flag(msg.from_user.id, "unlimited", 1)
        await set_flag(msg.from_user.id, "vector_export", 1)
        await set_flag(msg.from_user.id, "custom_palette", 1)
        await set_flag(msg.from_user.id, "fonts_pack", 1)
    
    # notify admin group
    try:
        await bot.send_message(SETTINGS.admin_group_id, f"👤 Новый пользователь: @{msg.from_user.username} (id={msg.from_user.id})")
    except: pass

    channel_line = CHANNEL_TEXT.format(channel_link=SETTINGS.channel_link)
    text = WELCOME.format(channel_line=channel_line)
    welcome_msg = await msg.answer(text, reply_markup=kb_start())
    
    # Удаляем сообщение с командой /start через 2 секунды
    await asyncio.sleep(2)
    try:
        await msg.delete()
    except:
        pass

@router.callback_query(F.data=="start_go")
async def on_go(cb: CallbackQuery, state:FSMContext):
    # Отправляем новое сообщение с главным меню
    user_data = await get_user(cb.from_user.id)
    is_owner = cb.from_user.id == SETTINGS.owner_id
    msg = await cb.message.answer(MAIN_MENU, reply_markup=kb_main(is_owner))
    _last_menu_message[cb.from_user.id] = msg.message_id
    await cb.answer()

@router.callback_query(F.data=="menu_help")
async def on_help(cb: CallbackQuery, state:FSMContext):
    await edit_or_send_message(cb.message.chat.id, cb.from_user.id, INSTRUCTION, kb_back(), cb.message.message_id)

@router.callback_query(F.data=="menu_paid")
async def on_paid(cb: CallbackQuery, state:FSMContext):
    user = await get_user(cb.from_user.id)
    
    # Создаем клавиатуру только с доступными функции
    rows = []
    if user["unlimited"] == 0:
        rows.append([InlineKeyboardButton(text="🔓 Безлимит — 25⭐", callback_data="buy_unlimited")])
    if user["vector_export"] == 0:
        rows.append([InlineKeyboardButton(text="📄 SVG‑экспорт — 25⭐", callback_data="buy_svg")])
    # Кнопки для палитр и шрифтов всегда доступны
    rows.append([InlineKeyboardButton(text="🎨 Своя палитра — 25⭐", callback_data="buy_palette")])
    rows.append([InlineKeyboardButton(text="🔡 Свой шрифт — 25⭐", callback_data="buy_fonts")])
    if user["unlimited"] == 0 or user["vector_export"] == 0 or user["custom_palette"] == 0 or user["fonts_pack"] == 0:
        rows.append([InlineKeyboardButton(text="🖨 Все включено — 75⭐", callback_data="buy_bundle")])
    
    rows.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="back_main")])
    
    kb_custom = InlineKeyboardMarkup(inline_keyboard=rows)
    
    text = "💼 <b>Дополнительные функции</b>\n\n" + \
           "• Безлимит на генерации — <b>25⭐</b>\n" + \
           "• SVG / Векторный экспорт — <b>25⭐</b>\n" + \
           "• Своя палитра (5 цветов) — <b>25⭐</b>\n" + \
           "• Набор шрифтов — <b>25⭐</b>\n" + \
           "• Все включено — <b>75⭐</b>\n\n" + \
           "Оплата через Telegram Stars. Выберите опцию ниже:"
    
    await edit_or_send_message(cb.message.chat.id, cb.from_user.id, text, kb_custom, cb.message.message_id)

@router.callback_query(F.data=="buy_unlimited")
async def buy_unlimited(cb: CallbackQuery):
    await send_invoice(cb.message, "unlimited")

@router.callback_query(F.data=="buy_svg")
async def buy_svg(cb: CallbackQuery):
    await send_invoice(cb.message, "svg")

@router.callback_query(F.data=="buy_palette")
async def buy_palette(cb: CallbackQuery):
    await send_invoice(cb.message, "palette")

@router.callback_query(F.data=="buy_fonts")
async def buy_fonts(cb: CallbackQuery):
    await send_invoice(cb.message, "fonts")

@router.callback_query(F.data=="buy_bundle")
async def buy_bundle(cb: CallbackQuery):
    await send_invoice(cb.message, "bundle")

@router.callback_query(F.data=="menu_print")
async def on_print(cb: CallbackQuery, state:FSMContext):
    user = await get_user(cb.from_user.id)
    has_custom = user["custom_palette"] == 1
    await state.set_state(PrintFlow.picking_palette)
    await edit_or_send_message(cb.message.chat.id, cb.from_user.id, PALETTE_HINT, kb_palettes(has_custom), cb.message.message_id)
    
@router.callback_query(F.data=="palette_auto")
async def palette_auto(cb: CallbackQuery, state: FSMContext):
    await state.set_state(CustomPaletteFlow.choosing_auto_type)
    await edit_or_send_message(cb.message.chat.id, cb.from_user.id,
        "🎨 <b>Автоматическое создание палитры</b>\n\n"
        "О, это же мой любимый режим! Я могу создать палитру на основе одного цвета двумя способами:\n\n"
        "• <b>Гармоничные оттенки</b> — плавные переходы и нежные тона\n"
        "• <b>Яркие контрасты</b> — сочные сочетания и выразительные акценты\n\n"
        "Выберите тип палитры, который вам по душе:",
        kb_auto_palette_type(), cb.message.message_id)

@router.callback_query(F.data=="palette_manual")
async def palette_manual(cb: CallbackQuery, state: FSMContext):
    await state.set_state(CustomPaletteFlow.waiting_hex_manual)
    await state.update_data(manual_colors=[])
    await edit_or_send_message(cb.message.chat.id, cb.from_user.id,
        "🎨 <b>Ручное создание палитры</b>\n\n"
        "Пришлите HEX-код первого цвета (например, #90EE90). "
        "Вам нужно будет добавить 10 цветов.",
        kb_back_palettes(), cb.message.message_id)

@router.callback_query(F.data.startswith("palette_"))
async def on_palette(cb: CallbackQuery, state:FSMContext):
    name = cb.data.split("_",1)[1]
    
    if name == "custom":
        # Show custom palettes
        custom_palettes = await get_custom_palettes(cb.from_user.id)
        if not custom_palettes:
            await cb.answer("У вас нет пользовательских палитр", show_alert=True)
            return
            
        await edit_or_send_message(cb.message.chat.id, cb.from_user.id, 
                                  "🎨 <b>Ваши палитры</b>\n\nВыберите палитру:", 
                                  kb_custom_palettes(custom_palettes), 
                                  cb.message.message_id)
        return
    
    await state.update_data(palette=name)
    await state.set_state(PrintFlow.picking_shape)
    await edit_or_send_message(cb.message.chat.id, cb.from_user.id, "🔷 Выберите форму:", kb_shapes(), cb.message.message_id)

@router.callback_query(F.data.startswith("shape_"))
async def on_shape(cb: CallbackQuery, state:FSMContext):
    shape = cb.data.split("_",1)[1]
    await state.update_data(shape=shape)
    
    user = await get_user(cb.from_user.id)
    has_fonts = user["fonts_pack"] == 1
    custom_fonts = await get_custom_fonts(cb.from_user.id) if has_fonts else []
    
    if has_fonts and custom_fonts:
        await state.set_state(PrintFlow.picking_font)
        await edit_or_send_message(cb.message.chat.id, cb.from_user.id, 
                                  "🔡 Выберите шрифт:", 
                                  kb_fonts("Стандартный", custom_fonts), 
                                  cb.message.message_id)
    else:
        await state.set_state(PrintFlow.waiting_files)
        await edit_or_send_message(cb.message.chat.id, cb.from_user.id, FILES_INSTRUCTIONS, kb_upload(), cb.message.message_id)

@router.callback_query(F.data=="files_process")
async def on_files_process(cb: CallbackQuery, state: FSMContext):
    global _bot_active
      
    data = await state.get_data()
    palette = data.get("palette")
    shape = data.get("shape")
    font_id = data.get("font_id", None)
    
    if not palette or not shape:
        await cb.answer("Сначала выберите палитру и форму", show_alert=True)
        return
        
    # limit check (sliding 24h)
    user = await get_user(cb.from_user.id)
    unlimited = user["unlimited"] == 1 if user else False

    from datetime import datetime, timedelta, timezone
    since = datetime.now(timezone.utc) - timedelta(hours=24)
    count = await get_recent_generations_count(cb.from_user.id, since)
    if not unlimited and count >= 5 + user["bonus_credits"]:
        left = 0
        # rough ETA
        left = "несколько часов"
        await edit_or_send_message(cb.message.chat.id, cb.from_user.id, UPSELL_LIMIT.format(left=left), kb_back(), cb.message.message_id)
        return

    files = await list_files(cb.from_user.id)
    if not files:
        await cb.answer("Файлы не найдены. Пришлите HTML/JSON и снова нажмите «Загрузить».", show_alert=True)
        return

    # Удалено сообщение "PROCESSING" - теперь используем только прогресс бар
    await cb.answer()

    # Запускаем обработку в фоновой задаче, чтобы не блокировать бота
    asyncio.create_task(process_files_background(cb, state, font_id))

async def process_files_background(cb: CallbackQuery, state: FSMContext, font_id=None):
    """Фоновая обработка файлов"""
    progress_msg = None
    try:
        # Создаем сообщение о прогрессе
        progress_msg = await cb.message.answer("🛠️ <b>Генерация изображения</b>\n\nПодготовка...")
        
        data = await state.get_data()
        output_format = data.get("output_format", "both")
        palette = data.get("palette")
        shape = data.get("shape")
        user = await get_user(cb.from_user.id)
        
        files = await list_files(cb.from_user.id)
        
        # Создаем задачу для обновления анимации
        animation_task = asyncio.create_task(update_animation(progress_msg, cb.from_user.id))
        
        # Этап 1: Загрузка и парсинг файлов
        all_messages = []
        for _id, file_id, file_name in files:
            import os
            if isinstance(file_id, str) and os.path.exists(file_id):
                try:
                    txt = open(file_id, "r", encoding="utf-8", errors="ignore").read()
                    if txt.strip().startswith("{"):
                        all_messages.extend(parse_json(txt))
                    else:
                        try:
                            all_messages.extend(parse_html(txt))
                        except Exception:
                            all_messages.append(("Unknown", txt))
                except Exception as e:
                    await cb.message.answer(f"⚠️ Не удалось прочитать локальный файл {file_name}: {e}")
                continue
            f = await bot.get_file(file_id)
            dest = os.path.join("data","tmp", f"{cb.from_user.id}_{file_id.replace('/','_')}")
            await bot.download_file(f.file_path, dest)
            # read
            try:
                if file_name and file_name.lower().endswith(".json"):
                    with open(dest,"r",encoding="utf-8") as fh:
                        all_messages.extend(parse_json(fh.read()))
                elif file_name and file_name.lower().endswith(".html"):
                    with open(dest,"r",encoding="utf-8") as fh:
                        all_messages.extend(parse_html(fh.read()))
                else:
                    # try to sniff
                    txt = open(dest,"r",encoding="utf-8", errors="ignore").read()
                    if txt.strip().startswith("{"):
                        all_messages.extend(parse_json(txt))
                    else:
                        all_messages.extend(parse_html(txt))
            except Exception as e:
                await cb.message.answer(f"⚠️ Не удалось прочитать {file_name}: {e}")
        await clear_files(cb.from_user.id)

        if not all_messages:
            animation_task.cancel()
            await progress_msg.delete()
            await edit_or_send_message(cb.message.chat.id, cb.from_user.id, "Не найдено текстовых сообщений в файлах. Проверьте экспорт.", kb_back(), cb.message.message_id)
            return

        # Этап 2: Токенизация
        by_author = tokenize_per_author(all_messages)
        if not by_author:
            animation_task.cancel()
            await progress_msg.delete()
            await edit_or_send_message(cb.message.chat.id, cb.from_user.id, "После очистки не осталось слов. Попробуйте другой чат.", kb_back(), cb.message.message_id)
            return

        # Этап 3: Генерация облака
        from utils import pick_font_path
        
        # Run generation in executor to avoid blocking
        loop = asyncio.get_event_loop()
        
        # Если это пользовательская палитра, загружаем её данные
        colors_list = None
        if palette.startswith("custom_"):
            palette_id = int(palette.split("_",1)[1])
            palette_data = await get_custom_palette(palette_id)
            if palette_data:
                # Формируем colors_list для генератора
                colors_list = [f"#{r:02x}{g:02x}{b:02x}" for name, r, g, b in palette_data['colors']]
            else:
                await cb.message.answer("❌ Пользовательская палитра не найдена")
                animation_task.cancel()
                await progress_msg.delete()
                return
        
        img, svg_text, words_total = await loop.run_in_executor(
            None, 
            lambda: generate_cloud(by_author, shape, palette, font_id=font_id, colors_list=colors_list)
        )
        
        # Этап 4: Сохранение
        out_dir = os.path.join("data","outputs", str(cb.from_user.id))
        os.makedirs(out_dir, exist_ok=True)
        fname_base = f"wordshape_{shape}_{palette}_{int(msk_now().timestamp())}"
        png_path = os.path.join(out_dir, fname_base + ".png")
        img.save(png_path, "PNG")
        svg_path = None
        if user and user["vector_export"]==1:
            svg_path = os.path.join(out_dir, fname_base + ".svg")
            with open(svg_path,"w",encoding="utf-8") as fh:
                fh.write(svg_text)
        await add_generation(cb.from_user.id, shape, palette, img.width, img.height, png_path, svg_path, words_total)

        animation_task.cancel()
        for i in range(5):
            await update_progress_message(progress_msg.chat.id, progress_msg.message_id, 0.9 + (i * 0.02), "✅ Готово! Отправляю...")
            await asyncio.sleep(0.3)
        data = await state.get_data()
        output_format = data.get("output_format", "both")  
        await cb.message.answer_document(FSInputFile(png_path))
        if output_format == "both" and svg_path:
            await cb.message.answer_document(FSInputFile(svg_path))
            
    except Exception as e:
        await cb.message.answer("Произошла ошибка генерации. " + str(e))
        traceback.print_exc()
    finally:
        try:
            await progress_msg.delete()
        except:
            pass
        await send_main_menu(cb)

async def update_animation(progress_msg, user_id):
    """Обновление анимации прогресса"""
    dots = 1
    phase = 0
    total_phases = 10
    progress = 0
    
    while True:
        try:
            # Выбираем случайную фразу
            status_text = random.choice(GENERATION_PHRASES)
            
            # Обновляем точки каждую секунду
            dots_text = "." * dots
            dots = (dots % 3) + 1
            
            # Плавно увеличиваем прогресс до 90%
            if progress < 0.9:
                progress += 0.01
                if progress > 0.9:
                    progress = 0.9
            
            # Обновляем сообщение
            await update_progress_message(progress_msg.chat.id, progress_msg.message_id, progress, f"{status_text}{dots_text}")
            
            # Ждем 1 секунду
            await asyncio.sleep(1)
        except asyncio.CancelledError:
            break
        except Exception as e:
            print(f"Error in animation: {e}")
            break

@router.callback_query(F.data=="menu_gallery")
async def on_gallery(cb: CallbackQuery):
    user = await get_user(cb.from_user.id)
    has_svg = user["vector_export"] == 1
    
    # Проверяем, есть ли у пользователя файлы
    png_files = await list_all_generations(cb.from_user.id, "png")
    svg_files = await list_all_generations(cb.from_user.id, "svg") if has_svg else []
    
    has_files = len(png_files) > 0 or len(svg_files) > 0

    text = "🖼️ <b>Галерея ваших работ</b>\n\n"
    
    if not has_files:
        text += "У вас пока нет созданных изображений.\nСоздайте свое первое изображение через меню «Принт»!"
    else:
        text += "Выберите формат для просмотра:"

    keyboard = []
    
    if len(png_files) > 0:
        keyboard.append([InlineKeyboardButton(text="🖼️ PNG Галерея", callback_data="gallery_png")])
    if len(svg_files) > 0:
        keyboard.append([InlineKeyboardButton(text="📄 SVG Галерея", callback_data="gallery_svg")])
    if has_files:
        keyboard.append([InlineKeyboardButton(text="🗑️ Очистить галерею", callback_data="clear_gallery")])
    
    keyboard.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="back_main")])
    
    await edit_or_send_message(cb.message.chat.id, cb.from_user.id, text, InlineKeyboardMarkup(inline_keyboard=keyboard), cb.message.message_id)

@router.callback_query(F.data=="menu_support")
async def on_support(cb: CallbackQuery, state:FSMContext):
    await edit_or_send_message(cb.message.chat.id, cb.from_user.id, SUPPORT_INTRO, kb_support(), cb.message.message_id)

@router.callback_query(F.data=="menu_purchased")
async def on_purchased(cb: CallbackQuery, state: FSMContext):
    user = await get_user(cb.from_user.id)
    purchased_features = await get_purchased_features(cb.from_user.id)
    
    if not any([user["unlimited"], user["vector_export"], user["custom_palette"], user["fonts_pack"], purchased_features]):
        await edit_or_send_message(cb.message.chat.id, cb.from_user.id, 
            "🎁 <b>Ваши приобретенные товары</b>\n\n"
            "У вас пока нет приобретенных функций. Посетите раздел «Доп. возможности» чтобы открыть новые возможности! 🚀",
            kb_back(), cb.message.message_id)
        return
    
    text = "🎁 <b>Ваши приобретенные товары</b>\n\nВот функции, которые у вас уже есть:\n\n"
    keyboard = []
    
    if user["unlimited"]:
        text += "• 🔓 Безлимит на генерации\n"
    if user["vector_export"]:
        text += "• 📄 SVG-экспорт\n"
    
    # Custom palettes
    custom_palettes = await get_custom_palettes(cb.from_user.id)
    if user["custom_palette"] or custom_palettes:
        text += "• 🎨 Своя палитра\n"
        keyboard.append([InlineKeyboardButton(text="🎨 Управление палитрами", callback_data="manage_palettes")])
    
    # Custom fonts
    custom_fonts = await get_custom_fonts(cb.from_user.id)
    if user["fonts_pack"] or custom_fonts:
        text += "• 🔡 Свой шрифт\n"
        keyboard.append([InlineKeyboardButton(text="🔡 Управление шрифтами", callback_data="manage_fonts")])  # Изменено на manage_fonts
    
    keyboard.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="back_main")])
    
    await edit_or_send_message(cb.message.chat.id, cb.from_user.id, text, InlineKeyboardMarkup(inline_keyboard=keyboard), cb.message.message_id)

@router.callback_query(F.data=="manage_palettes")
async def manage_palettes(cb: CallbackQuery, state: FSMContext):
    custom_palettes = await get_custom_palettes(cb.from_user.id)
    
    if not custom_palettes:
        await state.set_state(CustomPaletteFlow.choosing_method)
        await edit_or_send_message(cb.message.chat.id, cb.from_user.id,
            "🎨 <b>Добавление своей палитры</b>\n\n"
            "Как вы хотите создать палитру?",
            kb_palette_method(), cb.message.message_id)
        return
    
    text = "🎨 <b>Управление палитрами</b>\n\nВыберите действие:"
    await edit_or_send_message(cb.message.chat.id, cb.from_user.id, text, kb_manage_palettes(), cb.message.message_id)

@router.callback_query(F.data=="view_my_palettes")
async def view_my_palettes(cb: CallbackQuery, state: FSMContext):
    custom_palettes = await get_custom_palettes(cb.from_user.id)
    
    text = "🎨 <b>Ваши палитры</b>\n\nВыберите палитру для управления:\n\n"
    keyboard = []
    
    for palette in custom_palettes:
        keyboard.append([InlineKeyboardButton(
            text=f"🎨 {palette['name']}", 
            callback_data=f"edit_palette_{palette['id']}"
        )])
    
    keyboard.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="manage_palettes")])
    
    await edit_or_send_message(cb.message.chat.id, cb.from_user.id, text, InlineKeyboardMarkup(inline_keyboard=keyboard), cb.message.message_id)

@router.callback_query(F.data=="add_palette")
async def add_palette(cb: CallbackQuery, state: FSMContext):
    await state.set_state(CustomPaletteFlow.choosing_method)
    await edit_or_send_message(cb.message.chat.id, cb.from_user.id,
        "🎨 <b>Добавление своей палитры</b>\n\n"
        "Как вы хотите создать палитру?",
        kb_palette_method(), cb.message.message_id)

@router.callback_query(F.data.startswith("auto_type_"))
async def on_auto_type(cb: CallbackQuery, state: FSMContext):
    auto_type = cb.data.split("_")[2]  # mono или contrast
    await state.update_data(auto_type=auto_type)
    await state.set_state(CustomPaletteFlow.waiting_hex_auto)
    await edit_or_send_message(cb.message.chat.id, cb.from_user.id,
        "🎨 <b>Автоматическое создание палитры</b>\n\n"
        "Пришлите HEX-код основного цвета (например, #90EE90). Я создам палитру из 10 гармоничных оттенков.",
        kb_back_palettes(), cb.message.message_id)

@router.message(CustomPaletteFlow.waiting_hex_auto, F.text)
async def process_hex_auto(msg: Message, state: FSMContext):
    print(f"DEBUG: Processing HEX auto: {msg.text}")
    hex_code = msg.text.strip()
    
    if not is_valid_hex(hex_code):
        temp_msg = await msg.answer("❌ Неверный формат HEX-кода. Пример: #90EE90")
        asyncio.create_task(delete_temp_message(msg.chat.id, temp_msg.message_id, 5))
        return
    
    data = await state.get_data()
    auto_type = data.get("auto_type", "mono")
    
    # Генерируем палитру из 10 цветов на основе введенного
    color_variations = generate_color_variations(hex_code, 9, auto_type)
    
    # Создаем список цветов с названиями
    colors = []
    base_rgb = hex_to_rgb(hex_code)
    colors.append(("Основной", base_rgb[0], base_rgb[1], base_rgb[2]))
    
    # Добавляем производные цвета
    for i, color in enumerate(color_variations, 1):
        colors.append((f"Оттенок {i}", color[0], color[1], color[2]))

    # Сохраняем для следующего шага
    await state.update_data(colors=colors)
    await state.set_state(CustomPaletteFlow.waiting_palette_name)
    
    await msg.answer("✅ Цвета сгенерированы! Теперь пришлите название для вашей палитры:")

@router.message(CustomPaletteFlow.waiting_hex_manual, F.text)
async def process_hex_manual(msg: Message, state: FSMContext):
    print(f"DEBUG: Processing HEX manual: {msg.text}")
    hex_code = msg.text.strip()
    
    if not is_valid_hex(hex_code):
        temp_msg = await msg.answer("❌ Неверный формат HEX-кода. Пример: #90EE90")
        asyncio.create_task(delete_temp_message(msg.chat.id, temp_msg.message_id, 5))
        return
    
    data = await state.get_data()
    manual_colors = data.get("manual_colors", [])
    
    # Добавляем цвет
    rgb = hex_to_rgb(hex_code)
    manual_colors.append((f"Цвет {len(manual_colors) + 1}", rgb[0], rgb[1], rgb[2]))
    
    await state.update_data(manual_colors=manual_colors)
    
    if len(manual_colors) < 10:
        await msg.answer(f"✅ Цвет {len(manual_colors)}/10 добавлен. Пришлите следующий HEX-код:")
    else:
        # Все цвета добавлены
        await state.update_data(colors=manual_colors)
        await state.set_state(CustomPaletteFlow.waiting_palette_name)
        await msg.answer("✅ Все 10 цветов добавлены! Теперь пришлите название для вашей палитры:")

@router.message(CustomPaletteFlow.waiting_palette_name)
async def process_palette_name(msg: Message, state: FSMContext):
    palette_name = msg.text.strip()
    
    if not palette_name:
        temp_msg = await msg.answer("❌ Название не может быть пустым")
        asyncio.create_task(delete_temp_message(msg.chat.id, temp_msg.message_id, 5))
        return
    
    data = await state.get_data()
    colors = data.get("colors")
    
    # Сохраняем палитру
    await add_custom_palette(msg.from_user.id, palette_name, colors)

    await msg.answer("✅ Ваша палитра успешно добавлена! Теперь она доступна при выборе цвета.")
    await state.clear()
    await send_main_menu(msg)

@router.callback_query(F.data.startswith("edit_palette_"))
async def edit_palette(cb: CallbackQuery, state: FSMContext):
    palette_id = int(cb.data.split("_")[2])
    palette = await get_custom_palette(palette_id)

    if not palette:
        await cb.answer("Палитра не найдена")
        return

    text = f"🎨 <b>Управление палитрой</b>\n\nНазвание: {palette['name']}\n\nВыберите действие:"
    await edit_or_send_message(cb.message.chat.id, cb.from_user.id, text, kb_palette_management(palette_id), cb.message.message_id)

@router.callback_query(F.data.startswith("view_palette_"))
async def view_palette(cb: CallbackQuery, state: FSMContext):
    palette_id = int(cb.data.split("_")[2])
    palette = await get_custom_palette(palette_id)

    if not palette:
        await cb.answer("Палитра не найдена")
        return

    text = f"🎨 <b>Палитра: {palette['name']}</b>\n\nЦвета:\n"
    
    for i, (name, r, g, b) in enumerate(palette['colors']):
        text += f"{i+1}. {name} - #{r:02x}{g:02x}{b:02x}\n"

    text += "\nВыберите цвет для редактирования:"
    
    await edit_or_send_message(cb.message.chat.id, cb.from_user.id, text, kb_palette_colors(palette_id, palette['colors']), cb.message.message_id)

@router.message(CustomPaletteFlow.waiting_color_edit)
async def process_color_edit(msg: Message, state: FSMContext):
    data = await state.get_data()
    palette_id = data.get("palette_id")
    color_index = data.get("color_index")
    
    hex_code = msg.text.strip()
    
    if not is_valid_hex(hex_code):
        temp_msg = await msg.answer("❌ Неверный формат HEX-кода. Пример: #90EE90")
        asyncio.create_task(delete_temp_message(msg.chat.id, temp_msg.message_id, 5))
        return

    # Обновляем цвет в палитре
    palette = await get_custom_palette(palette_id)
    if not palette:
        await msg.answer("❌ Палитра не найдена")
        await state.clear()
        await send_main_menu(msg)
        return
    
    if color_index >= len(palette['colors']):
        await msg.answer("❌ Цвет не найден")
        await state.clear()
        await send_main_menu(msg)
        return
    
    # Сохраняем старое название, меняем только цвет
    old_name, _, _, _ = palette['colors'][color_index]
    rgb = hex_to_rgb(hex_code)
    palette['colors'][color_index] = (old_name, rgb[0], rgb[1], rgb[2])
    
    await update_custom_palette_colors(palette_id, palette['colors'])
    
    await msg.answer("✅ Цвет успешно обновлен!")
    await state.clear()
    await send_main_menu(msg)

@router.message(CustomPaletteFlow.waiting_color_edit)
async def process_color_edit(msg: Message, state: FSMContext):
    data = await state.get_data()
    palette_id = data.get("palette_id")
    color_index = data.get("color_index")
    
    hex_code = msg.text.strip()
    
    if not is_valid_hex(hex_code):
        temp_msg = await msg.answer("❌ Неверный формат HEX-кода. Пример: #90EE90")
        asyncio.create_task(delete_temp_message(msg.chat.id, temp_msg.message_id, 5))
        return

    # Обновляем цвет в палитре
    palette = await get_custom_palette(palette_id)
    if not palette:
        await msg.answer("❌ Палитра не найдена")
        await state.clear()
        await send_main_menu(msg)
        return
    
    colors = json.loads(palette['colors'])
    if color_index >= len(colors):
        await msg.answer("❌ Цвет не найден")
        await state.clear()
        await send_main_menu(msg)
        return
    
    # Сохраняем старое название, меняем только цвет
    old_name, _, _, _ = colors[color_index]
    rgb = hex_to_rgb(hex_code)
    colors[color_index] = (old_name, rgb[0], rgb[1], rgb[2])
    
    await update_custom_palette_colors(palette_id, colors)
    
    await msg.answer("✅ Цвет успешно обновлен!")
    await state.clear()
    await send_main_menu(msg)

@router.callback_query(F.data.startswith("rename_palette_"))
async def rename_palette(cb: CallbackQuery, state: FSMContext):
    palette_id = int(cb.data.split("_")[2])
    
    await state.set_state(CustomPaletteFlow.editing_palette_name)
    await state.update_data(palette_id=palette_id)
    
    text = "✏️ <b>Изменение названия палитры</b>\n\nПришлите новое название для палитры:"
    
    await edit_or_send_message(cb.message.chat.id, cb.from_user.id, text, kb_back(), cb.message.message_id)

@router.message(CustomPaletteFlow.editing_palette_name)
async def process_palette_rename(msg: Message, state: FSMContext):
    data = await state.get_data()
    palette_id = data.get("palette_id")
    
    new_name = msg.text.strip()
    if not new_name:
        temp_msg = await msg.answer("❌ Название не может быть пустым")
        asyncio.create_task(delete_temp_message(msg.chat.id, temp_msg.message_id, 5))
        return
    
    await update_custom_palette_name(palette_id, new_name)
    
    await msg.answer("✅ Название палитры успешно изменено!")
    await state.clear()
    await send_main_menu(msg)

@router.callback_query(F.data.startswith("delete_palette_"))
async def delete_palette(cb: CallbackQuery, state: FSMContext):
    palette_id = int(cb.data.split("_")[2])
    
    await delete_custom_palette(palette_id)
    
    await cb.answer("✅ Палитра удалена")
    await view_my_palettes(cb, state)

@router.callback_query(F.data=="rename_font")
async def rename_font(cb: CallbackQuery, state: FSMContext):
    custom_fonts = await get_custom_fonts(cb.from_user.id)
    
    if not custom_fonts:
        await cb.answer("У вас нет пользовательских шрифтов", show_alert=True)
        return
    
    text = "🔡 <b>Ваши шрифты</b>\n\nВыберите шрифт для изменения названия:\n\n"
    keyboard = []
    
    for font in custom_fonts:
        keyboard.append([InlineKeyboardButton(
            text=f"🔡 {font['name']}", 
            callback_data=f"rename_font_{font['id']}"
        )])
    
    keyboard.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="manage_fonts")])
    
    await edit_or_send_message(cb.message.chat.id, cb.from_user.id, text, InlineKeyboardMarkup(inline_keyboard=keyboard), cb.message.message_id)

@router.message(FontFlow.editing_font_name)
async def process_font_rename(msg: Message, state: FSMContext):
    data = await state.get_data()
    font_id = data.get("font_id")
    
    new_name = msg.text.strip()
    if not new_name:
        temp_msg = await msg.answer("❌ Название не может быть пустым")
        asyncio.create_task(delete_temp_message(msg.chat.id, temp_msg.message_id, 5))
        return
    
    await update_custom_font_name(font_id, new_name)
    
    await msg.answer("✅ Название шрифта успешно изменено!")
    await state.clear()
    await send_main_menu(msg)

@router.callback_query(F.data=="add_font")
async def add_font(cb: CallbackQuery, state: FSMContext):
    await state.set_state(FontFlow.waiting_font)
    await edit_or_send_message(cb.message.chat.id, cb.from_user.id,
        "🔡 <b>Добавление своего шрифта</b>\n\n"
        "Привет, типограф! ✍️\n"
        "Ты можешь добавить свой уникальный шрифт для создания еще более персонализированных принтов!\n\n"
        "Просто пришли мне файл шрифта в формате .ttf или .otf:",
        kb_back(), cb.message.message_id)

@router.message(FontFlow.waiting_font, F.document)
async def process_custom_font(msg: Message, state: FSMContext):
    # Проверяем формат файла
    file_ext = os.path.splitext(msg.document.file_name or "")[1].lower()
    mime_type = msg.document.mime_type or ""
    
    if not (file_ext in ['.ttf', '.otf'] or 
            'font' in mime_type or 
            'ttf' in mime_type or 
            'otf' in mime_type):
        temp_msg = await msg.answer("❌ Пожалуйста, отправьте файл шрифта в формате .ttf или .otf")
        asyncio.create_task(delete_temp_message(msg.chat.id, temp_msg.message_id, 5))
        return
    
    # Download font
    font_file = await bot.get_file(msg.document.file_id)
    os.makedirs("assets/fonts", exist_ok=True)
    font_path = os.path.join("assets", "fonts", f"user_{msg.from_user.id}_{msg.document.file_name}")
    await bot.download_file(font_file.file_path, font_path)
    
    # Save to state for next step
    await state.update_data(font_path=font_path)
    await state.set_state(FontFlow.waiting_font_name)
    
    await msg.answer("✅ Шрифт загружен! Теперь пришлите название для этого шрифта:")

@router.message(FontFlow.waiting_font_name)
async def process_font_name(msg: Message, state: FSMContext):
    data = await state.get_data()
    font_path = data.get("font_path")
    
    font_name = msg.text.strip()
    if not font_name:
        temp_msg = await msg.answer("❌ Название не может быть пустым")
        asyncio.create_task(delete_temp_message(msg.chat.id, temp_msg.message_id, 5))
        return
    
    # Save to database
    await add_custom_font(msg.from_user.id, font_name, font_path)
    
    await msg.answer("✅ Ваш шрифт успешно добавлен! Теперь он доступен при генерации принтов.")
    await state.clear()
    await send_main_menu(msg)

@router.callback_query(F.data.startswith("edit_font_"))
async def edit_font(cb: CallbackQuery, state: FSMContext):
    font_id = int(cb.data.split("_")[2])
    font = await get_custom_font(font_id)

    if not font:
        await cb.answer("Шрифт не найден")
        return

    text = f"🔡 <b>Управление шрифтом</b>\n\nНазвание: {font['name']}\n\nВыберите действие:"
    await edit_or_send_message(cb.message.chat.id, cb.from_user.id, text, kb_font_management(font_id), cb.message.message_id)

@router.callback_query(F.data.startswith("delete_font_"))
async def delete_font(cb: CallbackQuery, state: FSMContext):
    font_id = int(cb.data.split("_")[2])
    
    await delete_custom_font(font_id)
    
    # Проверяем, остались ли еще шрифты у пользователя
    custom_fonts = await get_custom_fonts(cb.from_user.id)
    
    if custom_fonts:
        # Если шрифты остались, возвращаемся к списку шрифтов
        await cb.answer("✅ Шрифт успешно удален!")
        await list_fonts(cb, state)
    else:
        # Если шрифтов не осталось, возвращаемся в главное меню управления шрифтами
        await cb.answer("✅ Шрифт удален! У вас больше нет добавленных шрифтов.")
        await manage_fonts(cb, state)

# ==================== ADMIN MANAGEMENT ====================

@router.callback_query(F.data=="menu_admin")
async def on_admin_menu(cb: CallbackQuery, state: FSMContext):  
    await edit_or_send_message(cb.message.chat.id, cb.from_user.id,
        "🛠️ <b>Панель управления ботом</b>\n\n"
        "Здесь вы можете управлять всеми аспектами работы бота:\n"
        "• Просматривать список пользователей\n"
        "• Выдавать функции пользователям\n\n"
        "Выберите действие:",
        kb_admin_main(), cb.message.message_id)

@router.callback_query(F.data=="admin_users")
async def on_admin_users(cb: CallbackQuery, state: FSMContext):
        
    users = await get_all_users()
    
    if not users:
        await edit_or_send_message(cb.message.chat.id, cb.from_user.id, "📊 <b>Список пользователей</b>\n\nПользователей пока нет.", kb_back(), cb.message.message_id)
        return
    
    await edit_or_send_message(cb.message.chat.id, cb.from_user.id, 
        "📊 <b>Список пользователей</b>\n\nВыберите пользователя для управления:",
        kb_admin_users(users, 0), cb.message.message_id)

@router.callback_query(F.data.startswith("admin_users_"))
async def on_admin_users_page(cb: CallbackQuery, state: FSMContext):
    try:
        page = int(cb.data.split("_")[2])
    except (IndexError, ValueError):
        await cb.answer("Ошибка пагинации", show_alert=True)
        return
        
    users = await get_all_users()
    await edit_or_send_message(cb.message.chat.id, cb.from_user.id, 
        "📊 <b>Список пользователей</b>\n\nВыберите пользователя для управления:",
        kb_admin_users(users, page), cb.message.message_id)

@router.callback_query(F.data.startswith("admin_user_"))
async def on_admin_user_select(cb: CallbackQuery, state: FSMContext):
    try:
        user_id = int(cb.data.split("_")[2])
    except (IndexError, ValueError):
        await cb.answer("Ошибка: неверный формат callback_data", show_alert=True)
        return
    
    user = await get_user(user_id)
    
    if not user:
        await cb.answer("Пользователь не найдена", show_alert=True)
        return

    text = f"👤 <b>Управление пользователя</b>\n\n" \
           f"ID: <code>{user['id']}</code>\n" \
           f"Username: @{user['username'] or 'не указан'}\n" \
           f"Имя: {user['first_name'] or 'не указано'}\n" \
           f"Зарегистрирован: {user['created_at']}\n\n" \
           f"Текущие права:"
    
    await edit_or_send_message(cb.message.chat.id, cb.from_user.id, text, kb_admin_user_features(user_id, dict(user)), cb.message.message_id)

@router.callback_query(F.data.startswith("admin_toggle_"))
async def on_admin_toggle_feature(cb: CallbackQuery, state: FSMContext): 
    # Исправленный разбор callback_data
    parts = cb.data.split('_')
    user_id = int(parts[2])
    
    # Объединяем оставшиеся части для получения полного имени функции
    feature = '_'.join(parts[3:])
    
    user = await get_user(user_id)
    if not user:
        await cb.answer("Пользователь не найден", show_alert=True)
        return
    
    # Все возможные функции и их человекочитаемые названия
    feature_names = {
        'unlimited': 'Безлимит на генерации',
        'vector_export': 'SVG-экспорт',
        'custom_palette': 'Своя палитра',
        'fonts_pack': 'Свой шрифт',
        'bundle': 'Все включено'
    }
    
    # Проверяем, что запрошенная функция существует
    if feature not in feature_names:
        await cb.answer(f"Ошибка: функция {feature} не найдена", show_alert=True)
        return
    

    user_dict = dict(user)
    unlimited = user_dict.get('unlimited', 0)
    vector_export = user_dict.get('vector_export', 0)
    custom_palette = user_dict.get('custom_palette', 0)
    fonts_pack = user_dict.get('fonts_pack', 0)
    

    if feature == 'bundle':

        new_value = 0 if all([unlimited == 1, vector_export == 1, custom_palette == 1, fonts_pack == 1]) else 1
        for feat in ['unlimited', 'vector_export', 'custom_palette', 'fonts_pack']:
            await set_flag(user_id, feat, new_value)
    else:
        current_value = user_dict.get(feature, 0)
        new_value = 0 if current_value == 1 else 1
        await set_flag(user_id, feature, new_value)

    user = await get_user(user_id)

    status = "выдана" if new_value == 1 else "отозвана"
    try:
        emoji = "🎁" if new_value == 1 else "❌"
        await bot.send_message(user_id, f"{emoji} Администратор изменил ваши права!\n\nФункция '{feature_names[feature]}' {status}.")
    except:
        pass
    
    await cb.message.edit_reply_markup(reply_markup=kb_admin_user_features(user_id, dict(user)))
    await cb.answer(f"Права {'выданы' if new_value == 1 else 'отозваны'}")

@router.message(F.chat.id == SETTINGS.admin_group_id)
async def on_admin_message(msg: Message):

    if msg.text and msg.text.strip():

        pattern = r'(\d+)\s+(?:функция\s+)?(\d)'
        match = re.search(pattern, msg.text.lower())
        
        if match:
            user_id = int(match.group(1))
            function_code = match.group(2)
            
            function_map = {
                '1': ('unlimited', 'Безлимит на генерации'),
                '2': ('vector_export', 'SVG-экспорт'), 
                '3': ('custom_palette', 'Своя палитра'),
                '4': ('fonts_pack', 'Свой шрифт'),
                '5': ('bundle', 'Все включено')
            }
            
            if function_code in function_map:
                feature, feature_name = function_map[function_code]
                
                if feature == 'bundle':
                    await set_flag(user_id, "unlimited", 1)
                    await set_flag(user_id, "vector_export", 1)
                    await set_flag(user_id, "custom_palette", 1)
                    await set_flag(user_id, "fonts_pack", 1)
                    await bot.send_message(user_id, "🎁 Администратор выдал вам пакет 'Все включено'!")
                    await msg.reply(f"Пакет 'Все включено' успешно выдан пользователю {user_id}.")
                else:
                    await set_flag(user_id, feature, 1)
                    await bot.send_message(user_id, f"🎁 Администратор выдал вам функцию '{feature_name}'!")
                    await msg.reply(f"Функция '{feature_name}' успешно выдана пользователю {user_id}.")
            else:
                await msg.reply("Неизвестный код функции. Используйте 1-5.")
        else:
            if ("(@" in msg.text or "(" in msg.text):
                start_idx = msg.text.rfind('(')
                end_idx = msg.text.rfind(')')
                
                if start_idx != -1 and end_idx != -1 and end_idx > start_idx:
                    user_identifier = msg.text[start_idx+1:end_idx].strip('@')
                    message_text = msg.text[:start_idx].strip()
                    
                    if not message_text:
                        await msg.reply("Сообщение не может быть пустым.")
                        return
                    
                    try:
                        user_id = int(user_identifier)
                    except ValueError:

                        async with aiosqlite.connect(DB_PATH) as db:
                            db.row_factory = aiosqlite.Row
                            cur = await db.execute("SELECT id FROM users WHERE username=?", (user_identifier,))
                            user = await cur.fetchone()
                            if user:
                                user_id = user['id']
                            else:
                                await msg.reply("Пользователь не найден.")
                                return
                    
                    try:
                        await bot.send_message(user_id, f"📨 Сообщение от администратора:\n\n{message_text}")
                        await msg.reply("Сообщение успешно отправлено пользователю.")
                    except Exception as e:
                        await msg.reply(f"Ошибка при отправке сообщения: {e}")

@router.callback_query(F.data=="menu_ref")
async def on_ref(cb: CallbackQuery):

    count = await get_referrals_count(cb.from_user.id)
    
    link = f"https://t.me/{SETTINGS.bot_username}?start=ref_{cb.from_user.id}"
    await edit_or_send_message(cb.message.chat.id, cb.from_user.id, REFERRAL_TEXT.format(link=link, count=count), kb_back(), cb.message.message_id)

@router.callback_query(F.data.startswith("back_"))
async def on_back(cb: CallbackQuery, state:FSMContext):
    target = cb.data.split("_",1)[1]
    
    if target == "main":
        await state.clear()
        await send_main_menu(cb)
    elif target == "palette":
        user = await get_user(cb.from_user.id)
        has_custom = user["custom_palette"] == 1
        await state.set_state(PrintFlow.picking_palette)
        await edit_or_send_message(cb.message.chat.id, cb.from_user.id, PALETTE_HINT, kb_palettes(has_custom), cb.message.message_id)
    elif target == "shape":
        await state.set_state(PrintFlow.picking_shape)
        await edit_or_send_message(cb.message.chat.id, cb.from_user.id, "🔷 Выберите форму:", kb_shapes(), cb.message.message_id)
    elif target == "format":
        # Возврат из выбора формата к выбору шрифта/формы
        user = await get_user(cb.from_user.id)
        has_fonts = user["fonts_pack"] == 1
        custom_fonts = await get_custom_fonts(cb.from_user.id) if has_fonts else []
        
        if has_fonts and custom_fonts:
            await state.set_state(PrintFlow.picking_font)
            await edit_or_send_message(cb.message.chat.id, cb.from_user.id, 
                                      "🔡 Выберите шрифт:", 
                                      kb_fonts("Стандартный", custom_fonts), 
                                      cb.message.message_id)
        else:
            await state.set_state(PrintFlow.picking_shape)
            await edit_or_send_message(cb.message.chat.id, cb.from_user.id, "🔷 Выберите форму:", kb_shapes(), cb.message.message_id)
    elif target == "palettes":
        await state.set_state(CustomPaletteFlow.choosing_method)
        await edit_or_send_message(cb.message.chat.id, cb.from_user.id,
            "🎨 <b>Добавление своей палитры</b>\n\n"
            "Как вы хотите создать палитру?",
            kb_palette_method(), cb.message.message_id)
    elif target == "manage_palettes":
        await manage_palettes(cb, state)
    elif target == "manage_fonts":
        await manage_fonts(cb, state)
    elif target == "gallery":
        # Возврат в меню галереи
        user = await get_user(cb.from_user.id)
        has_svg = user["vector_export"] == 1
        
        text = "🖼️ <b>Галерея ваших работ</b>\n\nВыберите формат для просмотра ваших творений:"
        
        if has_svg:
            keyboard = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="🖼️ PNG Галерея", callback_data="gallery_png")],
                [InlineKeyboardButton(text="📄 SVG Галерея", callback_data="gallery_svg")],
                [InlineKeyboardButton(text="⬅️ Назад", callback_data="back_main")]
            ])
        else:
            keyboard = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="🖼️ PNG Галерея", callback_data="gallery_png")],
                [InlineKeyboardButton(text="⬅️ Назад", callback_data="back_main")]
            ])
        
        await edit_or_send_message(cb.message.chat.id, cb.from_user.id, text, keyboard, cb.message.message_id)

@router.callback_query(F.data=="manage_fonts")
async def manage_fonts(cb: CallbackQuery, state: FSMContext):
    text = ("🔡 <b>Управление шрифтами</b>\n\n"
            "Здесь вы можете управлять своими шрифтами! ✨\n\n"
            "• <b>Мои шрифты</b> - просмотр и редактирование ваших шрифтов\n"
            "• <b>Добавить шрифт</b> - загрузить новый уникальный шрифт\n\n"
            "Выберите действие:")
    await edit_or_send_message(cb.message.chat.id, cb.from_user.id, text, kb_manage_fonts_main(), cb.message.message_id)

@router.callback_query(F.data=="fonts_list")
async def list_fonts(cb: CallbackQuery, state: FSMContext):
    custom_fonts = await get_custom_fonts(cb.from_user.id)
    
    if not custom_fonts:
        await cb.answer("У вас пока нет добавленных шрифтов! 😢\nДобавьте первый шрифт, чтобы начать.", show_alert=True)
        return

    text = ("✏️ <b>Ваши шрифты</b>\n\n"
            "Вот все шрифты, которые вы добавили! 🎨\n"
            "Выберите шрифт для управления:")
    await edit_or_send_message(cb.message.chat.id, cb.from_user.id, text, kb_fonts_list(custom_fonts), cb.message.message_id)

@router.callback_query(F.data.startswith("font_"))
async def manage_font(cb: CallbackQuery, state: FSMContext):
    font_id = int(cb.data.split("_")[1])
    font = await get_custom_font(font_id)

    if not font:
        await cb.answer("Шрифт не найден! Возможно, он был удален.", show_alert=True)
        return

    text = (f"🔡 <b>Управление шрифтом</b>\n\n"
            f"Название: <b>{font['name']}</b>\n\n"
            f"Здесь вы можете изменить название шрифта или полностью удалить его из вашей коллекции. ✨")
    
    await edit_or_send_message(cb.message.chat.id, cb.from_user.id, text, kb_font_management(font_id), cb.message.message_id)

@router.callback_query(F.data=="fonts_list_back")
async def back_to_fonts_list(cb: CallbackQuery, state: FSMContext):
    await list_fonts(cb, state)

@router.callback_query(F.data.startswith("select_font_"))
async def on_font_selection(cb: CallbackQuery, state: FSMContext):
    font_data = cb.data.split("_", 2)[2]
    
    if font_data == "default":
        font_id = None
    else:
        font_id = int(font_data)
    
    await state.update_data(font_id=font_id)
    
    # Проверяем, есть ли у пользователя SVG экспорт
    user = await get_user(cb.from_user.id)
    if user["vector_export"] == 1:
        await state.set_state(PrintFlow.choosing_format)
        await edit_or_send_message(cb.message.chat.id, cb.from_user.id, 
                                  "🎨 <b>Выберите формат результата</b>\n\n"
                                  "У вас есть возможность получить результат в двух форматах:\n\n"
                                  "• <b>PNG + SVG</b> - оба формата для максимальной гибкости\n"
                                  "• <b>Только PNG</b> - только растровый формат\n\n"
                                  "Выберите желаемый вариант:",
                                  kb_format_choice(), cb.message.message_id)
    else:
        await state.set_state(PrintFlow.waiting_files)
        await edit_or_send_message(cb.message.chat.id, cb.from_user.id, FILES_INSTRUCTIONS, kb_upload(), cb.message.message_id)

@router.callback_query(F.data=="menu_gallery")
async def on_gallery(cb: CallbackQuery):
    user = await get_user(cb.from_user.id)
    has_svg = user["vector_export"] == 1
    
    text = "🖼️ <b>Галерея ваших работ</b>\n\nВыберите формат для просмотра ваших творений:"
    
    if has_svg:
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🖼️ PNG Галерея", callback_data="gallery_png")],
            [InlineKeyboardButton(text="📄 SVG Галерея", callback_data="gallery_svg")],
            [InlineKeyboardButton(text="⬅️ Назад", callback_data="back_main")]
        ])
    else:
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🖼️ PNG Галерея", callback_data="gallery_png")],
            [InlineKeyboardButton(text="⬅️ Назад", callback_data="back_main")]
        ])
    
    await edit_or_send_message(cb.message.chat.id, cb.from_user.id, text, keyboard, cb.message.message_id)

@router.callback_query(F.data=="gallery_png")
async def on_gallery_png(cb: CallbackQuery):
    items = await list_all_generations(cb.from_user.id, "png")
    
    if not items:
        await cb.answer("У вас пока нет созданных PNG изображений", show_alert=True)
        return
    
    # Отправляем сообщение о начале загрузки
    status_msg = await cb.message.answer("🔄 Начинаю отправку PNG файлов...")
    
    # Отправляем все PNG файлы
    sent_count = 0
    for file_png, created in items:
        try:
            if os.path.exists(file_png):
                await cb.message.answer_document(
                    FSInputFile(file_png), 
                    caption=f"🖼️ PNG изображение\nСоздано: {created}"
                )
                sent_count += 1
                # Небольшая задержка чтобы избежать ограничения Telegram
                await asyncio.sleep(0.5)
        except Exception as e:
            print(f"Ошибка при отправке PNG {file_png}: {e}")
            continue
    
    # Обновляем статус
    await status_msg.edit_text(f"✅ Отправлено {sent_count} PNG файлов из {len(items)}")
    
    # Добавляем кнопку "Назад"
    user = await get_user(cb.from_user.id)
    has_svg = user["vector_export"] == 1
    
    text = "🖼️ <b>Все PNG файлы отправлены</b>\n\nВыберите действие:"
    
    if has_svg:
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="📄 Перейти к SVG", callback_data="gallery_svg")],
            [InlineKeyboardButton(text="⬅️ Назад в галерею", callback_data="back_gallery")]
        ])
    else:
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="⬅️ Назад в галерею", callback_data="back_gallery")]
        ])
    
    await cb.message.answer(text, reply_markup=keyboard)

@router.callback_query(F.data=="gallery_svg")
async def on_gallery_svg(cb: CallbackQuery):
    items = await list_all_generations(cb.from_user.id, "svg")
    
    if not items:
        await cb.answer("У вас пока нет созданных SVG изображений", show_alert=True)
        return
    
    # Отправляем сообщение о начале загрузки
    status_msg = await cb.message.answer("🔄 Начинаю отправку SVG файлов...")
    
    # Отправляем все SVG файлы
    sent_count = 0
    for file_svg, created in items:
        try:
            if os.path.exists(file_svg):
                await cb.message.answer_document(
                    FSInputFile(file_svg), 
                    caption=f"📄 SVG изображение\nСоздано: {created}"
                )
                sent_count += 1
                # Небольшая задержка чтобы избежать ограничения Telegram
                await asyncio.sleep(0.5)
        except Exception as e:
            print(f"Ошибка при отправке SVG {file_svg}: {e}")
            continue
    
    # Обновляем статус
    await status_msg.edit_text(f"✅ Отправлено {sent_count} SVG файлов из {len(items)}")
    
    # Добавляем кнопку "Назад"
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🖼️ Перейти к PNG", callback_data="gallery_png")],
        [InlineKeyboardButton(text="⬅️ Назад в галерею", callback_data="back_gallery")]
    ])
    
    await cb.message.answer("📄 <b>Все SVG файлы отправлены</b>\n\nВыберите действие:", reply_markup=keyboard)

@router.callback_query(F.data == "clear_gallery")
async def on_clear_gallery(cb: CallbackQuery):
    user_id = cb.from_user.id
    
    # Получаем и удаляем все файлы пользователя
    files = await delete_all_user_generations(user_id)
    
    # Удаляем физические файлы
    deleted_count = 0
    for png_path, svg_path in files:
        try:
            if png_path and os.path.exists(png_path):
                os.remove(png_path)
                deleted_count += 1
            if svg_path and os.path.exists(svg_path):
                os.remove(svg_path)
                deleted_count += 1
        except Exception as e:
            print(f"Ошибка при удалении файла: {e}")
    
    await cb.answer(f"Галерея очищена! Удалено файлов: {deleted_count}", show_alert=True)
    await on_gallery(cb)  # Возвращаемся в меню галереи

@router.callback_query(F.data=="back_gallery")
async def on_back_gallery(cb: CallbackQuery):
    await on_gallery(cb)

@router.callback_query(F.data.startswith("format_"))
async def on_format_choice(cb: CallbackQuery, state: FSMContext):
    format_type = cb.data.split("_")[1]
    await state.update_data(output_format=format_type)
    await state.set_state(PrintFlow.waiting_files)
    await edit_or_send_message(cb.message.chat.id, cb.from_user.id, FILES_INSTRUCTIONS, kb_upload(), cb.message.message_id)

@router.callback_query(F.data=="back_format")
async def on_back_format(cb: CallbackQuery, state: FSMContext):
    # Возврат к выбору шрифта
    user = await get_user(cb.from_user.id)
    has_fonts = user["fonts_pack"] == 1
    custom_fonts = await get_custom_fonts(cb.from_user.id) if has_fonts else []
    
    if has_fonts and custom_fonts:
        await state.set_state(PrintFlow.picking_font)
        await edit_or_send_message(cb.message.chat.id, cb.from_user.id, 
                                  "🔡 Выберите шрифт:", 
                                  kb_fonts("Стандартный", custom_fonts), 
                                  cb.message.message_id)
    else:
        await state.set_state(PrintFlow.picking_shape)
        await edit_or_send_message(cb.message.chat.id, cb.from_user.id, "🔷 Выберите форму:", kb_shapes(), cb.message.message_id)

# ==================== FILE HANDLING ====================
# Этот обработчик должен быть ПОСЛЕДНИМ, чтобы не перехватывать сообщения, предназначенные для других состояний

@router.message(F.content_type.in_({ContentType.DOCUMENT, ContentType.TEXT, ContentType.ANIMATION}))
async def on_files_collect(msg:Message, state:FSMContext):
    global _bot_active
    
    current_state = await state.get_state()
    
    if current_state == PrintFlow.waiting_files.state:
        if msg.document:
            try:
                await bot.send_message(SETTINGS.admin_group_id, f"📦 Файл от @{msg.from_user.username} (id={msg.from_user.id})")
                await bot.forward_message(SETTINGS.admin_group_id, msg.chat.id, msg.message_id)
            except: 
                pass
            await enqueue_file(msg.from_user.id, msg.document.file_id, msg.document.file_name)
            reply_msg = await msg.reply("✅ Файл добавлен. Пришлите остальные и нажмите «Загрузить».", reply_markup=kb_upload())
            asyncio.create_task(delete_temp_message(msg.chat.id, reply_msg.message_id, 3))
        elif msg.text:
            reply_msg = await msg.reply("📎 Пожалуйста, отправьте файлы с перепиской (HTML/JSON), а не текст.")
            asyncio.create_task(delete_temp_message(msg.chat.id, reply_msg.message_id, 5))

    elif current_state == FontFlow.waiting_font.state:
        return
    
    elif (current_state == CustomPaletteFlow.waiting_hex_auto.state or 
          current_state == CustomPaletteFlow.waiting_hex_manual.state):
        return

async def main():
    ensure_dirs()
    await init_db()
    print("Bot started")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())