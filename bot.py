import asyncio
import io
import logging
import json
import os
import aiohttp
from PIL import Image
from pyzbar.pyzbar import decode

from aiogram import Bot, Dispatcher, F, types
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardMarkup, KeyboardButton

# --- ASOSIY SOZLAMALAR ---
BOT_TOKEN = "8804335892:AAGSo40CfEG0QQ50J9IhZwP_r-xdsZuOX4M"
ADMIN_ID = 5974947091  # O'zingizning Telegram ID raqamingizni kiriting!

# Sozlamalar fayli (Bot o'zida saqlab boradi)
CONFIG_FILE = "config.json"

def load_config():
    default_config = {
        "api_url": "https://your-smm-panel.com/api/v2",
        "api_key": "YOUR_SMM_PANEL_API_KEY",
        "card_number": "9860 1666 5434 1253",
        "card_owner": "ASADBEK.U"
    }
    if not os.path.exists(CONFIG_FILE):
        with open(CONFIG_FILE, "w") as f:
            json.dump(default_config, f, indent=4)
        return default_config
    with open(CONFIG_FILE, "r") as f:
        return json.load(f)

def save_config(config_data):
    with open(CONFIG_FILE, "w") as f:
        json.dump(config_data, f, indent=4)

config = load_config()

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

# Foydalanuvchi balanslari va ishlatilgan cheklar
user_balances = {}
processed_receipts = set()

# FSM Holatlari
class OrderState(StatesGroup):
    waiting_for_link = State()
    waiting_for_quantity = State()

class AdminState(StatesGroup):
    waiting_for_card_num = State()
    waiting_for_card_owner = State()
    waiting_for_api_key = State()
    waiting_for_api_url = State()

# --- SMM PANEL API BILAN ISHLASH ---
async def smm_request(params: dict):
    params['key'] = config['api_key']
    async with aiohttp.ClientSession() as session:
        async with session.post(config['api_url'], data=params) as resp:
            return await resp.json()

# --- KLAVIATURALAR ---
def main_menu(user_id):
    kb = [
        [KeyboardButton(text="📂 Xizmatlar"), KeyboardButton(text="💳 To'lov qilish")],
        [KeyboardButton(text="👤 Hisobim"), KeyboardButton(text="📦 Buyurtmalar")],
        [KeyboardButton(text="ℹ️ Qo'llanma / Murojaat")]
    ]
    if user_id == ADMIN_ID:
        kb.append([KeyboardButton(text="⚙️ Admin Panel")])
    return ReplyKeyboardMarkup(keyboard=kb, resize_keyboard=True)

def admin_keyboard():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="💳 Kartani o'zgartirish", callback_data="adm_card")],
        [InlineKeyboardButton(text="🔑 API Kalitni o'zgartirish", callback_data="adm_api")],
        [InlineKeyboardButton(text="📊 Statistika", callback_data="adm_stats")],
        [InlineKeyboardButton(text="❌ Yopish", callback_data="adm_close")]
    ])

def categories_keyboard():
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="📱 Telegram", callback_data="cat_telegram"),
            InlineKeyboardButton(text="📸 Instagram", callback_data="cat_instagram")
        ],
        [
            InlineKeyboardButton(text="🎵 TikTok", callback_data="cat_tiktok"),
            InlineKeyboardButton(text="🔴 YouTube", callback_data="cat_youtube")
        ]
    ])

# --- FOYDALANUVCHI HANDLERLARI ---

@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    user_balances.setdefault(message.from_user.id, 0.0)
    await message.answer(
        f"Xush kelibsiz, {message.from_user.first_name}!\n"
        f"SMM Bot orqali ijtimoiy tarmoqlardagi sahifalaringizni rivojlantiring.",
        reply_markup=main_menu(message.from_user.id)
    )

@dp.message(F.text == "📂 Xizmatlar")
async def show_services(message: types.Message):
    await message.answer("Quyidagi ijtimoiy tarmoqlardan birini tanlang:", reply_markup=categories_keyboard())

@dp.message(F.text == "👤 Hisobim")
async def show_profile(message: types.Message):
    balance = user_balances.get(message.from_user.id, 0.0)
    await message.answer(
        f"👤 **Sizning profilingiz:**\n\n"
        f"🆔 ID: `{message.from_user.id}`\n"
        f"💰 Balans: **{balance:,.2f} so'm**",
        parse_mode="Markdown"
    )

# --- ADMIN PANEL ---

