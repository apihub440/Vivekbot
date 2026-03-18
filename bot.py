import os
import json
import uuid
import base64
import time
from datetime import datetime, timedelta
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, BotCommand
from telegram.ext import Application, CommandHandler, ContextTypes, filters, CallbackQueryHandler

# ========== CONFIGURATION ==========
BOT_TOKEN = "8681361153:AAFKWXExbn4sP0tNwuPPXjP-E_BUi9npT6A"
OWNER_ID = 1010352970
REQUIRED_CHANNELS_FILE = "required_channels.json"
USERS_FILE = "users.json"
LINKS_FILE = "links.json"
ADMINS_FILE = "admins.json"
LECTURE_FILE = "lecture.json"
# ===================================

# ---------- Safe JSON Helpers ----------
def load_json(file, default):
    try:
        with open(file, "r") as f:
            data = json.load(f)
            if file == LINKS_FILE and not isinstance(data, dict):
                return default
            if file in [REQUIRED_CHANNELS_FILE, USERS_FILE, ADMINS_FILE] and not isinstance(data, list):
                return default
            if file == LECTURE_FILE and not isinstance(data, dict):
                return default
            return data
    except (FileNotFoundError, json.JSONDecodeError):
        return default

def save_json(file, data):
    with open(file, "w") as f:
        json.dump(data, f, indent=2)

# ---------- Admins ----------
def load_admins():
    return load_json(ADMINS_FILE, [])

def save_admins(admins):
    save_json(ADMINS_FILE, admins)

def is_admin(user_id):
    return user_id == OWNER_ID or user_id in load_admins()

# ---------- Required Channels ----------
def load_required_channels():
    return load_json(REQUIRED_CHANNELS_FILE, [])

def save_required_channels(channels):
    save_json(REQUIRED_CHANNELS_FILE, channels)

# ---------- Users ----------
def load_users():
    return load_json(USERS_FILE, [])

def save_users(users):
    save_json(USERS_FILE, users)

def add_user(user_id):
    users = load_users()
    if user_id not in users:
        users.append(user_id)
        save_users(users)

# ---------- Links ----------
def load_links():
    return load_json(LINKS_FILE, {})

def save_links(links):
    save_json(LINKS_FILE, links)

def generate_link_id():
    return str(uuid.uuid4())[:8]

def create_link(user_id, target):
    links = load_links()
    link_id = generate_link_id()
    while link_id in links:
        link_id = generate_link_id()
    links[link_id] = {
        "target": target,
        "user_id": user_id,
        "created_at": time.time(),
        "clicks": 0,
        "revoked": False
    }
    save_links(links)
    return link_id

def get_link(link_id):
    links = load_links()
    return links.get(link_id)

def increment_clicks(link_id):
    links = load_links()
    if link_id in links and not links[link_id]["revoked"]:
        links[link_id]["clicks"] += 1
        save_links(links)

def revoke_link(link_id, user_id):
    links = load_links()
    if link_id in links and links[link_id]["user_id"] == user_id:
        links[link_id]["revoked"] = True
        save_links(links)
        return True
    return False

# ---------- Lecture Content ----------
def load_lecture():
    data = load_json(LECTURE_FILE, {})
    return data.get("content", "")

def save_lecture(content):
    save_json(LECTURE_FILE, {"content": content})

# ---------- Membership Check ----------
async def check_membership(context, user_id, channel):
    if not isinstance(channel, dict):
        return False
    if channel["type"] == "public":
        username = channel["value"].lstrip('@')
        try:
            member = await context.bot.get_chat_member(chat_id=f"@{username}", user_id=user_id)
            return member.status in ["member", "administrator", "creator"]
        except Exception:
            return False
    elif channel["type"] == "private":
        try:
            chat_id = int(channel["value"])
            member = await context.bot.get_chat_member(chat_id=chat_id, user_id=user_id)
            return member.status in ["member", "administrator", "creator"]
        except Exception:
            return False
    return False

