from aiogram import Router, F
from aiogram.types import Message, LabeledPrice, PreCheckoutQuery, SuccessfulPayment
from aiogram.filters import Command
from config import SETTINGS
from database import log_purchase, set_flag, inc_bonus

router = Router(name="payments")

# Features
FEATURES = {
    "unlimited": {"title":"Безлимит на генерации", "stars":25, "flag":"unlimited"},
    "svg": {"title":"SVG / Векторный экспорт", "stars":25, "flag":"vector_export"},
    "palette": {"title":"Своя палитра (5 цветов)", "stars":25, "flag":"custom_palette"},
    "fonts": {"title":"Свой шрифт", "stars":25, "flag":"fonts_pack"},
    "bundle": {"title":"Все включено", "stars":75, "flag":None},
}

async def send_invoice(message:Message, feature_key:str):
    item = FEATURES[feature_key]
    title = item["title"]
    prices = [LabeledPrice(label=title, amount=item["stars"])]
    await message.answer_invoice(
        title=title,
        description=f"Покупка: {title}",
        payload=f"buy:{feature_key}",
        provider_token="",  # empty for Telegram Stars
        currency="XTR",
        prices=prices
    )

@router.pre_checkout_query()
async def pre_checkout(pre: PreCheckoutQuery):
    await pre.answer(ok=True)

@router.message(F.successful_payment)
async def on_success_payment(msg:Message):
    sp: SuccessfulPayment = msg.successful_payment
    payload = sp.invoice_payload or ""
    if not payload.startswith("buy:"):
        return
    feature_key = payload.split(":",1)[1]
    item = FEATURES.get(feature_key)
    if not item:
        return
    if feature_key == "bundle":
        await set_flag(msg.from_user.id, "unlimited", 1)
        await set_flag(msg.from_user.id, "vector_export", 1)
        await set_flag(msg.from_user.id, "custom_palette", 1)
        await set_flag(msg.from_user.id, "fonts_pack", 1)
    else:
        await set_flag(msg.from_user.id, item["flag"], 1)
    await log_purchase(msg.from_user.id, feature_key, sp.total_amount, sp.telegram_payment_charge_id, sp.provider_payment_charge_id)
    await msg.answer("✅ Покупка успешно завершена! Функция активирована.")