@dp.message(F.text == "⚙️ Admin Panel")
async def show_admin_panel(message: types.Message):
    if message.from_user.id != ADMIN_ID:
        return
    
    text = (
        f"⚙️ **Admin Sozlamalari:**\n\n"
        f"💳 Current Karta: `{config['card_number']}`\n"
        f"👤 Karta Egarisi: {config['card_owner']}\n"
        f"🌐 API URL: `{config['api_url']}`\n"
        f"🔑 API Key: `{config['api_key'][:8]}...`"
    )
    await message.answer(text, reply_markup=admin_keyboard(), parse_mode="Markdown")

@dp.callback_query(F.data == "adm_close")
async def close_admin(callback: types.CallbackQuery):
    await callback.message.delete()

@dp.callback_query(F.data == "adm_stats")
async def show_stats(callback: types.CallbackQuery):
    if callback.from_user.id != ADMIN_ID:
        return
    total_users = len(user_balances)
    await callback.answer(f"📊 Jami foydalanuvchilar: {total_users} ta", show_alert=True)

# Karta o'zgartirish
@dp.callback_query(F.data == "adm_card")
async def edit_card_start(callback: types.CallbackQuery, state: FSMContext):
    if callback.from_user.id != ADMIN_ID:
        return
    await callback.message.answer("Yangi Karta raqamini kiriting (masalan: 8600123456789012):")
    await state.set_state(AdminState.waiting_for_card_num)
    await callback.answer()

@dp.message(AdminState.waiting_for_card_num)
async def process_card_num(message: types.Message, state: FSMContext):
    await state.update_data(card_number=message.text)
    await message.answer("Karta egasining Ism va Familiyasini kiriting:")
    await state.set_state(AdminState.waiting_for_card_owner)

@dp.message(AdminState.waiting_for_card_owner)
async def process_card_owner(message: types.Message, state: FSMContext):
    data = await state.get_data()
    config['card_number'] = data['card_number']
    config['card_owner'] = message.text
    save_config(config)
    
    await message.answer("✅ Karta rekvizitlari muvaffaqiyatli saqlandi!")
    await state.clear()

# API O'zgartirish
@dp.callback_query(F.data == "adm_api")
async def edit_api_start(callback: types.CallbackQuery, state: FSMContext):
    if callback.from_user.id != ADMIN_ID:
        return
    await callback.message.answer("Yangi SMM API Kalitini (Key) kiriting:")
    await state.set_state(AdminState.waiting_for_api_key)
    await callback.answer()

@dp.message(AdminState.waiting_for_api_key)
async def process_api_key(message: types.Message, state: FSMContext):
    config['api_key'] = message.text
    save_config(config)
    await message.answer("✅ SMM API Kaliti yangilandi!")
    await state.clear()

# --- SMM XIZMATLARINI YUKLASH VA BUYURTMA ---

@dp.callback_query(F.data.startswith("cat_"))
async def load_services(callback: types.CallbackQuery):
    cat_name = callback.data.split("_")[1].capitalize()
    await callback.answer("Xizmatlar yuklanmoqda...", show_alert=False)
    
    try:
        services = await smm_request({'action': 'services'})
        kb = InlineKeyboardMarkup(inline_keyboard=[])
        
        if isinstance(services, list):
            count = 0
            for item in services:
                if cat_name.lower() in item.get('category', '').lower():
                    service_id = item.get('service')
                    name = item.get('name')
                    rate = float(item.get('rate', 0)) * 12500
                    
                    kb.inline_keyboard.append([
                        InlineKeyboardButton(
                            text=f"{name} - {rate:,.0f} so'm", 
                            callback_data=f"srv_{service_id}_{rate}"
                        )
                    ])
                    count += 1
                    if count >= 10:
                        break

        kb.inline_keyboard.append([InlineKeyboardButton(text="⬅️ Orqaga", callback_data="back_to_cats")])
        await callback.message.edit_text(f"📱 **{cat_name}** bo'limi xizmatlari:", reply_markup=kb, parse_mode="Markdown")
    except Exception:
        await callback.message.answer("❌ SMM Panel API ulanishida xatolik! Admin panel orqali API kalitni tekshiring.")

@dp.callback_query(F.data == "back_to_cats")
async def back_to_cats(callback: types.CallbackQuery):
    await callback.message.edit_text("Quyidagi ijtimoiy tarmoqlardan birini tanlang:", reply_markup=categories_keyboard())