# ---------- Command Handlers ----------

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    add_user(user_id)
    args = context.args

    if args:
        link_id = args[0]
        link = get_link(link_id)
        if not link or link["revoked"]:
            await update.message.reply_text("❌ Invalid or revoked link.")
            return
        context.user_data["pending_target"] = link["target"]
        context.user_data["link_id"] = link_id

    required = load_required_channels()
    if not required:
        if context.user_data.get("pending_target"):
            await show_verification_button(update, context, user_id, context.user_data["pending_target"])
        else:
            await update.message.reply_text("Welcome! Use /help to see available commands.")
        return

    not_joined = []
    for ch in required:
        if not await check_membership(context, user_id, ch):
            not_joined.append(ch)

    if not_joined:
        deny_msg = (
            "🚫 **ACCESS DENIED!**\n\n"
            "👋 Hey there!\n"
            "To use **𝐀𝐋𝐏𝐇𝐀 𝐏𝐑𝐎𝐓𝐄𝐂𝐓𝐎𝐑** 🛠️, you must join our official channel first.\n\n"
            "✨ **Why Join?**\n"
            "🔓 Unlock full access to premium Lectures\n"
            "⚡ Instant access to Lectures, PDFs & more\n"
            "🛠️ Regular updates & fixes\n"
            "🎯 Early access to new features\n\n"
            "📢 Click the button below to join our community.\n"
            "📌 Once done, press /Start to begin your journey!"
        )
        keyboard = []
        for ch in not_joined:
            if ch.get("button_text"):
                button_text = ch["button_text"]
            else:
                if ch["type"] == "public":
                    button_text = f"📢 Join @{ch['value']}"
                else:
                    button_text = "🔐 Join Private Channel"
            if ch["type"] == "public":
                url = f"https://t.me/{ch['value']}"
            else:
                url = ch["value"]
            keyboard.append([InlineKeyboardButton(button_text, url=url)])
        reply_markup = InlineKeyboardMarkup(keyboard)
        await update.message.reply_text(deny_msg, parse_mode="Markdown", reply_markup=reply_markup)
        return

    if context.user_data.get("pending_target"):
        await show_verification_button(update, context, user_id, context.user_data["pending_target"])
    else:
        await update.message.reply_text("Welcome! Use /help to see available commands.")

async def show_verification_button(update: Update, context: ContextTypes.DEFAULT_TYPE, user_id, target_url):
    context.user_data["pending_target"] = target_url
    keyboard = [[InlineKeyboardButton("✅ Verify & Get Link", callback_data="verify")]]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await context.bot.send_message(
        chat_id=user_id,
        text="✅ You have joined all required channels!\nClick below to get your protected link.",
        reply_markup=reply_markup
    )

async def button_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user_id = query.from_user.id

    # Handle channel removal buttons
    if query.data.startswith("remove_channel:"):
        # Only admins/owner can remove channels
        if not is_admin(user_id):
            await query.edit_message_text("⛔ You are not authorized to remove channels.")
            return

        # Extract index
        try:
            index = int(query.data.split(":")[1])
        except (IndexError, ValueError):
            await query.edit_message_text("❌ Invalid removal request.")
            return

        channels = load_required_channels()
        if index < 0 or index >= len(channels):
            await query.edit_message_text("❌ Channel not found.")
            return

        # Remove the channel
        removed = channels.pop(index)
        save_required_channels(channels)

        # Build confirmation message
        if removed["type"] == "public":
            display = f"@{removed['value']}"
        else:
            display = removed["value"]  # private invite link or chat id

        await query.edit_message_text(
            f"✅ Removed channel: {display}\n"
            f"Custom button text: {removed.get('button_text', 'None')}"
        )
        return

    # Existing verify button handling
    if query.data == "verify":
        target = context.user_data.get("pending_target")
        if not target:
            await query.edit_message_text("❌ Session expired. Please start again.")
            return

        link_id = context.user_data.get("link_id")
        if link_id:
            increment_clicks(link_id)

        encoded = base64.urlsafe_b64encode(target.encode()).decode().rstrip("=")
        web_link = f"https://examcrushers.in/TeamAlpha/?go={encoded}"

        keyboard = [[InlineKeyboardButton("🔓 Open Protected Link", url=web_link)]]
        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.edit_message_text(
            text="✅ **Access Granted!**\n\nClick the button below to access your channel.",
            reply_markup=reply_markup
        )

        context.user_data.pop("pending_target", None)
        context.user_data.pop("link_id", None)

