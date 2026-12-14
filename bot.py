import json
import os
import threading
import time
from flask import Flask, jsonify, request, send_from_directory
import telebot
from telebot.types import (
    ReplyKeyboardMarkup,
    KeyboardButton,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
    WebAppInfo,
)

from vortex_db import (
    init_db,
    ensure_user,
    adjust_points,
    record_game_round,
    get_game_history,
    get_leaderboard,
    get_stats,
    get_setting,
    set_setting,
    log_admin,
    redeem_gift,
    get_conn,
)

BOT_TOKEN = os.environ.get("VORTEX_BOT_TOKEN", "9155773882:AAG9rzdX_-png6RKvnJtzTXQQvLm7wALddw")
ADMIN_ID = 9280389198
OWNER_ID = 9019859699
ADMIN_NAME = "⏤͟͟͞͞𝐏ʜᴏᴇɴɪx 乂 𝙂ᴏᴋᴏ 𓆩𓃭𓆪"
OWNER_NAME = "⏤͟͞꧊⃪🇽⃪⃪𝅯𝆺꯭ᴍ꯭፝֟‌𝐍ɪɢʜᴛ 乂 𝐏ʀɪᴍᴇ꧊⃪꧊⃪⃪𝅯𝆺꯭ 🜲𓅂"

PANEL_URL = os.environ.get("VORTEX_PANEL_URL", "")
HOST = "0.0.0.0"
PORT = int(os.environ.get("PORT", "5000"))

init_db()
bot = telebot.TeleBot(BOT_TOKEN)
app = Flask(__name__)

PENDING_GIFT = set()
PENDING_ADD_PTS = set()
PENDING_CUT_PTS = set()
PENDING_ADD_CHAN = set()
PENDING_GROUP = set()
PENDING_NOTICE = set()
PENDING_GIFT_CREATE = set()


def is_admin(uid):
    return int(uid) in {ADMIN_ID, OWNER_ID}


def is_group_chat(message):
    return message.chat.type in ("group", "supergroup")


def get_channels():
    try:
        arr = json.loads(get_setting("channels", "[]"))
        return arr[:3]
    except Exception:
        return []


def save_channels(arr):
    set_setting("channels", json.dumps(arr[:3]))


def check_force_join(uid):
    if get_setting("force_join", "OFF") != "ON":
        return True
    for ch in get_channels():
        cref = ch.get("chat_id") or ch.get("username")
        if not cref:
            continue
        try:
            m = bot.get_chat_member(cref, int(uid))
            if m.status in ("left", "kicked"):
                return False
        except Exception:
            return False
    return True


def force_join_kb():
    kb = InlineKeyboardMarkup()
    for idx, ch in enumerate(get_channels(), start=1):
        kb.add(InlineKeyboardButton(text=f"🟢 📢 𝐉ᴏɪɴ {ch.get('title', f'𝐂ʜᴀɴɴᴇʟ {idx}')}", url=ch.get("url", "https://t.me/telegram")))
    kb.add(InlineKeyboardButton(text="🟡 ✅ 𝐉ᴏɪɴᴇᴅ! 𝐂ʜᴇᴄᴋ 𝐀ɢᴀɪɴ", callback_data="check_join"))
    return kb


def build_panel_url(uid):
    base = PANEL_URL.strip()
    if not base.startswith("https://"):
        return None
    sep = "&" if "?" in base else "?"
    return f"{base}{sep}uid={uid}"


def bottom_menu_kb(uid):
    kb = ReplyKeyboardMarkup(resize_keyboard=True)
    web_url = build_panel_url(uid)
    if web_url:
        kb.add(KeyboardButton(text="🟢 🚀 𝐋ᴀᴜɴᴄʜ 𝐀ʀᴇɴᴀ 𝐏ᴀɴᴇʟ", web_app=WebAppInfo(url=web_url)))
    else:
        kb.add(KeyboardButton(text="🟢 🚀 𝐋ᴀᴜɴᴄʜ 𝐀ʀᴇɴᴀ 𝐏ᴀɴᴇʟ"))
    kb.add(
        KeyboardButton(text="🔵 🎮 𝐏ʟᴀʏ 𝐆ᴀᴍᴇs"),
        KeyboardButton(text="🟣 👤 𝐌ʏ 𝐀ᴄᴄᴏᴜɴᴛ"),
    )
    kb.add(
        KeyboardButton(text="🟡 🎁 𝐃ᴀɪʟʏ 𝐁ᴏɴᴜs"),
        KeyboardButton(text="🟠 🎟️ 𝐆ɪꜰᴛ 𝐂ᴏᴅᴇs"),
    )
    kb.add(
        KeyboardButton(text="🔵 🥇 𝐋ᴇᴀᴅᴇʀʙᴏᴀʀᴅ"),
        KeyboardButton(text="🔴 👑 𝐀ᴅᴍɪɴ 𝐏ᴀɴᴇʟ"),
    )
    return kb


def group_top_card_text(uid, first_name="Player"):
    u = ensure_user(uid, "", first_name)
    grp = get_setting("game_group", "@BOTGROUP") or "@BOTGROUP"
    return (
        f"╭━━━「 ⚡ 𝐕ᴏʀᴛᴇx 𝐌ᴀɪɴ 𝐌ᴇɴᴜ 」━━━╮\n"
        f"💎 𝐁ᴀʟᴀɴᴄᴇ ➜ `{float(u['demo_points']):.2f}` 𝐏𝐓𝐒\n"
        f"🎮 𝐆ᴀᴍᴇ 𝐀ʀᴇɴᴀ ➜ `{grp}`\n"
        f"👑 𝐎ᴡɴᴇʀ: {OWNER_NAME}\n"
        f"🛡️ 𝐀ᴅᴍɪɴ: {ADMIN_NAME}\n"
        f"╰━━━━━━━━━━━━━━━━━━━━━━━╯"
    )


def admin_sections_kb():
    kb = InlineKeyboardMarkup(row_width=1)
    kb.add(
        InlineKeyboardButton(text="🟢 1. 🎮 𝐆ᴀᴍᴇ 𝐌ᴀɴᴀɢᴇᴍᴇɴᴛ", callback_data="adm_sec_1"),
        InlineKeyboardButton(text="🔵 2. ⚙️ 𝐆ᴇɴᴇʀᴀʟ 𝐒ᴇᴛᴛɪɴɢs", callback_data="adm_sec_2"),
        InlineKeyboardButton(text="🟣 3. 👥 𝐔sᴇʀ & 𝐏ᴏɪɴᴛs 𝐌ᴀɴᴀɢᴇᴍᴇɴᴛ", callback_data="adm_sec_3"),
        InlineKeyboardButton(text="🟡 4. 🎁 𝐁ᴏɴᴜs & 𝐆ɪꜰᴛ 𝐌ᴀɴᴀɢᴇᴍᴇɴᴛ", callback_data="adm_sec_4"),
        InlineKeyboardButton(text="🟠 5. 🏆 𝐑ᴇᴘᴏʀᴛs & 𝐀ᴅᴅɪᴛɪᴏɴᴀʟ 𝐒ᴇᴛᴛɪɴɢs", callback_data="adm_sec_5"),
        InlineKeyboardButton(text="🔴 ❌ 𝐂ʟᴏsᴇ 𝐀ᴅᴍɪɴ 𝐏ᴀɴᴇʟ", callback_data="adm_close"),
    )
    return kb


