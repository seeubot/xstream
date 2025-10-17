import asyncio
import re
import os
import aiohttp
import logging
from urllib.parse import urlparse
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, MessageHandler, CallbackQueryHandler, ContextTypes, filters

# ===== CONFIG =====
API_BASE = "https://terabox.itxarshman.workers.dev/api"
MAX_FILE_SIZE = 2 * 1024 * 1024 * 1024  # 2GB
CONCURRENT_DOWNLOADS = 5
RETRY_ATTEMPTS = 3
RETRY_DELAY = 1

# Get bot token from environment variable
BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "YOUR_BOT_TOKEN_HERE")

# Supported Terabox domains
TERABOX_DOMAINS = [
    "terabox.com", "teraboxapp.com", "teraboxcdn.com", "teraboxshare.com",
    "1024terabox.com", "www.terabox.com", "www.teraboxapp.com",
    "www.teraboxcdn.com", "www.teraboxshare.com", "www.1024terabox.com",
    "tibigame.com", "tibigame.net", "www.tibigame.com", "www.tibigame.net",
    "tapaswap.com", "www.tapaswap.com", "dubox.com", "www.dubox.com",
    "4funbox.com", "www.4funbox.com", "mirrobox.com", "www.mirrobox.com",
    "momerybox.com", "www.momerybox.com", "terabox.xyz", "www.terabox.xyz",
    "terabox.one", "www.terabox.one", "terabox.live", "www.terabox.live",
    "terabox.fun", "www.terabox.fun", "teraboxurl.com", "www.teraboxurl.com",
    "terasharelink.com", "www.terasharelink.com"
]

# Configure logging
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# ===== URL PROCESSING =====

def clean_urls(text):
    """Extract and clean Terabox URLs from text"""
    clean_text = re.sub(r"[^\x20-\x7E]+", " ", text)
    clean_text = re.sub(r"\s+", " ", clean_text)
    
    domain_pattern = "|".join(re.escape(domain) for domain in TERABOX_DOMAINS)
    
    patterns = [
        rf"https?://(?:{domain_pattern})/s/[A-Za-z0-9_-]+",
        rf"https?://(?:{domain_pattern})/(?:f|file|folder)/[A-Za-z0-9_-]+",
        rf"https?://(?:{domain_pattern})/app/share/[A-Za-z0-9_-]+",
        rf"https?://(?:{domain_pattern})/[A-Za-z0-9]{{9,12}}",
        rf"https?://(?:{domain_pattern})/api/share/[A-Za-z0-9_-]+"
    ]
    
    links = []
    for pattern in patterns:
        found_links = re.findall(pattern, clean_text)
        links.extend(found_links)
    
    return list(dict.fromkeys(links))

def validate_terabox_url(url):
    """Validate if the URL belongs to supported Terabox domains"""
    try:
        parsed = urlparse(url)
        domain = parsed.netloc.lower()
        
        for supported_domain in TERABOX_DOMAINS:
            if domain == supported_domain or domain.endswith('.' + supported_domain):
                return True
        return False
    except:
        return False

def format_size(size_str):
    """Format file size for better readability"""
    try:
        if isinstance(size_str, (int, float)):
            size = size_str
        else:
            size = float(size_str)
        
        for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
            if size < 1024.0:
                return f"{size:.2f} {unit}"
            size /= 1024.0
        return f"{size:.2f} PB"
    except:
        return size_str

# ===== API FUNCTIONS =====

async def fetch_file_info(url):
    """Fetch file information from Terabox API"""
    async with aiohttp.ClientSession() as session:
        try:
            async with session.get(f"{API_BASE}?url={url}", timeout=60) as resp:
                if resp.status != 200:
                    return None
                return await resp.json()
        except Exception as e:
            logger.error(f"Error fetching file info: {e}")
            return None

async def download_file_to_memory(session, download_url, filename):
    """Download file and return file data"""
    try:
        async with session.get(download_url, timeout=300) as r:
            r.raise_for_status()
            return await r.read()
    except Exception as e:
        logger.error(f"Error downloading {filename}: {e}")
        return None

# ===== BOT HANDLERS =====

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Send welcome message when /start is issued"""
    welcome_text = (
        "🎉 *Welcome to Terabox Downloader Bot!*\n\n"
        "📥 Send me any Terabox link and I'll help you download the files.\n\n"
        "*Features:*\n"
        "• Extract file information\n"
        "• Get direct download links\n"
        "• Download files directly\n"
        "• Support for multiple domains\n\n"
        "*Commands:*\n"
        "/start - Show this message\n"
        "/help - Get help\n"
        "/domains - List supported domains\n\n"
        "Just send me a Terabox link to get started! 🚀"
    )
    
    await update.message.reply_text(welcome_text, parse_mode='Markdown')

async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Send help message"""
    help_text = (
        "📖 *How to use this bot:*\n\n"
        "1️⃣ Copy a Terabox share link\n"
        "2️⃣ Send it to me\n"
        "3️⃣ I'll extract file information\n"
        "4️⃣ Choose to get download links or download directly\n\n"
        "*Supported URL formats:*\n"
        "• https://terabox.com/s/xxx\n"
        "• https://teraboxurl.com/s/xxx\n"
        "• https://terasharelink.com/s/xxx\n"
        "• And many more!\n\n"
        "Use /domains to see all supported domains."
    )
    
    await update.message.reply_text(help_text, parse_mode='Markdown')