async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    is_ad = is_admin(user_id)

    help_text = (
        "🛡️ **LinkShield Pro - Help Center**\n\n"
        "✨ **What I Can Protect:**\n"
        "• 🔗 Telegram Channels\n"
        "• 👥 Telegram Groups\n"
        "• 🛡️ Private/Public links\n"
        "• 🔒 Supergroups\n\n"
        "📋 **Available Commands:**\n"
        "• /start - Start the bot\n"
        "• /protect https://t.me/TeamXalpha - Create secure link\n"
        "• /revoke - Revoke access\n"
        "• /lecture - View current lecture text\n"
        "• /help - This message\n\n"
        "🔒 **How to Use:**\n"
        "1. Use /protect https://t.me/TeamXalpha\n"
        "2. Share the generated link\n"
        "3. Users join via verification\n"
        "4. Manage with /revoke\n\n"
        "💡 **Pro Tips:**\n"
        "• Works with any t.me link\n"
        "• Monitor link analytics\n"
        "• Revoke unused links\n"
        "• Join our support channel"
    )
    if is_ad:
        help_text += (
            "\n👑 **Admin Commands:**\n"
            "• /addchannel <channel> [button_text] - Add required channel (optional custom button text)\n"
            "• /removechannel [channel] - Remove required channel (without argument shows interactive buttons)\n"
            "• /stats - Show bot stats\n"
            "• /broadcast <message> - Send to all users\n"
            "• /setlecture <text> - Set or update lecture content\n"
        )
    if user_id == OWNER_ID:
        help_text += (
            "\n🔥 **Owner Commands:**\n"
            "• /addadmin <user_id> - Make someone admin\n"
            "• /removeadmin <user_id> - Remove admin\n"
            "• /admins - List all admins\n"
        )
    await update.message.reply_text(help_text, parse_mode="Markdown")