SECTION_1_TEXT = (
    "╭━━━「 🎯 𝐖ɪɴ 𝐑ᴀᴛᴇ 𝐒ᴛᴀᴛs 」━━━╮\n✧ 📊 𝐓ᴏᴛᴀʟ 𝐆ᴀᴍᴇ 𝐏ʟᴀʏs\n✧ 🟢 𝐒ᴜᴄᴄᴇss 𝐑ᴀᴛᴇ\n✧ 📉 𝐆ᴀᴍᴇ 𝐒ᴛᴀᴛɪsᴛɪᴄs\n✧ 📅 𝐓ᴏᴅᴀʏ's 𝐑ᴇᴘᴏʀᴛ\n✧ 📆 𝐖ᴇᴇᴋʟʏ 𝐑ᴇᴘᴏʀᴛ\n✧ 🔄 𝐑ᴇsᴇᴛ 𝐒ᴛᴀᴛs\n╰━━━━━━━━━━━━━━━━━━━━╯\n\n"
    "╭━━━「 🎮 𝐆ᴀᴍᴇs 𝐌ᴀɴᴀɢᴇ 」━━━╮\n✧ 📋 𝐀ʟʟ 𝐆ᴀᴍᴇs\n✧ 🟢 𝐄ɴᴀʙʟᴇ 𝐀ʟʟ\n✧ 🔴 𝐃ɪsᴀʙʟᴇ 𝐀ʟʟ\n✧ 🔎 𝐒ᴇᴀʀᴄʜ 𝐆ᴀᴍᴇ\n✧ ⚙️ 𝐆ᴀᴍᴇ 𝐒ᴇᴛᴛɪɴɢs\n✧ 🔄 𝐑ᴇғʀᴇsʜ 𝐆ᴀᴍᴇs\n╰━━━━━━━━━━━━━━━━━━━━╯\n\n"
    "╭━━━「 🎲 𝐏ᴇʀ-𝐆ᴀᴍᴇ 𝐎ɴ/𝐎ғғ 」━━━╮\n✧ 📋 𝐒ᴇʟᴇᴄᴛ 𝐆ᴀᴍᴇ\n✧ 🟢 𝐄ɴᴀʙʟᴇ 𝐆ᴀᴍᴇ\n✧ 🔴 𝐃ɪsᴀʙʟᴇ 𝐆ᴀᴍᴇ\n✧ 📊 𝐆ᴀᴍᴇ 𝐒ᴛᴀᴛs\n✧ 🔄 𝐑ᴇsᴇᴛ 𝐆ᴀᴍᴇ 𝐒ᴇᴛᴛɪɴɢs\n╰━━━━━━━━━━━━━━━━━━━━╯\n\n"
    "╭━━━「 📜 𝐆ᴀᴍᴇ 𝐋ᴏɢs 」━━━╮\n✧ 📋 𝐀ʟʟ 𝐆ᴀᴍᴇ 𝐋ᴏɢs\n✧ 👤 𝐔sᴇʀ-ᴡɪsᴇ 𝐋ᴏɢs\n✧ 🎮 𝐆ᴀᴍᴇ-ᴡɪsᴇ 𝐋ᴏɢs\n✧ 📅 𝐓ᴏᴅᴀʏ's 𝐋ᴏɢs\n✧ 🔎 𝐒ᴇᴀʀᴄʜ 𝐋ᴏɢs\n✧ 📥 𝐄xᴘᴏʀᴛ 𝐋ᴏɢs\n╰━━━━━━━━━━━━━━━━━━━━╯"
)

SECTION_2_TEXT = (
    "╭━━━「 🔄 𝐑ᴇғʀᴇsʜ 」━━━╮\n✧ 🔄 𝐑ᴇғʀᴇsʜ 𝐁ᴏᴛ 𝐃ᴀᴛᴀ\n✧ 📊 𝐑ᴇғʀᴇsʜ 𝐒ᴛᴀᴛɪsᴛɪᴄs\n✧ 🎮 𝐑ᴇғʀᴇsʜ 𝐆ᴀᴍᴇs\n✧ 👥 𝐑ᴇғʀᴇsʜ 𝐔sᴇʀs\n✧ 🗂️ 𝐑ᴇғʀᴇsʜ 𝐂ᴀᴄʜᴇ\n╰━━━━━━━━━━━━━━━━━━━━╯\n\n"
    "╭━━━「 👥 𝐒ᴇᴛ 𝐆ᴀᴍᴇ 𝐆ʀᴏᴜᴘ 」━━━╮\n✧ ➕ 𝐀ᴅᴅ 𝐆ʀᴏᴜᴘ\n✧ 🔄 𝐂ʜᴀɴɢᴇ 𝐆ʀᴏᴜᴘ\n✧ 📋 𝐀ʟʟ 𝐆ʀᴏᴜᴘs\n✧ 🔎 𝐒ᴇᴀʀᴄʜ 𝐆ʀᴏᴜᴘ\n✧ ❌ 𝐑ᴇᴍᴏᴠᴇ 𝐆ʀᴏᴜᴘ\n✧ 🧪 𝐓ᴇsᴛ 𝐆ʀᴏᴜᴘ\n✧ 🔄 𝐑ᴇsᴇᴛ 𝐆ʀᴏᴜᴘ\n╰━━━━━━━━━━━━━━━━━━━━╯\n\n"
    "╭━━━「 👑 𝐌ᴀɴᴀɢᴇ 𝐀ᴅᴍɪɴs 」━━━╮\n✧ ➕ 𝐀ᴅᴅ 𝐀ᴅᴍɪɴ\n✧ ➖ 𝐑ᴇᴍᴏᴠᴇ 𝐀ᴅᴍɪɴ\n✧ 👥 𝐀ʟʟ 𝐀ᴅᴍɪɴs\n✧ 🔎 𝐒ᴇᴀʀᴄʜ 𝐀ᴅᴍɪɴ\n✧ 🔐 𝐀ᴅᴍɪɴ 𝐏ᴇʀᴍɪssɪᴏɴs\n✧ 📜 𝐀ᴅᴍɪɴ 𝐀ᴄᴛɪᴏɴ 𝐋ᴏɢs\n╰━━━━━━━━━━━━━━━━━━━━╯\n\n"
    "╭━━━「 🔐 𝐂ᴀᴘᴛᴄʜᴀ 」━━━╮\n✧ 🟢 𝐂ᴀᴘᴛᴄʜᴀ 𝐎ɴ\n✧ 🔴 𝐂ᴀᴘᴛᴄʜᴀ 𝐎ғғ\n✧ ⚙️ 𝐂ᴀᴘᴛᴄʜᴀ 𝐒ᴇᴛᴛɪɴɢs\n✧ 📊 𝐕ᴇʀɪғɪᴄᴀᴛɪᴏɴ 𝐒ᴛᴀᴛs\n✧ 📜 𝐕ᴇʀɪғɪᴄᴀᴛɪᴏɴ 𝐋ᴏɢs\n╰━━━━━━━━━━━━━━━━━━━━╯\n\n"
    "╭━━━「 🛠️ 𝐌ᴀɪɴᴛᴇɴᴀɴᴄᴇ 」━━━╮\n✧ 🟢 𝐌ᴀɪɴᴛᴇɴᴀɴᴄᴇ 𝐎ɴ\n✧ 🔴 𝐌ᴀɪɴᴛᴇɴᴀɴᴄᴇ 𝐎ғғ\n✧ 📝 𝐒ᴇᴛ 𝐌ᴇssᴀɢᴇ\n✧ 👁️ 𝐕ɪᴇᴡ 𝐌ᴇssᴀɢᴇ\n✧ 📊 𝐌ᴀɪɴᴛᴇɴᴀɴᴄᴇ 𝐒ᴛᴀᴛᴜs\n╰━━━━━━━━━━━━━━━━━━━━╯\n\n"
    "╭━━━「 📢 𝐁ʀᴏᴀᴅᴄᴀsᴛ 𝐀ʟʟ 」━━━╮\n✧ 📝 𝐒ᴇɴᴅ 𝐓ᴇxᴛ\n✧ 🖼️ 𝐒ᴇɴᴅ 𝐏ʜᴏᴛᴏ\n✧ 🎥 𝐒ᴇɴᴅ 𝐕ɪᴅᴇᴏ\n✧ 🔘 𝐀ᴅᴅ 𝐁ᴜᴛᴛᴏɴ\n✧ 👁️ 𝐏ʀᴇᴠɪᴇᴡ 𝐌ᴇssᴀɢᴇ\n✧ 📊 𝐁ʀᴏᴀᴅᴄᴀsᴛ 𝐒ᴛᴀᴛs\n✧ 📜 𝐁ʀᴏᴀᴅᴄᴀsᴛ 𝐇ɪsᴛᴏʀʏ\n╰━━━━━━━━━━━━━━━━━━━━╯"
)