async def domains_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """List all supported domains"""
    domains_text = "🌐 *Supported Terabox Domains:*\n\n"
    
    # Group domains by type
    main_domains = [d for d in TERABOX_DOMAINS if 'terabox' in d and 'www' not in d][:5]
    
    domains_text += "*Main Domains:*\n"
    for domain in main_domains:
        domains_text += f"• `{domain}`\n"
    
    domains_text += f"\n_And {len(TERABOX_DOMAINS) - 5} more domains!_\n"
    domains_text += f"\n*Total:* {len(TERABOX_DOMAINS)} domains supported ✅"
    
    await update.message.reply_text(domains_text, parse_mode='Markdown')

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle incoming messages with Terabox URLs"""
    text = update.message.text
    urls = clean_urls(text)
    
    if not urls:
        await update.message.reply_text(
            "❌ No valid Terabox URL found.\n\n"
            "Please send a valid Terabox share link.\n"
            "Use /domains to see supported domains."
        )
        return
    
    # Process first URL (you can extend to handle multiple)
    url = urls[0]
    
    if not validate_terabox_url(url):
        await update.message.reply_text(
            "❌ Invalid Terabox URL.\n\n"
            "Use /domains to see all supported domains."
        )
        return
    
    # Send processing message
    processing_msg = await update.message.reply_text(
        "🔍 *Processing your link...*\n"
        "Please wait while I extract the file information.",
        parse_mode='Markdown'
    )
    
    # Fetch file information
    data = await fetch_file_info(url)
    
    if not data or not data.get("links"):
        await processing_msg.edit_text(
            "❌ *Failed to extract file information.*\n\n"
            "The link may be invalid, expired, or private.",
            parse_mode='Markdown'
        )
        return
    
    # Store data in context for callback handlers
    context.user_data['file_data'] = data
    context.user_data['current_url'] = url
    
    # Format file information
    files = data["links"]
    info_text = f"✅ *Found {len(files)} file(s):*\n\n"
    
    for i, file in enumerate(files[:5], 1):  # Show first 5 files
        name = file['name']
        size = format_size(file.get('size', 'Unknown'))
        info_text += f"*{i}.* `{name}`\n"
        info_text += f"   📊 Size: {size}\n\n"
    
    if len(files) > 5:
        info_text += f"_...and {len(files) - 5} more file(s)_\n\n"
    
    # Create inline keyboard
    keyboard = [
        [
            InlineKeyboardButton("📋 Get Direct Links", callback_data="get_links"),
            InlineKeyboardButton("📥 Download Files", callback_data="download_files")
        ]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await processing_msg.edit_text(
        info_text,
        reply_markup=reply_markup,
        parse_mode='Markdown'
    )

async def button_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle button callbacks"""
    query = update.callback_query
    await query.answer()
    
    data = context.user_data.get('file_data')
    if not data:
        await query.edit_message_text("❌ Session expired. Please send the link again.")
        return
    
    if query.data == "get_links":
        # Send direct download links
        files = data["links"]
        links_text = "🔗 *Direct Download Links:*\n\n"
        
        for i, file in enumerate(files, 1):
            name = file['name']
            url = file['download_url']
            size = format_size(file.get('size', 'Unknown'))
            
            links_text += f"*{i}. {name}*\n"
            links_text += f"📊 Size: {size}\n"
            links_text += f"🔗 [Download Link]({url})\n\n"
        
        links_text += "_Click on the links above to download directly._"
        
        await query.edit_message_text(
            links_text,
            parse_mode='Markdown',
            disable_web_page_preview=True
        )
    
    elif query.data == "download_files":
        # Download and send files
        files = data["links"]
        
        await query.edit_message_text(
            f"📥 *Starting download...*\n\n"
            f"Downloading {len(files)} file(s). This may take a while.",
            parse_mode='Markdown'
        )
        
        async with aiohttp.ClientSession() as session:
            for i, file in enumerate(files, 1):
                name = file['name']
                download_url = file['download_url']
                size = file.get('size', 0)
                
                # Check file size
                try:
                    size_num = float(size) if isinstance(size, (int, float)) else 0
                except:
                    size_num = 0
                
                if size_num > 50 * 1024 * 1024:  # 50MB Telegram limit
                    await query.message.reply_text(
                        f"⚠️ *File too large for Telegram:*\n"
                        f"`{name}`\n"
                        f"Size: {format_size(size)}\n\n"
                        f"[Download directly]({download_url})",
                        parse_mode='Markdown'
                    )
                    continue
                
                # Send download status
                status_msg = await query.message.reply_text(
                    f"⏳ Downloading {i}/{len(files)}: `{name}`",
                    parse_mode='Markdown'
                )
                
                # Download file
                file_data = await download_file_to_memory(session, download_url, name)
                
                if file_data:
                    try:
                        # Send file to user
                        await query.message.reply_document(
                            document=file_data,
                            filename=name,
                            caption=f"✅ {name}"
                        )
                        await status_msg.delete()
                    except Exception as e:
                        await status_msg.edit_text(
                            f"❌ Failed to send: `{name}`\n"
                            f"Error: {str(e)}",
                            parse_mode='Markdown'
                        )
                else:
                    await status_msg.edit_text(
                        f"❌ Failed to download: `{name}`",
                        parse_mode='Markdown'
                    )
        
        await query.message.reply_text("✅ *Download process completed!*", parse_mode='Markdown')

async def error_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Log errors"""
    logger.error(f"Update {update} caused error {context.error}")

# ===== MAIN =====

def main():
    """Start the bot"""
    # Create application
    application = Application.builder().token(BOT_TOKEN).build()
    
    # Add handlers
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(CommandHandler("domains", domains_command))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    application.add_handler(CallbackQueryHandler(button_callback))
    
    # Add error handler
    application.add_error_handler(error_handler)
    
    # Start bot
    logger.info("Bot started successfully!")
    application.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == "__main__":
    main()