async def protect(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    add_user(user_id)

    if not context.args:
        await update.message.reply_text("Usage: /protect https://t.me/...")
        return
    url = context.args[0]
    if not url.startswith("https://t.me/"):
        await update.message.reply_text("❌ URL must start with https://t.me/")
        return

    link_id = create_link(user_id, url)
    bot_username = (await context.bot.get_me()).username
    start_link = f"https://t.me/{bot_username}?start={link_id}"

    await update.message.reply_text(
        f"✅ **Protected link created!**\n\n"
        f"🔗 Share this link:\n{start_link}\n\n"
        f"📊 Link ID: `{link_id}`\n"
        f"Use /revoke `{link_id}` to disable it.",
        parse_mode="Markdown"
    )

async def revoke(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if not context.args:
        await update.message.reply_text("Usage: /revoke <link_id>")
        return
    link_id = context.args[0]
    if revoke_link(link_id, user_id):
        await update.message.reply_text(f"✅ Link `{link_id}` revoked.")
    else:
        await update.message.reply_text("❌ Link not found or not yours.")

async def channels(update: Update, context: ContextTypes.DEFAULT_TYPE):
    required = load_required_channels()
    if not required:
        await update.message.reply_text("No required channels set.")
        return
    text = "📋 Required channels:\n"
    for i, ch in enumerate(required, 1):
        if ch["type"] == "public":
            line = f"{i}. @{ch['value']}"
        else:
            line = f"{i}. Private: {ch['value']}"
        if ch.get("button_text"):
            line += f"\n   ↳ Button: \"{ch['button_text']}\""
        text += line + "\n"
    # Send as plain text to avoid Markdown parsing errors
    await update.message.reply_text(text)

async def lecture(update: Update, context: ContextTypes.DEFAULT_TYPE):
    content = load_lecture()
    if not content:
        await update.message.reply_text("📚 No lecture has been set yet.")
    else:
        # Send as plain text to avoid Markdown errors
        await update.message.reply_text(f"📖 Lecture:\n\n{content}")

async def set_lecture(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("⛔ Admin only.")
        return
    if not context.args:
        await update.message.reply_text("Usage: /setlecture <text>")
        return
    content = " ".join(context.args)
    save_lecture(content)
    await update.message.reply_text("✅ Lecture content updated.")

# ---------- Admin Commands ----------
async def add_channel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("⛔ Admin only.")
        return
    try:
        value = context.args[0]
        # Determine channel type
        if value.startswith("https://t.me/+"):
            ch_type = "private"
        elif value.replace("-","").isdigit():
            ch_type = "private"
        else:
            ch_type = "public"
            value = value.lstrip('@')

        button_text = None
        if len(context.args) >= 2:
            button_text = " ".join(context.args[1:])

        required = load_required_channels()
        for ch in required:
            if ch["value"] == value:
                await update.message.reply_text("Channel already in list.")
                return

        channel_entry = {"type": ch_type, "value": value}
        if button_text:
            channel_entry["button_text"] = button_text

        required.append(channel_entry)
        save_required_channels(required)
        await update.message.reply_text(f"✅ Added required channel.")
    except IndexError:
        await update.message.reply_text("Usage: /addchannel <channel> [button_text]")

async def remove_channel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("⛔ Admin only.")
        return

    # If arguments provided, remove by value (old method)
    if context.args:
        value = context.args[0]
        required = load_required_channels()
        new_req = [ch for ch in required if ch["value"] != value]
        if len(new_req) == len(required):
            await update.message.reply_text("Channel not found.")
            return
        save_required_channels(new_req)
        await update.message.reply_text(f"✅ Removed channel.")
        return

    # No arguments: show interactive buttons
    channels = load_required_channels()
    if not channels:
        await update.message.reply_text("No required channels to remove.")
        return

    keyboard = []
    for i, ch in enumerate(channels):
        if ch["type"] == "public":
            label = f"@{ch['value']}"
        else:
            label = ch["value"][:30] + "..." if len(ch["value"]) > 30 else ch["value"]
        if ch.get("button_text"):
            label += f" ({ch['button_text'][:15]})"
        # Callback data includes index
        callback_data = f"remove_channel:{i}"
        keyboard.append([InlineKeyboardButton(label, callback_data=callback_data)])

    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.message.reply_text(
        "Click a channel to remove it immediately:",
        reply_markup=reply_markup
    )

async def stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("⛔ Admin only.")
        return
    users = load_users()
    links = load_links()
    total_clicks = sum(l["clicks"] for l in links.values())
    revoked = sum(1 for l in links.values() if l["revoked"])
    text = (
        f"📊 **Bot Statistics**\n"
        f"👥 Total users: {len(users)}\n"
        f"🔗 Links created: {len(links)}\n"
        f"🖱️ Total clicks: {total_clicks}\n"
        f"🚫 Revoked links: {revoked}\n"
    )
    await update.message.reply_text(text, parse_mode="Markdown")

async def broadcast(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("⛔ Admin only.")
        return
    if not context.args:
        await update.message.reply_text("Usage: /broadcast <message>")
        return
    message = " ".join(context.args)
    users = load_users()
    success = 0
    failed = 0
    for uid in users:
        try:
            await context.bot.send_message(chat_id=uid, text=message)
            success += 1
        except Exception:
            failed += 1
    await update.message.reply_text(f"✅ Broadcast sent.\nSuccess: {success}\nFailed: {failed}")

# ---------- Owner Commands ----------
async def add_admin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != OWNER_ID:
        return
    try:
        new_admin = int(context.args[0])
        admins = load_admins()
        if new_admin not in admins and new_admin != OWNER_ID:
            admins.append(new_admin)
            save_admins(admins)
            await update.message.reply_text(f"✅ User {new_admin} added as admin.")
        else:
            await update.message.reply_text("Already an admin or owner.")
    except (IndexError, ValueError):
        await update.message.reply_text("Usage: /addadmin <user_id>")

async def remove_admin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != OWNER_ID:
        return
    try:
        admin_id = int(context.args[0])
        admins = load_admins()
        if admin_id in admins:
            admins.remove(admin_id)
            save_admins(admins)
            await update.message.reply_text(f"✅ User {admin_id} removed from admins.")
        else:
            await update.message.reply_text("User not an admin.")
    except (IndexError, ValueError):
        await update.message.reply_text("Usage: /removeadmin <user_id>")

async def list_admins(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != OWNER_ID:
        return
    admins = load_admins()
    text = "👑 **Admins:**\n" + "\n".join(f"• {uid}" for uid in admins) if admins else "No additional admins."
    await update.message.reply_text(text, parse_mode="Markdown")

# ---------- Set Bot Command Menu ----------
async def set_bot_commands(app):
    commands = [
        BotCommand("start", "Start the bot and check membership"),
        BotCommand("help", "Show help and available commands"),
        BotCommand("protect", "Create a protected link for a Telegram URL"),
        BotCommand("revoke", "Revoke one of your links"),
        BotCommand("channels", "List required channels"),
        BotCommand("lecture", "View current lecture text"),
    ]
    await app.bot.set_my_commands(commands)

# ---------- Main ----------
def main():
    # Ensure files exist with correct structure
    if not os.path.exists(REQUIRED_CHANNELS_FILE):
        save_required_channels([])
    if not os.path.exists(USERS_FILE):
        save_users([])
    if not os.path.exists(LINKS_FILE):
        save_links({})
    if not os.path.exists(ADMINS_FILE):
        save_admins([])
    if not os.path.exists(LECTURE_FILE):
        save_lecture("")

    app = Application.builder().token(BOT_TOKEN).build()

    # Set command menu
    import asyncio
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    loop.run_until_complete(set_bot_commands(app))

    # Public commands
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("protect", protect))
    app.add_handler(CommandHandler("revoke", revoke))
    app.add_handler(CommandHandler("channels", channels))
    app.add_handler(CommandHandler("lecture", lecture))

    # Admin commands
    app.add_handler(CommandHandler("addchannel", add_channel, filters=filters.COMMAND))
    app.add_handler(CommandHandler("removechannel", remove_channel, filters=filters.COMMAND))
    app.add_handler(CommandHandler("stats", stats, filters=filters.COMMAND))
    app.add_handler(CommandHandler("broadcast", broadcast, filters=filters.COMMAND))
    app.add_handler(CommandHandler("setlecture", set_lecture, filters=filters.COMMAND))

    # Owner commands
    app.add_handler(CommandHandler("addadmin", add_admin, filters=filters.COMMAND))
    app.add_handler(CommandHandler("removeadmin", remove_admin, filters=filters.COMMAND))
    app.add_handler(CommandHandler("admins", list_admins, filters=filters.COMMAND))

    # Callback handlers
    app.add_handler(CallbackQueryHandler(button_callback, pattern="^verify$"))
    app.add_handler(CallbackQueryHandler(button_callback, pattern="^remove_channel:"))

    print("🤖 Bot started...")
    app.run_polling()

if __name__ == "__main__":