SECTION_3_TEXT = (
    "╭━━━「 🔎 𝐔sᴇʀ 𝐃ᴇᴛᴀɪʟs 」━━━╮\n✧ 🆔 𝐒ᴇᴀʀᴄʜ 𝐁ʏ 𝐓ɢ 𝐈ᴅ\n✧ 👤 𝐒ᴇᴀʀᴄʜ 𝐁ʏ 𝐔sᴇʀɴᴀᴍᴇ\n✧ 📋 𝐔sᴇʀ 𝐏ʀᴏғɪʟᴇ\n✧ 💎 𝐔sᴇʀ 𝐏ᴏɪɴᴛs\n✧ 🎁 𝐑ᴇғᴇʀʀᴀʟ 𝐃ᴇᴛᴀɪʟs\n✧ 📅 𝐉ᴏɪɴ 𝐃ᴀᴛᴇ\n✧ 📜 𝐔sᴇʀ 𝐇ɪsᴛᴏʀʏ\n╰━━━━━━━━━━━━━━━━━━━━╯\n\n"
    "╭━━━「 👥 𝐅ᴜʟʟ 𝐔sᴇʀs 」━━━╮\n✧ 📋 𝐀ʟʟ 𝐔sᴇʀs\n✧ 🟢 𝐀ᴄᴛɪᴠᴇ 𝐔sᴇʀs\n✧ 🔴 𝐈ɴᴀᴄᴛɪᴠᴇ 𝐔sᴇʀs\n✧ 🆕 𝐍ᴇᴡ 𝐔sᴇʀs\n✧ 📅 𝐓ᴏᴅᴀʏ 𝐔sᴇʀs\n✧ 📊 𝐔sᴇʀ 𝐒ᴛᴀᴛɪsᴛɪᴄs\n✧ 📥 𝐄xᴘᴏʀᴛ 𝐔sᴇʀs\n╰━━━━━━━━━━━━━━━━━━━━╯\n\n"
    "╭━━━「 💰 𝐀ᴅᴅ / 𝐂ᴜᴛ 𝐏ᴏɪɴᴛs 」━━━╮\n✧ ➕ 𝐀ᴅᴅ 𝐏ᴏɪɴᴛs\n✧ ➖ 𝐂ᴜᴛ 𝐏ᴏɪɴᴛs\n✧ 🔎 𝐒ᴇᴀʀᴄʜ 𝐔sᴇʀ\n✧ 💎 𝐂ᴜʀʀᴇɴᴛ 𝐏ᴏɪɴᴛs\n✧ 📝 𝐄ɴᴛᴇʀ 𝐀ᴍᴏᴜɴᴛ\n✧ 🗒️ 𝐒ᴇᴛ 𝐑ᴇᴀsᴏɴ\n✧ ✅ 𝐂ᴏɴғɪʀᴍ 𝐀ᴄᴛɪᴏɴ\n✧ 📜 𝐏ᴏɪɴᴛs 𝐇ɪsᴛᴏʀʏ\n╰━━━━━━━━━━━━━━━━━━━━╯\n\n"
    "╭━━━「 🔄 𝐑ᴇsᴇᴛ 𝐔sᴇʀ 𝐏ᴏɪɴᴛs 」━━━╮\n✧ 🔎 𝐒ᴇᴀʀᴄʜ 𝐔sᴇʀ\n✧ 👤 𝐔sᴇʀ 𝐃ᴇᴛᴀɪʟs\n✧ 💎 𝐂ᴜʀʀᴇɴᴛ 𝐏ᴏɪɴᴛs\n✧ ⚠️ 𝐑ᴇsᴇᴛ 𝐏ᴏɪɴᴛs\n✧ ✅ 𝐂ᴏɴғɪʀᴍ 𝐑ᴇsᴇᴛ\n✧ 📜 𝐑ᴇsᴇᴛ 𝐇ɪsᴛᴏʀʏ\n╰━━━━━━━━━━━━━━━━━━━━╯\n\n"
    "╭━━━「 ⚠️ 𝐑ᴇsᴇᴛ 𝐀ʟʟ 𝐏ᴏɪɴᴛs 」━━━╮\n✧ 👥 𝐓ᴏᴛᴀʟ 𝐔sᴇʀs\n✧ 💎 𝐓ᴏᴛᴀʟ 𝐏ᴏɪɴᴛs\n✧ 📊 𝐏ᴏɪɴᴛs 𝐒ᴜᴍᴍᴀʀʏ\n✧ ⚠️ 𝐑ᴇsᴇᴛ 𝐏ʀᴇᴠɪᴇᴡ\n✧ 🔐 𝐀ᴅᴍɪɴ 𝐂ᴏɴғɪʀᴍᴀᴛɪᴏɴ\n✧ 📜 𝐑ᴇsᴇᴛ 𝐋ᴏɢs\n╰━━━━━━━━━━━━━━━━━━━━╯\n\n"
    "╭━━━「 🔒 𝐋ᴏᴄᴋ / 𝐔ɴʟᴏᴄᴋ 」━━━╮\n✧ 🔎 𝐒ᴇᴀʀᴄʜ 𝐔sᴇʀ\n✧ 🔒 𝐋ᴏᴄᴋ 𝐔sᴇʀ\n✧ 🔓 𝐔ɴʟᴏᴄᴋ 𝐔sᴇʀ\n✧ 📝 𝐒ᴇᴛ 𝐑ᴇᴀsᴏɴ\n✧ 📋 𝐋ᴏᴄᴋᴇᴅ 𝐔sᴇʀs\n✧ 📜 𝐀ᴄᴄᴇss 𝐇ɪsᴛᴏʀʏ\n╰━━━━━━━━━━━━━━━━━━━━╯\n\n"
    "╭━━━「 🚫 𝐁ᴀɴ / 𝐔ɴʙᴀɴ 」━━━╮\n✧ 🔎 𝐒ᴇᴀʀᴄʜ 𝐔sᴇʀ\n✧ 🚫 𝐁ᴀɴ 𝐔sᴇʀ\n✧ 🔓 𝐔ɴʙᴀɴ 𝐔sᴇʀ\n✧ 📋 𝐀ʟʟ 𝐁ᴀɴɴᴇᴅ 𝐔sᴇʀs\n✧ 📝 𝐁ᴀɴ 𝐑ᴇᴀsᴏɴ\n✧ 📜 𝐁ᴀɴ 𝐇ɪsᴛᴏʀʏ\n╰━━━━━━━━━━━━━━━━━━━━╯"
)