@dp.callback_query(F.data.startswith("srv_"))
async def select_service(callback: types.CallbackQuery, state: FSMContext):
    _, service_id, rate = callback.data.split("_")
    await state.update_data(service_id=service_id, rate=float(rate))
    await callback.message.answer("Linkni yuboring (masalan: https://t.me/kanal_nomi):")
    await state.set_state(OrderState.waiting_for_link)
    await callback.answer()

@dp.message(OrderState.waiting_for_link)
async def process_link(message: types.Message, state: FSMContext):
    await state.update_data(link=message.text)
    await message.answer("Soni / Miqdorini kiriting (masalan: 1000):")
    await state.set_state(OrderState.waiting_for_quantity)

@dp.message(OrderState.waiting_for_quantity)
async def process_quantity(message: types.Message, state: FSMContext):
    if not message.text.isdigit():
        await message.answer("Iltimos, faqat raqam kiriting!")
        return

    quantity = int(message.text)
    data = await state.get_data()
    service_id, rate, link = data['service_id'], data['rate'], data['link']
    
    total_price = (rate / 1000) * quantity
    user_id = message.from_user.id
    current_balance = user_balances.get(user_id, 0.0)

    if current_balance < total_price:
        await message.answer(f"❌ Balans yetarli emas!\nBuyurtma: {total_price:,.0f} so'm\nBalans: {current_balance:,.0f} so'm")
        await state.clear()
        return

    response = await smm_request({
        'action': 'add',
        'service': service_id,
        'link': link,
        'quantity': quantity
    })

    if 'order' in response:
        user_balances[user_id] -= total_price
        await message.answer(f"✅ Buyurtma qabul qilindi!\n📦 ID: `{response['order']}`\n💰 Yechildi: {total_price:,.0f} so'm", parse_mode="Markdown")
    else:
        await message.answer(f"❌ Xatolik: {response.get('error', 'Noma\'lum xato')}")
    
    await state.clear()

# --- TO'LOV VA CHEK TEKSHIRUV ---

@dp.message(F.text == "💳 To'lov qilish")
async def pay_manual_info(message: types.Message):
    text = (
        f"💳 **Hisobni to'ldirish:**\n\n"
        f"📌 Quyidagi kartaga xohlagan sumangizni o'tkazing:\n\n"
        f"💳 Karta: `{config['card_number']}`\n"
        f"👤 Ega: **{config['card_owner']}**\n\n"
        f"📥 **To'lovdan so'ng:** Click/Payme'dan tushgan **chek rasmini** shu yerga yuboring."
    )
    await message.answer(text, parse_mode="Markdown")

@dp.message(F.photo)
async def check_receipt_photo(message: types.Message):
    photo = message.photo[-1]
    file_info = await bot.get_file(photo.file_id)
    downloaded_file = await bot.download_file(file_info.file_path)
    
    image = Image.open(io.BytesIO(downloaded_file.read()))
    decoded_objects = decode(image)

    if not decoded_objects:
        await message.answer("❌ Chekda QR-kod topilmadi. Aniqroq tushirib yuboring.")
        return

    qr_data = decoded_objects[0].data.decode('utf-8')

    if qr_data in processed_receipts:
        await message.answer("⚠️ Bu chek bilan hisob ilgari to'ldirilgan!")
        return

    try:
        amount = 0
        for param in qr_data.split('&'):
            if param.startswith('a='):
                amount = float(param.split('=')[1])
                break

        if amount > 0:
            user_id = message.from_user.id
            user_balances[user_id] = user_balances.get(user_id, 0.0) + amount
            processed_receipts.add(qr_data)

            await message.answer(f"🎉 **To'lov tasdiqlandi!**\n💰 Qo'shildi: **{amount:,.0f} so'm**\n💳 Balans: **{user_balances[user_id]:,.0f} so'm**", parse_mode="Markdown")
        else:
            await message.answer("❌ Chek summasini aniqlab bo'lmadi.")

    except Exception:
        await message.answer("❌ Chekni qayta ishlashda xatolik yuz berdi.")

# --- ISHGA TUSHIRISH (TO'XTOVSIZ 24/7 ISHLASH MEXANIZMI) ---
async def main():
    while True:
        try:
            logging.info("Bot ishga tushmoqda...")
            await dp.start_polling(bot)
        except Exception as e:
            logging.error(f"Xatolik yuz berdi: {e}")
            logging.info("5 sekunddan so'ng bot qayta ulanadi...")
            await asyncio.sleep(5)

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(main())