SECTION_4_TEXT = (
    "╭━━━「 🌧️ 𝐑ᴀɪɴ 𝐁ᴏɴᴜs 」━━━╮\n✧ 🟢 𝐑ᴀɪɴ 𝐁ᴏɴᴜs 𝐎ɴ\n✧ 🔴 𝐑ᴀɪɴ 𝐁ᴏɴᴜs 𝐎ғғ\n✧ 💎 𝐒ᴇᴛ 𝐏ᴏɪɴᴛs\n✧ 👥 𝐌ᴀx 𝐔sᴇʀs\n✧ ⏱️ 𝐒ᴇᴛ 𝐈ɴᴛᴇʀᴠᴀʟ\n✧ 🎁 𝐒ᴇɴᴅ 𝐁ᴏɴᴜs\n✧ 📜 𝐁ᴏɴᴜs 𝐇ɪsᴛᴏʀʏ\n╰━━━━━━━━━━━━━━━━━━━━╯\n\n"
    "╭━━━「 🎁 𝐑ᴇғᴇʀ & 𝐃ᴀɪʟʏ 」━━━╮\n✧ 👥 𝐑ᴇғᴇʀ 𝐒ᴇᴛᴛɪɴɢs\n✧ 💎 𝐑ᴇғᴇʀ 𝐏ᴏɪɴᴛs\n✧ 🎁 𝐃ᴀɪʟʏ 𝐁ᴏɴᴜs\n✧ 💰 𝐃ᴀɪʟʏ 𝐏ᴏɪɴᴛs\n✧ ⏳ 𝐁ᴏɴᴜs 𝐈ɴᴛᴇʀᴠᴀʟ\n✧ 📊 𝐑ᴇғᴇʀ 𝐒ᴛᴀᴛs\n✧ 📜 𝐁ᴏɴᴜs 𝐇ɪsᴛᴏʀʏ\n╰━━━━━━━━━━━━━━━━━━━━╯\n\n"
    "╭━━━「 📋 𝐓ᴀsᴋ 𝐌ᴀɴᴀɢᴇʀ 」━━━╮\n✧ ➕ 𝐀ᴅᴅ 𝐍ᴇᴡ 𝐓ᴀsᴋ\n✧ 📋 𝐀ʟʟ 𝐓ᴀsᴋs\n✧ ✏️ 𝐄ᴅɪᴛ 𝐓ᴀsᴋ\n✧ 🗑️ 𝐃ᴇʟᴇᴛᴇ 𝐓ᴀsᴋ\n✧ ⏳ 𝐏ᴇɴᴅɪɴɢ 𝐓ᴀsᴋs\n✧ ✅ 𝐀ᴘᴘʀᴏᴠᴇ 𝐓ᴀsᴋ\n✧ ❌ 𝐑ᴇᴊᴇᴄᴛ 𝐓ᴀsᴋ\n✧ 📊 𝐓ᴀsᴋ 𝐒ᴛᴀᴛs\n✧ 📜 𝐓ᴀsᴋ 𝐇ɪsᴛᴏʀʏ\n╰━━━━━━━━━━━━━━━━━━━━╯\n\n"
    "╭━━━「 🎟️ 𝐀ᴅᴅ 𝐆ɪꜰᴛ 𝐂ᴏᴅᴇ 」━━━╮\n✧ 📝 𝐒ᴇᴛ 𝐆ɪꜰᴛ 𝐍ᴀᴍᴇ\n✧ 🎫 𝐆ᴇɴᴇʀᴀᴛᴇ 𝐂ᴏᴅᴇ\n✧ 👥 𝐌ᴀx 𝐑ᴇᴅᴇᴇᴍ 𝐔sᴇʀs\n✧ 💎 𝐏ᴏɪɴᴛs 𝐏ᴇʀ 𝐔sᴇʀ\n✧ ⏳ 𝐒ᴇᴛ 𝐄xᴘɪʀʏ\n✧ 🔢 𝐒ᴇᴛ 𝐑ᴇᴅᴇᴇᴍ 𝐋ɪᴍɪᴛ\n✧ 👁️ 𝐏ʀᴇᴠɪᴇᴡ 𝐆ɪꜰᴛ\n✧ ✅ 𝐂ʀᴇᴀᴛᴇ 𝐆ɪꜰᴛ\n╰━━━━━━━━━━━━━━━━━━━━╯\n\n"
    "╭━━━「 🎫 𝐀ᴄᴛɪᴠᴇ 𝐂ᴏᴅᴇs 」━━━╮\n✧ 📋 𝐀ʟʟ 𝐀ᴄᴛɪᴠᴇ 𝐂ᴏᴅᴇs\n✧ 🔎 𝐒ᴇᴀʀᴄʜ 𝐂ᴏᴅᴇ\n✧ 👥 𝐑ᴇᴅᴇᴇᴍᴇᴅ 𝐔sᴇʀs\n✧ 💎 𝐂ᴏᴅᴇ 𝐏ᴏɪɴᴛs\n✧ ⏳ 𝐂ᴏᴅᴇ 𝐄xᴘɪʀʏ\n✧ 📊 𝐑ᴇᴅᴇᴇᴍ 𝐒ᴛᴀᴛs\n╰━━━━━━━━━━━━━━━━━━━━╯\n\n"
    "╭━━━「 🗑️ 𝐃ᴇʟ 𝐆ɪꜰᴛ 𝐂ᴏᴅᴇ 」━━━╮\n✧ 🔎 𝐒ᴇᴀʀᴄʜ 𝐂ᴏᴅᴇ\n✧ 📋 𝐒ᴇʟᴇᴄᴛ 𝐂ᴏᴅᴇ\n✧ 👁️ 𝐕ɪᴇᴡ 𝐂ᴏᴅᴇ 𝐃ᴇᴛᴀɪʟs\n✧ 🗑️ 𝐃ᴇʟᴇᴛᴇ 𝐂ᴏᴅᴇ\n✧ ⚠️ 𝐂ᴏɴғɪʀᴍ 𝐃ᴇʟᴇᴛɪᴏɴ\n✧ 📜 𝐃ᴇʟᴇᴛᴇ 𝐇ɪsᴛᴏʀʏ\n╰━━━━━━━━━━━━━━━━━━━━╯"
)

SECTION_5_TEXT = (
    "╭━━━「 🎁 𝐖ᴇʟᴄᴏᴍᴇ 𝐁ᴏɴᴜs 」━━━╮\n✧ 🟢 𝐖ᴇʟᴄᴏᴍᴇ 𝐁ᴏɴᴜs 𝐎ɴ\n✧ 🔴 𝐖ᴇʟᴄᴏᴍᴇ 𝐁ᴏɴᴜs 𝐎ғғ\n✧ 💎 𝐒ᴇᴛ 𝐁ᴏɴᴜs 𝐏ᴏɪɴᴛs\n✧ 👥 𝐍ᴇᴡ 𝐔sᴇʀ 𝐋ɪᴍɪᴛ\n✧ ⏳ 𝐒ᴇᴛ 𝐁ᴏɴᴜs 𝐄xᴘɪʀʏ\n✧ 📊 𝐁ᴏɴᴜs 𝐒ᴛᴀᴛs\n✧ 📜 𝐁ᴏɴᴜs 𝐇ɪsᴛᴏʀʏ\n╰━━━━━━━━━━━━━━━━━━━━╯\n\n"
    "╭━━━「 📈 𝐇ᴏᴜsᴇ 𝐏&𝐋 𝐑ᴇᴘᴏʀᴛ 」━━━╮\n✧ 📊 𝐓ᴏᴛᴀʟ 𝐏ᴏɪɴᴛs 𝐃ɪsᴛʀɪʙᴜᴛᴇᴅ\n✧ 🎁 𝐓ᴏᴛᴀʟ 𝐁ᴏɴᴜs 𝐆ɪᴠᴇɴ\n✧ 👥 𝐀ᴄᴛɪᴠᴇ 𝐔sᴇʀ 𝐂ᴏᴜɴᴛ\n✧ 🎮 𝐆ᴀᴍᴇ 𝐀ᴄᴛɪᴠɪᴛʏ\n✧ 📅 𝐃ᴀɪʟʏ 𝐑ᴇᴘᴏʀᴛ\n✧ 📆 𝐌ᴏɴᴛʜʟʏ 𝐑ᴇᴘᴏʀᴛ\n✧ 📥 𝐄xᴘᴏʀᴛ 𝐑ᴇᴘᴏʀᴛ\n╰━━━━━━━━━━━━━━━━━━━━╯\n\n"
    "╭━━━「 🏆 𝐓ᴏᴘ 𝐖ɪɴɴᴇʀs 」━━━╮\n✧ 🥇 𝐓ᴏᴘ 𝟏𝟎 𝐔sᴇʀs\n✧ 🥈 𝐓ᴏᴘ 𝟐𝟎 𝐔sᴇʀs\n✧ 💎 𝐓ᴏᴘ 𝐏ᴏɪɴᴛs 𝐇ᴏʟᴅᴇʀs\n✧ 🎮 𝐓ᴏᴘ 𝐆ᴀᴍᴇ 𝐏ʟᴀʏᴇʀs\n✧ 📅 𝐃ᴀɪʟʏ 𝐋ᴇᴀᴅᴇʀʙᴏᴀʀᴅ\n✧ 📆 𝐖ᴇᴇᴋʟʏ 𝐋ᴇᴀᴅᴇʀʙᴏᴀʀᴅ\n✧ 🏆 𝐎ᴠᴇʀᴀʟʟ 𝐋ᴇᴀᴅᴇʀʙᴏᴀʀᴅ\n╰━━━━━━━━━━━━━━━━━━━━╯\n\n"
    "╭━━━「 📢 𝐆ʀᴏᴜᴘ 𝐍ᴏᴛɪᴄᴇ 」━━━╮\n✧ 📝 𝐒ᴇᴛ 𝐍ᴇᴡ 𝐍ᴏᴛɪᴄᴇ\n✧ ✏️ 𝐄ᴅɪᴛ 𝐍ᴏᴛɪᴄᴇ\n✧ 🖼️ 𝐍ᴏᴛɪᴄᴇ 𝐏ʜᴏᴛᴏ\n✧ 🔘 𝐍ᴏᴛɪᴄᴇ 𝐁ᴜᴛᴛᴏɴ\n✧ 👁️ 𝐏ʀᴇᴠɪᴇᴡ 𝐍ᴏᴛɪᴄᴇ\n✧ 📤 𝐏ᴜʙʟɪsʜ 𝐍ᴏᴛɪᴄᴇ\n✧ 🗑️ 𝐃ᴇʟᴇᴛᴇ 𝐍ᴏᴛɪᴄᴇ\n✧ 📜 𝐍ᴏᴛɪᴄᴇ 𝐇ɪsᴛᴏʀʏ\n╰━━━━━━━━━━━━━━━━━━━━╯\n\n"
    "╭━━━「 🗑️ 𝐃ᴇʟᴇᴛᴇ 𝐔sᴇʀ 」━━━╮\n✧ 🔎 𝐒ᴇᴀʀᴄʜ 𝐔sᴇʀ\n✧ 🆔 𝐄ɴᴛᴇʀ 𝐓ɢ 𝐈ᴅ\n✧ 👤 𝐕ɪᴇᴡ 𝐔sᴇʀ 𝐃ᴇᴛᴀɪʟs\n✧ 📦 𝐄xᴘᴏʀᴛ 𝐔sᴇʀ 𝐃ᴀᴛᴀ\n✧ ⚠️ 𝐃ᴇᴀᴄᴛɪᴠᴀᴛᴇ 𝐀ᴄᴄᴏᴜɴᴛ\n✧ 🗑️ 𝐑ᴇǫᴜᴇsᴛ 𝐃ᴀᴛᴀ 𝐃ᴇʟᴇᴛɪᴏɴ\n✧ 🔐 𝐀ᴅᴍɪɴ 𝐂ᴏɴғɪʀᴍᴀᴛɪᴏɴ\n✧ 📜 𝐃ᴇʟᴇᴛɪᴏɴ 𝐋ᴏɢs\n╰━━━━━━━━━━━━━━━━━━━━╯\n\n"
    "╭━━━「 ❌ 𝐂ʟᴏsᴇ 」━━━╮\n✧ 🏠 𝐁ᴀᴄᴋ 𝐓ᴏ 𝐌ᴀɪɴ 𝐏ᴀɴᴇʟ\n✧ ❌ 𝐂ʟᴏsᴇ 𝐀ᴅᴍɪɴ 𝐏ᴀɴᴇʟ\n╰━━━━━━━━━━━━━━━━━━━━╯"
)


def section_action_kb(sec_num):
    kb = InlineKeyboardMarkup(row_width=2)
    if sec_num == 1:
        kb.add(
            InlineKeyboardButton(text="🟢 𝐄ɴᴀʙʟᴇ 𝐀ʟʟ", callback_data="act_games_on"),
            InlineKeyboardButton(text="🔴 𝐃ɪsᴀʙʟᴇ 𝐀ʟʟ", callback_data="act_games_off"),
        )
        kb.add(InlineKeyboardButton(text="🔵 📊 𝐆ᴀᴍᴇ 𝐒ᴛᴀᴛɪsᴛɪᴄs", callback_data="act_stats"))
    elif sec_num == 2:
        kb.add(
            InlineKeyboardButton(text="🟢 👥 𝐒ᴇᴛ 𝐆ʀᴏᴜᴘ", callback_data="act_set_group"),
            InlineKeyboardButton(text="🟡 🔄 𝐅ᴏʀᴄᴇ 𝐉ᴏɪɴ 𝐓ᴏɢɢʟᴇ", callback_data="act_fj_toggle"),
        )
        kb.add(
            InlineKeyboardButton(text="🔵 ➕ 𝐀ᴅᴅ 𝐂ʜᴀɴɴᴇʟ (1–3)", callback_data="act_add_chan"),
            InlineKeyboardButton(text="🟣 📊 𝐒ᴛᴀᴛɪsᴛɪᴄs", callback_data="act_stats"),
        )
    elif sec_num == 3:
        kb.add(
            InlineKeyboardButton(text="🟢 ➕ 𝐀ᴅᴅ 𝐏ᴏɪɴᴛs", callback_data="act_add_pts"),
            InlineKeyboardButton(text="🔴 ➖ 𝐂ᴜᴛ 𝐏ᴏɪɴᴛs", callback_data="act_cut_pts"),
        )
        kb.add(InlineKeyboardButton(text="🔵 📋 𝐀ʟʟ 𝐔sᴇʀs", callback_data="act_all_users"))
    elif sec_num == 4:
        kb.add(
            InlineKeyboardButton(text="🟢 🌧️ 𝐑ᴀɪɴ 𝐁ᴏɴᴜs 𝐓ᴏɢɢʟᴇ", callback_data="act_rain_toggle"),
            InlineKeyboardButton(text="🟡 🎫 𝐂ʀᴇᴀᴛᴇ 𝐆ɪꜰᴛ 𝐂ᴏᴅᴇ", callback_data="act_gift_create"),
        )
    elif sec_num == 5:
        kb.add(
            InlineKeyboardButton(text="🟢 🎁 𝐖ᴇʟᴄᴏᴍᴇ 𝐁ᴏɴᴜs 𝐓ᴏɢɢʟᴇ", callback_data="act_wel_toggle"),
            InlineKeyboardButton(text="🔵 📢 𝐒ᴇᴛ 𝐆ʀᴏᴜᴘ 𝐍ᴏᴛɪᴄᴇ", callback_data="act_set_notice"),
        )
    kb.add(InlineKeyboardButton(text="🟠 🔙 𝐁ᴀᴄᴋ 𝐓ᴏ 𝐀ᴅᴍɪɴ", callback_data="adm_back"))
    return kb


@bot.message_handler(commands=["start", "panel"])
def cmd_start(message):
    uid = message.from_user.id
    u = ensure_user(uid, message.from_user.username, message.from_user.first_name)
    if u.get("blocked"):
        bot.reply_to(message, "🚫 𝐀ᴄᴄᴏᴜɴᴛ 𝐁ᴀɴɴᴇᴅ.")
        return
    if not check_force_join(uid):
        bot.send_message(
            message.chat.id,
            "╭━━━「 📢 𝐉ᴏɪɴ 𝐎ᴜʀ 𝐂ʜᴀɴɴᴇʟs 」━━━╮\n𝐏ʟᴇᴀsᴇ ᴊᴏɪɴ ᴛʜᴇ ᴄʜᴀɴɴᴇʟs ʙᴇʟᴏᴡ.\n╰━━━━━━━━━━━━━━━━━━━━━━━━━━╯",
            reply_markup=force_join_kb(),
        )
        return

    if is_group_chat(message):
        bot.send_message(message.chat.id, group_top_card_text(uid, message.from_user.first_name), parse_mode="Markdown")

    bot.send_message(message.chat.id, "⚡", reply_markup=bottom_menu_kb(uid))


@bot.message_handler(commands=["seturl"])
def cmd_seturl(message):
    global PANEL_URL
    if not is_admin(message.from_user.id):
        bot.reply_to(message, "⛔ 𝐀ᴅᴍɪɴ 𝐎ɴʟʏ.")
        return
    parts = message.text.split(maxsplit=1)
    if len(parts) < 2 or not parts[1].strip().startswith("https://"):
        bot.reply_to(message, "𝐔sᴇ: `/seturl https://your-link/panel`", parse_mode="Markdown")
        return
    PANEL_URL = parts[1].strip()
    set_setting("panel_url", PANEL_URL)
    log_admin(message.from_user.id, f"Set URL: {PANEL_URL}")
    bot.reply_to(message, f"✅ 𝐔𝐑𝐋 𝐒ᴀᴠᴇᴅ:\n`{PANEL_URL}`", parse_mode="Markdown", reply_markup=bottom_menu_kb(message.from_user.id))


@bot.message_handler(func=lambda m: bool(m.text))
def on_text(message):
    uid = message.from_user.id
    txt = message.text.strip()
    ensure_user(uid, message.from_user.username, message.from_user.first_name)

    if uid in PENDING_GIFT:
        PENDING_GIFT.remove(uid)
        ok, info = redeem_gift(uid, txt)
        bot.reply_to(message, f"{'🟢 ✅' if ok else '🔴 ⚠️'} {info}", reply_markup=bottom_menu_kb(uid))
        return

    if uid in PENDING_ADD_PTS and is_admin(uid):
        PENDING_ADD_PTS.remove(uid)
        parts = txt.split()
        if len(parts) >= 2:
            try:
                t_uid, pts = int(parts[0]), float(parts[1])
                ensure_user(t_uid)
                nb = adjust_points(t_uid, pts, f"Admin Add by {uid}")
                log_admin(uid, f"Add {pts} to {t_uid}")
                bot.reply_to(message, f"🟢 ✅ 𝐔sᴇʀ `{t_uid}` 𝐍ᴏᴡ: `{nb:.2f}`", parse_mode="Markdown")
                return
            except Exception:
                pass
        bot.reply_to(message, "𝐔sᴇ: `<user_id> <points>`")
        return

    if uid in PENDING_CUT_PTS and is_admin(uid):
        PENDING_CUT_PTS.remove(uid)
        parts = txt.split()
        if len(parts) >= 2:
            try:
                t_uid, pts = int(parts[0]), abs(float(parts[1]))
                ensure_user(t_uid)
                nb = adjust_points(t_uid, -pts, f"Admin Cut by {uid}")
                log_admin(uid, f"Cut {pts} from {t_uid}")
                bot.reply_to(message, f"🔴 ✅ 𝐔sᴇʀ `{t_uid}` 𝐍ᴏᴡ: `{nb:.2f}`", parse_mode="Markdown")
                return
            except Exception:
                pass
        bot.reply_to(message, "𝐔sᴇ: `<user_id> <points>`")
        return

    if uid in PENDING_ADD_CHAN and is_admin(uid):
        PENDING_ADD_CHAN.remove(uid)
        chans = get_channels()
        if len(chans) >= 3:
            bot.reply_to(message, "⚠️ 𝐌ᴀx 3 ᴄʜᴀɴɴᴇʟs ᴀʟʟᴏᴡᴇᴅ (4ᴛʜ sᴋɪᴘᴘᴇᴅ).")
            return
        parts = [p.strip() for p in txt.split("|")]
        chans.append({
            "title": parts[0] if len(parts) > 0 and parts[0] else f"𝐂ʜᴀɴɴᴇʟ {len(chans)+1}",
            "url": parts[1] if len(parts) > 1 and parts[1] else "https://t.me/telegram",
            "chat_id": parts[2] if len(parts) > 2 and parts[2] else "",
        })
        save_channels(chans)
        bot.reply_to(message, "🟢 ✅ 𝐂ʜᴀɴɴᴇʟ 𝐒ᴀᴠᴇᴅ (𝐌ᴀx 3).")
        return

    if uid in PENDING_GROUP and is_admin(uid):
        PENDING_GROUP.remove(uid)
        set_setting("game_group", txt)
        bot.reply_to(message, f"🟢 ✅ 𝐆ᴀᴍᴇ 𝐆ʀᴏᴜᴘ: `{txt}`", parse_mode="Markdown")
        return

    if uid in PENDING_NOTICE and is_admin(uid):
        PENDING_NOTICE.remove(uid)
        set_setting("group_notice", txt)
        bot.reply_to(message, "🟢 ✅ 𝐆ʀᴏᴜᴘ 𝐍ᴏᴛɪᴄᴇ 𝐒ᴀᴠᴇᴅ.")
        return

    if uid in PENDING_GIFT_CREATE and is_admin(uid):
        PENDING_GIFT_CREATE.remove(uid)
        parts = txt.split()
        if len(parts) >= 2:
            code = parts[0].upper()
            pts = float(parts[1])
            mx = int(parts[2]) if len(parts) > 2 else 50
            c = get_conn()
            c.execute("INSERT OR REPLACE INTO gift_codes (code, points, max_uses, used_count, active) VALUES (?, ?, ?, 0, 1)", (code, pts, mx))
            c.commit()
            c.close()
            bot.reply_to(message, f"🟢 ✅ 𝐆ɪꜰᴛ 𝐂ᴏᴅᴇ `{code}` (+{pts}, 𝐌ᴀx {mx})", parse_mode="Markdown")
            return
        bot.reply_to(message, "𝐔sᴇ: `<CODE> <POINTS> [MAX_USERS]`")
        return

    if txt in ("🟢 🚀 𝐋ᴀᴜɴᴄʜ 𝐀ʀᴇɴᴀ 𝐏ᴀɴᴇʟ", "🔵 🎮 𝐏ʟᴀʏ 𝐆ᴀᴍᴇs"):
        web_url = build_panel_url(uid)
        if not web_url:
            bot.reply_to(message, "⏳ 𝐏ᴀɴᴇʟ 𝐔𝐑𝐋 ɴᴏᴛ ʀᴇᴀᴅʏ. 𝐔sᴇ `/seturl https://your-render-url/panel`", parse_mode="Markdown")
            return
        kb = InlineKeyboardMarkup()
        kb.add(InlineKeyboardButton(text="🟢 🚀 𝐎ᴘᴇɴ 𝐀ɴɪᴍᴀᴛᴇᴅ 𝐆ᴀᴍᴇ 𝐏ᴀɴᴇʟ", web_app=WebAppInfo(url=web_url)))
        bot.reply_to(message, "🎮", reply_markup=kb)
    elif txt == "🟣 👤 𝐌ʏ 𝐀ᴄᴄᴏᴜɴᴛ":
        u = ensure_user(uid, message.from_user.username, message.from_user.first_name)
        bot.reply_to(
            message,
            f"╭━━━「 👤 𝐌ʏ 𝐀ᴄᴄᴏᴜɴᴛ 」━━━╮\n"
            f"🆔 𝐔sᴇʀ 𝐈𝐃: `{u['user_id']}`\n"
            f"👤 𝐍ᴀᴍᴇ: `{u['first_name']}`\n"
            f"💎 𝐃ᴇᴍᴏ 𝐏ᴏɪɴᴛs: `{float(u['demo_points']):.2f}`\n"
            f"🎮 𝐆ᴀᴍᴇs 𝐏ʟᴀʏᴇᴅ: `{u['games_played']}`\n"
            f"📅 𝐉ᴏɪɴᴇᴅ: `{u['joined_at']}`\n"
            f"╰━━━━━━━━━━━━━━━━━━━━╯",
            parse_mode="Markdown",
        )
    elif txt == "🟡 🎁 𝐃ᴀɪʟʏ 𝐁ᴏɴᴜs":
        u = ensure_user(uid, message.from_user.username, message.from_user.first_name)
        now_ts = int(time.time())
        if now_ts - int(u.get("last_bonus_ts") or 0) < 86400:
            bot.reply_to(message, "🟡 ⏳ 𝐃ᴀɪʟʏ 𝐁ᴏɴᴜs 𝐀ʟʀᴇᴀᴅʏ 𝐂ʟᴀɪᴍᴇᴅ 𝐓ᴏᴅᴀʏ.")
            return
        amt = float(get_setting("daily_bonus_amt", "10.0"))
        nb = adjust_points(uid, amt, "Daily Bonus")
        c = get_conn()
        c.execute("UPDATE users SET bonus_claimed = bonus_claimed + 1, last_bonus_ts = ? WHERE user_id = ?", (now_ts, uid))
        c.commit()
        c.close()
        bot.reply_to(message, f"🟢 🎁 `+{amt:.2f}` 𝐃ᴇᴍᴏ 𝐏ᴏɪɴᴛs | 💎 `{nb:.2f}`", parse_mode="Markdown")
    elif txt == "🟠 🎟️ 𝐆ɪꜰᴛ 𝐂ᴏᴅᴇs":
        PENDING_GIFT.add(uid)
        bot.reply_to(message, "🟠 🎟️ 𝐒ᴇɴᴅ 𝐆ɪꜰᴛ 𝐂ᴏᴅᴇ (ᴇ.ɢ. `NIGHT2026`):", parse_mode="Markdown")
    elif txt == "🔵 🥇 𝐋ᴇᴀᴅᴇʀʙᴏᴀʀᴅ":
        top = get_leaderboard(10)
        medals = ["🥇", "🥈", "🥉"] + ["🏅"] * 7
        lines = [f"{medals[i]} *{r['first_name']}* ➜ `{float(r['demo_points']):.2f}`" for i, r in enumerate(top)]
        bot.reply_to(message, "╭━━━「 🏆 𝐓ᴏᴘ 𝐖ɪɴɴᴇʀs 」━━━╮\n" + "\n".join(lines) + "\n╰━━━━━━━━━━━━━━━━━━━━╯", parse_mode="Markdown")
    elif txt == "🔴 👑 𝐀ᴅᴍɪɴ 𝐏ᴀɴᴇʟ":
        if not is_admin(uid):
            bot.reply_to(message, "🔴 ⛔ 𝐀ᴅᴍɪɴ 𝐎ɴʟʏ.")
            return
        bot.send_message(
            message.chat.id,
            "╭━━━「 👑 𝐂ᴏᴍᴘʟᴇᴛᴇ 𝐀ᴅᴍɪɴ 𝐏ᴀɴᴇʟ 」━━━╮\n𝐒ᴇʟᴇᴄᴛ 𝐒ᴇᴄᴛɪᴏɴ (1–5):\n╰━━━━━━━━━━━━━━━━━━━━━━━━━━━╯",
            parse_mode="Markdown",
            reply_markup=admin_sections_kb(),
        )
@bot.callback_query_handler(func=lambda c: True)
def on_cb(call):
    uid = call.from_user.id
    data = call.data
    bot.answer_callback_query(call.id)

    if data == "check_join":
        if check_force_join(uid):
            bot.send_message(call.message.chat.id, "🟢 ✅", reply_markup=bottom_menu_kb(uid))
        else:
            bot.send_message(call.message.chat.id, "🔴 ⚠️ 𝐉ᴏɪɴ 𝐂ʜᴀɴɴᴇʟs 𝐅ɪʀsᴛ.", reply_markup=force_join_kb())
        return

    if not is_admin(uid):
        bot.send_message(call.message.chat.id, "🔴 ⛔ 𝐀ᴅᴍɪɴ 𝐎ɴʟʏ.")
        return

    sec_texts = {"adm_sec_1": (1, SECTION_1_TEXT), "adm_sec_2": (2, SECTION_2_TEXT), "adm_sec_3": (3, SECTION_3_TEXT), "adm_sec_4": (4, SECTION_4_TEXT), "adm_sec_5": (5, SECTION_5_TEXT)}
    if data in sec_texts:
        num, txt = sec_texts[data]
        bot.send_message(call.message.chat.id, txt, reply_markup=section_action_kb(num))
    elif data == "adm_back":
        bot.send_message(call.message.chat.id, "╭━━━「 👑 𝐂ᴏᴍᴘʟᴇᴛᴇ 𝐀ᴅᴍɪɴ 𝐏ᴀɴᴇʟ 」━━━╮\n𝐒ᴇʟᴇᴄᴛ 𝐒ᴇᴄᴛɪᴏɴ (1–5):\n╰━━━━━━━━━━━━━━━━━━━━━━━━━━━╯", parse_mode="Markdown", reply_markup=admin_sections_kb())
    elif data == "adm_close":
        bot.delete_message(call.message.chat.id, call.message.message_id)
    elif data == "act_games_on":
        set_setting("all_games_enabled", "ON")
        bot.send_message(call.message.chat.id, "🟢 ✅ 𝐀ʟʟ 𝐆ᴀᴍᴇs 𝐄ɴᴀʙʟᴇᴅ.")
    elif data == "act_games_off":
        set_setting("all_games_enabled", "OFF")
        bot.send_message(call.message.chat.id, "🔴 ✅ 𝐀ʟʟ 𝐆ᴀᴍᴇs 𝐃ɪsᴀʙʟᴇᴅ.")
    elif data == "act_stats":
        st = get_stats()
        bot.send_message(call.message.chat.id, f"🔵 📊 𝐔sᴇʀs: `{st['total_users']}` | 𝐆ᴀᴍᴇs: `{st['total_games']}` | 𝐏ᴛs: `{st['total_points']:.2f}`", parse_mode="Markdown")
    elif data == "act_set_group":
        PENDING_GROUP.add(uid)
        bot.send_message(call.message.chat.id, "🟢 𝐒ᴇɴᴅ 𝐆ᴀᴍᴇ 𝐆ʀᴏᴜᴘ `@username` ᴏʀ 𝐈𝐃:")
    elif data == "act_fj_toggle":
        nxt = "ON" if get_setting("force_join", "OFF") != "ON" else "OFF"
        set_setting("force_join", nxt)
        bot.send_message(call.message.chat.id, f"🟡 𝐅ᴏʀᴄᴇ 𝐉ᴏɪɴ: *{nxt}*", parse_mode="Markdown")
    elif data == "act_add_chan":
        PENDING_ADD_CHAN.add(uid)
        bot.send_message(call.message.chat.id, "🔵 𝐒ᴇɴᴅ (𝐌ᴀx 3, 4ᴛʜ sᴋɪᴘᴘᴇᴅ): `Title | https://t.me/link | @chat_or_id`", parse_mode="Markdown")
    elif data == "act_add_pts":
        PENDING_ADD_PTS.add(uid)
        bot.send_message(call.message.chat.id, "🟢 𝐒ᴇɴᴅ: `<user_id> <points>`", parse_mode="Markdown")
    elif data == "act_cut_pts":
        PENDING_CUT_PTS.add(uid)
        bot.send_message(call.message.chat.id, "🔴 𝐒ᴇɴᴅ: `<user_id> <points>`", parse_mode="Markdown")
    elif data == "act_all_users":
        st = get_stats()
        bot.send_message(call.message.chat.id, f"🔵 👥 𝐓ᴏᴛᴀʟ 𝐔sᴇʀs: `{st['total_users']}`", parse_mode="Markdown")
    elif data == "act_rain_toggle":
        nxt = "ON" if get_setting("rain_bonus_on", "OFF") != "ON" else "OFF"
        set_setting("rain_bonus_on", nxt)
        bot.send_message(call.message.chat.id, f"🟢 🌧️ 𝐑ᴀɪɴ 𝐁ᴏɴᴜs: *{nxt}*", parse_mode="Markdown")
    elif data == "act_gift_create":
        PENDING_GIFT_CREATE.add(uid)
        bot.send_message(call.message.chat.id, "🟡 𝐒ᴇɴᴅ: `<CODE> <POINTS> [MAX_USERS]`", parse_mode="Markdown")
    elif data == "act_wel_toggle":
        nxt = "ON" if get_setting("welcome_bonus_on", "ON") != "ON" else "OFF"
        set_setting("welcome_bonus_on", nxt)
        bot.send_message(call.message.chat.id, f"🟢 🎁 𝐖ᴇʟᴄᴏᴍᴇ 𝐁ᴏɴᴜs: *{nxt}*", parse_mode="Markdown")
    elif data == "act_set_notice":
        PENDING_NOTICE.add(uid)
        bot.send_message(call.message.chat.id, "🔵 𝐒ᴇɴᴅ 𝐆ʀᴏᴜᴘ 𝐍ᴏᴛɪᴄᴇ 𝐓ᴇxᴛ:")


@app.route("/panel")
def serve_panel():
    return send_from_directory(".", "vortex_panel.html")


@app.route("/api/balance")
def api_balance():
    uid = int(request.args.get("uid", 10001))
    u = ensure_user(uid)
    return jsonify({"uid": uid, "balance": float(u["demo_points"])})


@app.route("/api/bonus", methods=["POST"])
def api_bonus():
    d = request.get_json(force=True, silent=True) or {}
    uid = int(d.get("uid", 10001))
    amt = min(100.0, max(1.0, float(d.get("amount", 50))))
    ensure_user(uid)
    nb = adjust_points(uid, amt, "Panel Demo Refill")
    return jsonify({"uid": uid, "balance": nb})


@app.route("/api/bet", methods=["POST"])
def api_bet():
    d = request.get_json(force=True, silent=True) or {}
    uid = int(d.get("uid", 10001))
    ensure_user(uid)
    res = record_game_round(
        uid,
        str(d.get("game_name", "Demo Game"))[:40],
        float(d.get("bet_amount", 0)),
        float(d.get("multiplier", 0)),
        bool(d.get("won", False)),
        str(d.get("selected_opt", "Demo"))[:30],
    )
    if res is None:
        return jsonify({"error": "Insufficient demo points"}), 400
    return jsonify(res)


@app.route("/api/history")
def api_history():
    uid = int(request.args.get("uid", 10001))
    ensure_user(uid)
    return jsonify(get_game_history(uid, limit=15))


if __name__ == "__main__":
    saved_url = get_setting("panel_url", "")
    if saved_url and not PANEL_URL:
        PANEL_URL = saved_url
    threading.Thread(target=lambda: bot.infinity_polling(skip_pending=True), daemon=True).start()
    app.run(host=HOST, port=PORT)
