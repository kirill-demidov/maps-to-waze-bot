import asyncio
import os
import re
import logging
from collections import Counter
from datetime import datetime, timezone
import threading
import requests
import json
import urllib.parse
import time
from urllib.parse import parse_qs, urlparse
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, MessageHandler, CallbackQueryHandler, filters, ContextTypes
from http.server import HTTPServer, BaseHTTPRequestHandler

from places import LimitReached, NotOnlyAddress, Place, find_places, google_url, waze_url

# Import translations
from translations import get_text, get_button_text, get_language_name, is_valid_language, LANGUAGES

# Import analytics
try:
    from analytics import analytics
    ANALYTICS_AVAILABLE = True
except ImportError:
    ANALYTICS_AVAILABLE = False
    analytics = None



# Admin panel settings
ADMIN_USER_IDS = os.getenv('ADMIN_USER_IDS', '').split(',')  # Comma-separated list of admin Telegram user IDs

logging.basicConfig(format='%(asctime)s - %(name)s - %(levelname)s - %(message)s', level=logging.INFO)
logger = logging.getLogger(__name__)

# httpx logs every request with the bot token in the address
logging.getLogger("httpx").setLevel(logging.WARNING)

def is_admin_user(user_id: int) -> bool:
    """Check if user is admin"""
    return str(user_id) in ADMIN_USER_IDS

def get_user_language(user) -> str:
    """The language chosen in the menu, or the one Telegram itself runs in."""
    try:
        with open('user_preferences.json', 'r', encoding='utf-8') as f:
            saved = json.load(f).get(str(user.id))
    except (FileNotFoundError, json.JSONDecodeError):
        saved = None
    code = saved or (getattr(user, 'language_code', None) or 'en').split('-')[0].lower()
    code = {'iw': 'he'}.get(code, code)
    return code if is_valid_language(code) else 'en'


def reply_language(user, text) -> str:
    """Answer in the language of the message. Latin letters say little: many people type addresses in them."""
    chosen = get_user_language(user)
    text = re.sub(r'https?://\S+', '', text or '')
    if re.search('[א-ת]', text):
        return 'he'
    if re.search('[іїєґ]', text, re.I):
        return 'uk'
    if re.search('[а-яё]', text, re.I):
        return chosen if chosen in ('ru', 'uk') else 'ru'
    return chosen


def save_user_language(user_id: int, language: str):
    """Save user's language preference"""
    try:
        # Load existing preferences
        try:
            with open('user_preferences.json', 'r', encoding='utf-8') as f:
                preferences = json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            preferences = {}
        
        # Update user preference
        preferences[str(user_id)] = language
        
        # Save preferences
        with open('user_preferences.json', 'w', encoding='utf-8') as f:
            json.dump(preferences, f, ensure_ascii=False, indent=2)
    except Exception as e:
        logging.error(f"Error saving user language: {e}")

def create_menu_keyboard(lang: str = 'en') -> InlineKeyboardMarkup:
    """Create main menu keyboard"""
    keyboard = [
        [
            InlineKeyboardButton(
                get_button_text('help', lang),
                callback_data='help'
            )
        ],
        [
            InlineKeyboardButton(
                get_button_text('language', lang),
                callback_data='language'
            )
        ]
    ]
    return InlineKeyboardMarkup(keyboard)

def create_language_keyboard() -> InlineKeyboardMarkup:
    """Create language selection keyboard"""
    keyboard = []
    row = []
    for lang_code, lang_name in LANGUAGES.items():
        row.append(InlineKeyboardButton(
            get_button_text(lang_code, lang_code),
            callback_data=f'lang_{lang_code}'
        ))
        if len(row) == 2:  # 2 buttons per row
            keyboard.append(row)
            row = []
    
    if row:  # Add remaining buttons
        keyboard.append(row)
    
    # Add back button
    keyboard.append([
        InlineKeyboardButton(
            get_button_text('back', 'en'),  # Default to English for back button
            callback_data='menu'
        )
    ])
    
    return InlineKeyboardMarkup(keyboard)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Send a message when the command /start is issued."""
    lang = get_user_language(update.effective_user)
    await update.message.reply_text(get_text('welcome', lang), reply_markup=create_menu_keyboard(lang))

async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Send a message when the command /help is issued."""
    current_lang = get_user_language(update.effective_user)
    
    help_text = get_text('help', current_lang)
    await update.message.reply_text(
        help_text,
        reply_markup=create_menu_keyboard(current_lang)
    )

async def menu_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Send menu when the command /menu is issued."""
    current_lang = get_user_language(update.effective_user)
    
    menu_text = get_text('menu', current_lang)
    await update.message.reply_text(
        menu_text,
        reply_markup=create_menu_keyboard(current_lang)
    )

async def language_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Send language selection when the command /language is issued."""
    current_lang = get_user_language(update.effective_user)
    
    language_text = get_text('language_menu', current_lang)
    await update.message.reply_text(
        language_text,
        reply_markup=create_language_keyboard()
    )

async def admin_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Admin panel command"""
    user_id = update.effective_user.id
    
    if not is_admin_user(user_id):
        await update.message.reply_text("❌ Access denied. You are not an admin.")
        return
    
    # Get the bot's URL from environment or construct it
    bot_url = os.getenv('BOT_URL', 'http://159.223.0.234:8080')
    admin_url = f"{bot_url}/admin?user_id={user_id}"
    
    admin_message = (
        f"🔐 Admin Panel\n\n"
        f"🌐 Analytics Dashboard: {admin_url}\n\n"
        f"📊 Available features:\n"
        f"• Real-time bot statistics\n"
        f"• User activity tracking\n"
        f"• Link processing analytics\n"
        f"• Language usage statistics\n"
        f"• User search by ID\n\n"
        f"⚠️ Security: Only you can access this panel"
    )
    
    await update.message.reply_text(admin_message)

async def myid_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Show user's Telegram ID"""
    user_id = update.effective_user.id
    username = update.effective_user.username or "No username"
    first_name = update.effective_user.first_name or "Unknown"
    
    message = (
        f"👤 Your Telegram Info:\n\n"
        f"🆔 User ID: {user_id}\n"
        f"👤 Username: @{username}\n"
        f"📝 Name: {first_name}\n\n"
        f"💡 To become admin, add this User ID to ADMIN_USER_IDS"
    )
    
    await update.message.reply_text(message)

DAILY_SEARCHES = int(os.getenv('DAILY_SEARCHES', '30'))
searches_today = Counter()  # (day, user id) -> address searches; starts from zero after a restart


def allow_search(user_id):
    today = datetime.now(timezone.utc).date()
    for key in [k for k in searches_today if k[0] != today]:
        del searches_today[key]
    if searches_today[today, user_id] >= DAILY_SEARCHES:
        return False
    searches_today[today, user_id] += 1
    return True


def format_places(places, lang):
    """Text and buttons for one place or for several to choose from."""
    sure = all(place.sure for place in places)
    if len(places) == 1:
        place = places[0]
        address = place.address or f"{place.lat}, {place.lng}"
        title = [place.name] if place.name and place.name not in address else []
        text = "📍 " + "\n".join(title + [address])
        buttons = [[InlineKeyboardButton("Waze", url=waze_url(place)), InlineKeyboardButton("Google Maps", url=google_url(place))]]
    else:
        text = "\n\n".join(f"\u200e{i}. " + "\n".join(filter(None, (p.name, p.address))) for i, p in enumerate(places, 1))
        buttons = [[InlineKeyboardButton(f"\u200e{i}. {p.name or p.address}"[:60], url=waze_url(p))] for i, p in enumerate(places, 1)]
        if sure:
            text = get_text('several_places', lang) + "\n\n" + text
    if not sure:
        text = get_text('not_sure', lang) + "\n\n" + text
    return text, InlineKeyboardMarkup(buttons)


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Answer a link, coordinates, an address or a Telegram location with a Waze route."""
    message = update.message
    lang = reply_language(update.effective_user, message.text or message.caption)

    if message.venue:
        point = message.venue.location
        places = [Place(point.latitude, point.longitude, message.venue.title, message.venue.address)]
    elif message.location:
        places = [Place(message.location.latitude, message.location.longitude)]
    else:
        try:
            await message.chat.send_action("typing")
        except Exception as e:  # the hint is optional, the answer is not
            logger.warning("Typing indicator failed: %s", type(e).__name__)
        try:
            places = await asyncio.to_thread(find_places, message.text or message.caption or "", lang,
                                              lambda: allow_search(update.effective_user.id))
        except LimitReached:
            logger.info("Daily search limit reached")
            await message.reply_text(get_text('error_limit', lang, limit=DAILY_SEARCHES))
            return
        except NotOnlyAddress:
            await message.reply_text(get_text('error_not_only_address', lang))
            return

    logger.info("Request answered, places found: %d", len(places))
    if not places:
        await message.reply_text(get_text('error_general', lang))
        return
    text, buttons = format_places(places, lang)
    await message.reply_text(text, reply_markup=buttons, disable_web_page_preview=True)

class HealthCheckHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        """Handle health check requests and analytics"""
        try:
            parsed_path = urllib.parse.urlparse(self.path)
            path = parsed_path.path
            
            if path == "/" or path == "/health":
                # Health check
                self.send_response(200)
                self.send_header('Content-type', 'text/plain')
                self.end_headers()
                self.wfile.write(b'OK')
            elif path == "/admin":
                # Admin panel - check user ID from query parameter
                self.handle_admin_access(parsed_path.query)
            elif path == "/admin/api/stats":
                # Admin API - check user ID from query parameter
                self.handle_admin_api_access(parsed_path.query, "stats")
            elif path == "/admin/api/user":
                # Admin API - check user ID from query parameter
                self.handle_admin_api_access(parsed_path.query, "user")
            else:
                self.send_response(404)
                self.end_headers()
                
        except Exception as e:
            self.send_error(500, f"Internal Server Error: {str(e)}")
    
    def do_POST(self):
        """Handle webhook POST requests from Telegram"""
        try:
            parsed_path = urllib.parse.urlparse(self.path)
            path = parsed_path.path
            
            if path == "/webhook":
                # Handle Telegram webhook
                content_length = int(self.headers.get('Content-Length', 0))
                post_data = self.rfile.read(content_length)
                
                # Process the update
                import json
                update_data = json.loads(post_data.decode('utf-8'))
                
                # Create Update object and process it
                from telegram import Update
                update = Update.de_json(update_data, application.bot)
                
                # Process the update asynchronously
                import asyncio
                asyncio.run(application.process_update(update))
                
                self.send_response(200)
                self.send_header('Content-type', 'application/json')
                self.end_headers()
                self.wfile.write(json.dumps({"ok": True}).encode())
            else:
                self.send_response(404)
                self.end_headers()
                
        except Exception as e:
            print(f"❌ Webhook error: {e}")
            self.send_error(500, f"Webhook Error: {str(e)}")
    

    
    def handle_admin_access(self, query):
        """Handle admin panel access with user ID verification"""
        try:
            params = urllib.parse.parse_qs(query)
            user_id = params.get('user_id', [None])[0]
            
            if not user_id or not is_admin_user(int(user_id)):
                self.send_error(403, "Access denied. Admin privileges required.")
                return
            
            self.send_analytics_page()
            
        except Exception as e:
            self.send_error(500, f"Error accessing admin panel: {str(e)}")
    
    def handle_admin_api_access(self, query, api_type):
        """Handle admin API access with user ID verification"""
        try:
            params = urllib.parse.parse_qs(query)
            user_id = params.get('user_id', [None])[0]
            
            if not user_id or not is_admin_user(int(user_id)):
                self.send_error(403, "Access denied. Admin privileges required.")
                return
            
            if api_type == "stats":
                self.send_json_stats()
            elif api_type == "user":
                self.send_user_stats(query)
            else:
                self.send_error(404, "API endpoint not found")
                
        except Exception as e:
            self.send_error(500, f"Error accessing admin API: {str(e)}")
    
    def send_analytics_page(self):
        """Send the analytics HTML page"""
        try:
            # Import the HTML content directly
            html = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Bot Analytics Dashboard</title>
    <style>
        body {
            font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
            margin: 0;
            padding: 20px;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            min-height: 100vh;
            color: #333;
        }
        .container {
            max-width: 1200px;
            margin: 0 auto;
            background: white;
            border-radius: 10px;
            box-shadow: 0 10px 30px rgba(0,0,0,0.2);
            overflow: hidden;
        }
        .header {
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            padding: 30px;
            text-align: center;
        }
        .header h1 {
            margin: 0;
            font-size: 2.5em;
            font-weight: 300;
        }
        .content {
            padding: 30px;
        }
        .stats-grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));
            gap: 20px;
            margin-bottom: 30px;
        }
        .stat-card {
            background: #f8f9fa;
            border-radius: 10px;
            padding: 20px;
            border-left: 4px solid #667eea;
            transition: transform 0.2s;
        }
        .stat-card:hover {
            transform: translateY(-2px);
        }
        .stat-number {
            font-size: 2em;
            font-weight: bold;
            color: #667eea;
            margin-bottom: 10px;
        }
        .stat-label {
            color: #666;
            font-size: 0.9em;
            text-transform: uppercase;
            letter-spacing: 1px;
        }
        .chart-container {
            background: white;
            border-radius: 10px;
            padding: 20px;
            margin-bottom: 20px;
            box-shadow: 0 2px 10px rgba(0,0,0,0.1);
        }
        .chart-title {
            font-size: 1.2em;
            font-weight: bold;
            margin-bottom: 15px;
            color: #333;
        }
        .refresh-btn {
            background: #667eea;
            color: white;
            border: none;
            padding: 10px 20px;
            border-radius: 5px;
            cursor: pointer;
            font-size: 1em;
            margin-bottom: 20px;
        }
        .refresh-btn:hover {
            background: #5a6fd8;
        }
        .loading {
            text-align: center;
            padding: 20px;
            color: #666;
        }
        .error {
            background: #ffebee;
            color: #c62828;
            padding: 15px;
            border-radius: 5px;
            margin: 10px 0;
        }
        .user-search {
            margin-bottom: 20px;
        }
        .user-search input {
            padding: 10px;
            border: 1px solid #ddd;
            border-radius: 5px;
            width: 200px;
            margin-right: 10px;
        }
        .user-search button {
            background: #667eea;
            color: white;
            border: none;
            padding: 10px 15px;
            border-radius: 5px;
            cursor: pointer;
        }
        .back-btn {
            background: #6c757d;
            color: white;
            border: none;
            padding: 10px 20px;
            border-radius: 5px;
            cursor: pointer;
            font-size: 1em;
            margin-bottom: 20px;
        }
        .back-btn:hover {
            background: #5a6268;
        }
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>🔐 Admin Analytics Dashboard</h1>
            <p>Secure admin panel - Real-time statistics and insights</p>
        </div>
        
        <div class="content">
            <button class="back-btn" onclick="window.close()">🔙 Close</button>
            <button class="refresh-btn" onclick="loadStats()">🔄 Refresh Data</button>
            
            <div class="user-search">
                <input type="number" id="userSearch" placeholder="Enter User ID">
                <button onclick="loadUserStats()">Search User</button>
            </div>
            
            <div id="statsContainer">
                <div class="loading">Loading statistics...</div>
            </div>
        </div>
    </div>

    <script>
        function loadStats() {
            document.getElementById('statsContainer').innerHTML = '<div class="loading">Loading statistics...</div>';
            
            // Get user_id from URL parameters
            const urlParams = new URLSearchParams(window.location.search);
            const userId = urlParams.get('user_id');
            
            fetch('/admin/api/stats?user_id=' + userId)
                .then(response => response.json())
                .then(data => {
                    displayStats(data);
                })
                .catch(error => {
                    document.getElementById('statsContainer').innerHTML = 
                        '<div class="error">Error loading statistics: ' + error.message + '</div>';
                });
        }
        
        function loadUserStats() {
            const searchUserId = document.getElementById('userSearch').value;
            if (!searchUserId) {
                alert('Please enter a User ID');
                return;
            }
            
            // Get admin user_id from URL parameters
            const urlParams = new URLSearchParams(window.location.search);
            const adminUserId = urlParams.get('user_id');
            
            fetch('/admin/api/user?user_id=' + adminUserId + '&search_user_id=' + searchUserId)
                .then(response => response.json())
                .then(data => {
                    displayUserStats(data);
                })
                .catch(error => {
                    alert('Error loading user statistics: ' + error.message);
                });
        }
        
        function displayStats(data) {
            const container = document.getElementById('statsContainer');
            
            let html = `
                <div class="stats-grid">
                    <div class="stat-card">
                        <div class="stat-number">${data.total_users || 0}</div>
                        <div class="stat-label">Total Users</div>
                    </div>
                    <div class="stat-card">
                        <div class="stat-number">${data.total_interactions || 0}</div>
                        <div class="stat-label">Total Interactions</div>
                    </div>
                    <div class="stat-card">
                        <div class="stat-number">${data.request_stats?.total_requests || 0}</div>
                        <div class="stat-label">Total Requests</div>
                    </div>
                    <div class="stat-card">
                        <div class="stat-number">${data.success_rate || 0}%</div>
                        <div class="stat-label">Success Rate</div>
                    </div>
                    <div class="stat-card">
                        <div class="stat-number">${data.request_stats?.avg_response_time || 0}s</div>
                        <div class="stat-label">Avg Response Time</div>
                    </div>
                    <div class="stat-card">
                        <div class="stat-number">${data.uptime || 'Unknown'}</div>
                        <div class="stat-label">Uptime</div>
                    </div>
                </div>
                
                <div class="chart-container">
                    <div class="chart-title">Link Processing Statistics</div>
                    <p><strong>Total:</strong> ${data.link_processing?.total || 0}</p>
                    <p><strong>Successful:</strong> ${data.link_processing?.successful || 0}</p>
                    <p><strong>Failed:</strong> ${data.link_processing?.failed || 0}</p>
                </div>
                
                <div class="chart-container">
                    <div class="chart-title">Request Statistics</div>
                    <p><strong>Total Requests:</strong> ${data.request_stats?.total_requests || 0}</p>
                    <p><strong>Average Response Time:</strong> ${data.request_stats?.avg_response_time || 0}s</p>
                    <h4>Requests by Type:</h4>
                    <ul>
                        ${Object.entries(data.request_stats?.by_type || {}).map(([type, stats]) => 
                            `<li><strong>${type}:</strong> ${stats.count} (${stats.successful} successful, ${stats.failed} failed, avg: ${stats.avg_response_time}s)</li>`
                        ).join('')}
                    </ul>
                </div>
                
                <div class="chart-container">
                    <div class="chart-title">Top Commands</div>
                    <ul>
            `;
            
            if (data.top_commands) {
                for (const [command, count] of Object.entries(data.top_commands)) {
                    html += `<li><strong>${command}:</strong> ${count}</li>`;
                }
            }
            
            html += `
                    </ul>
                </div>
                
                <div class="chart-container">
                    <div class="chart-title">Language Distribution</div>
                    <ul>
            `;
            
            if (data.language_distribution) {
                for (const [lang, count] of Object.entries(data.language_distribution)) {
                    html += `<li><strong>${lang}:</strong> ${count}</li>`;
                }
            }
            
            html += `
                    </ul>
                </div>
                
                <div class="chart-container">
                    <div class="chart-title">Recent Activity (Last 7 Days)</div>
            `;
            
            if (data.recent_activity) {
                for (const day of data.recent_activity) {
                    html += `
                        <p><strong>${day.date}:</strong> ${day.stats.total_interactions} interactions, 
                        ${day.stats.unique_users.length} unique users</p>
                    `;
                }
            }
            
            html += '</div>';
            
            container.innerHTML = html;
        }
        
        function displayUserStats(userData) {
            if (!userData) {
                alert('User not found');
                return;
            }
            
            const container = document.getElementById('statsContainer');
            container.innerHTML = `
                <div class="chart-container">
                    <div class="chart-title">User Statistics</div>
                    <p><strong>User ID:</strong> ${searchUserId}</p>
                    <p><strong>Username:</strong> ${userData.user_info?.username || 'N/A'}</p>
                    <p><strong>Name:</strong> ${userData.user_info?.first_name || ''} ${userData.user_info?.last_name || ''}</p>
                    <p><strong>First Seen:</strong> ${userData.first_seen}</p>
                    <p><strong>Last Seen:</strong> ${userData.last_seen}</p>
                    <p><strong>Total Interactions:</strong> ${userData.total_interactions}</p>
                    <p><strong>Successful Interactions:</strong> ${userData.successful_interactions}</p>
                    <p><strong>Failed Interactions:</strong> ${userData.failed_interactions}</p>
                    <p><strong>Language:</strong> ${userData.language}</p>
                    
                    <h3>Actions:</h3>
                    <ul>
                        ${Object.entries(userData.actions || {}).map(([action, count]) => 
                            `<li><strong>${action}:</strong> ${count}</li>`
                        ).join('')}
                    </ul>
                </div>
            `;
        }
        
        // Load stats on page load
        window.onload = loadStats;
    </script>
</body>
</html>
            """
            
            self.send_response(200)
            self.send_header('Content-type', 'text/html')
            self.end_headers()
            self.wfile.write(html.encode('utf-8'))
            
        except Exception as e:
            self.send_error(500, f"Error loading analytics: {str(e)}")
    
    def send_json_stats(self):
        """Send JSON statistics"""
        try:
            from analytics import BotAnalytics
            analytics = BotAnalytics()
            stats = analytics.get_global_stats()
            
            self.send_response(200)
            self.send_header('Content-type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps(stats, indent=2).encode('utf-8'))
            
        except Exception as e:
            self.send_error(500, f"Error getting stats: {str(e)}")
    
    def send_user_stats(self, query):
        """Send user-specific statistics"""
        try:
            from analytics import BotAnalytics
            params = urllib.parse.parse_qs(query)
            search_user_id = params.get('search_user_id', [None])[0]
            
            if not search_user_id:
                self.send_error(400, "Search User ID required")
                return
            
            analytics = BotAnalytics()
            user_stats = analytics.get_user_stats(int(search_user_id))
            
            self.send_response(200)
            self.send_header('Content-type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps(user_stats, indent=2).encode('utf-8'))
            
        except Exception as e:
            self.send_error(500, f"Error getting user stats: {str(e)}")
    

    
    def log_message(self, format, *args):
        # Suppress HTTP server logs
        pass

def run_http_server():
    """Run HTTP server for health checks and analytics"""
    port = int(os.getenv('PORT', 8081))
    server = HTTPServer(('', port), HealthCheckHandler)
    print(f"🌐 HTTP server started on port {port}")
    
    # Start a background thread to ping health check periodically
    def ping_health_check():
        import time
        import requests
        while True:
            try:
                requests.get(f'http://localhost:{port}/health', timeout=5)
                print(f"💓 Internal health check ping at {time.strftime('%H:%M:%S')}")
                time.sleep(15)  # Ping every 15 seconds for more aggressive keep-alive
            except Exception as e:
                print(f"⚠️ Internal health check failed: {e}")
                time.sleep(15)
    
    # Start a background thread to ping external health check (disabled due to SSL issues)
    def ping_external_health():
        import time
        while True:
            try:
                # Just log that we're alive, don't make external requests
                print(f"💚 Bot is alive at {time.strftime('%H:%M:%S')}")
                time.sleep(60)  # Log every minute
            except Exception as e:
                print(f"⚠️ Health check error: {e}")
                time.sleep(60)
    
    import threading
    ping_thread = threading.Thread(target=ping_health_check, daemon=True)
    ping_thread.start()
    
    external_ping_thread = threading.Thread(target=ping_external_health, daemon=True)
    external_ping_thread.start()
    
    server.serve_forever()

def main():
    """Start the bot"""
    import signal
    import sys
    
    # Handle graceful shutdown
    def signal_handler(sig, frame):
        print("\n🛑 Received shutdown signal. Stopping bot gracefully...")
        sys.exit(0)
    
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    
    # Get bot token from environment variable
    token = os.getenv('TELEGRAM_BOT_TOKEN')
    
    if not token:
        print("❌ Error: Bot token not found!")
        print("Set the TELEGRAM_BOT_TOKEN environment variable")
        print("Example: export TELEGRAM_BOT_TOKEN='your_bot_token_here'")
        # For Cloud Run, just start the HTTP server without the bot
        print("Starting HTTP server only for Cloud Run health checks...")
        run_http_server()
        return
    
    # Start HTTP server in a separate thread for Cloud Run health checks (only if not in production)
    if os.getenv('ENVIRONMENT') != 'production':
        http_thread = threading.Thread(target=run_http_server, daemon=True)
        http_thread.start()
    
    # Create the Application with better error handling and unique identifier
    application = Application.builder().token(token).build()
    
    # Add handlers
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(CommandHandler("menu", menu_command))
    application.add_handler(CommandHandler("language", language_command))
    application.add_handler(CommandHandler("admin", admin_command))
    application.add_handler(CommandHandler("myid", myid_command))
    application.add_handler(MessageHandler(
        filters.UpdateType.MESSAGE & ((filters.TEXT & ~filters.COMMAND) | filters.CAPTION | filters.LOCATION | filters.VENUE), handle_message))
    application.add_handler(CallbackQueryHandler(button_callback))
    
    # Add error handler
    application.add_error_handler(error_handler)
    
    # Use polling for both local and Cloud Run (simpler and more reliable)
    print("🤖 Bot started with polling!")
    
    # Add a small delay to reduce conflicts between instances
    import time
    import random
    time.sleep(random.uniform(0, 2))
    
    # Set bot name (skip for now to avoid conflicts)
    print("🤖 Bot name will be set during polling")
    
    # Clear any existing webhook to avoid conflicts
    print("🔄 Webhook will be cleared during polling")
    
    # Start polling with simple approach
    print("🚀 Starting bot polling...")
    
    # Use polling for stable operation
    print("🔄 Starting bot with polling...")
    
    try:
        application.run_polling(
            allowed_updates=Update.ALL_TYPES,
            drop_pending_updates=True,
            close_loop=False,
            bootstrap_retries=3,
            read_timeout=10,
            write_timeout=10,
            connect_timeout=10,
            pool_timeout=10,
            poll_interval=1.0,
            timeout=10
        )
    except Exception as e:
        print(f"❌ Polling failed: {e}")
        print("🔄 Starting HTTP server only...")
        run_http_server()

async def button_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle button callbacks"""
    query = update.callback_query
    user_id = query.from_user.id
    lang = get_user_language(query.from_user)
    
    # Create unique callback identifier to prevent duplicates
    callback_id = f"{user_id}_{query.id}_{query.data}"
    
    print(f"🔘 BUTTON callback received: {query.data} from user {user_id} (id: {query.id})")
    
    # Check if this callback was already processed
    if hasattr(context, 'processed_callbacks'):
        if callback_id in context.processed_callbacks:
            print(f"⚠️ DUPLICATE callback detected: {callback_id}")
            return
    else:
        context.processed_callbacks = set()
    
    # Add to processed callbacks
    context.processed_callbacks.add(callback_id)
    
    # Clean up old callbacks (keep only last 50)
    if len(context.processed_callbacks) > 50:
        context.processed_callbacks = set(list(context.processed_callbacks)[-25:])
    
    # Try to answer callback query, but don't fail if it's too old
    try:
        await query.answer()
    except Exception as e:
        print(f"⚠️ Could not answer callback query: {e}")
        # If callback is too old or invalid, ignore it completely
        if "Query is too old" in str(e) or "400 Bad Request" in str(e):
            print(f"⚠️ Ignoring old/invalid callback: {callback_id}")
            return
    
    # Track analytics
    if ANALYTICS_AVAILABLE and analytics:
        analytics.track_user_interaction(user_id, f"button_{query.data}", True)
    
    # Process the callback based on data
    try:
        if query.data == 'menu':
            current_lang = get_user_language(query.from_user)
            menu_text = get_text('menu', current_lang)
            await context.bot.send_message(
                chat_id=query.message.chat_id,
                text=menu_text,
                reply_markup=create_menu_keyboard(current_lang)
            )
            print(f"✅ Menu sent for user {user_id}")
        
        elif query.data == 'help':
            current_lang = get_user_language(query.from_user)
            help_text = get_text('help', current_lang)
            await context.bot.send_message(
                chat_id=query.message.chat_id,
                text=help_text,
                reply_markup=create_menu_keyboard(current_lang)
            )
            print(f"✅ Help sent for user {user_id}")
        
        elif query.data == 'language':
            current_lang = get_user_language(query.from_user)
            language_text = get_text('language_menu', current_lang)
            await context.bot.send_message(
                chat_id=query.message.chat_id,
                text=language_text,
                reply_markup=create_language_keyboard()
            )
            print(f"✅ Language menu sent for user {user_id}")
        
        elif query.data.startswith('lang_'):
            selected_lang = query.data.replace('lang_', '')
            if is_valid_language(selected_lang):
                save_user_language(user_id, selected_lang)
                
                # Track language change
                if ANALYTICS_AVAILABLE and analytics:
                    analytics.track_language_change(user_id, selected_lang)
                
                language_name = get_language_name(selected_lang)
                success_message = get_text('language_changed', selected_lang, language=language_name)
                await context.bot.send_message(
                    chat_id=query.message.chat_id,
                    text=success_message,
                    reply_markup=create_menu_keyboard(selected_lang)
                )
                print(f"✅ Language changed to {selected_lang} for user {user_id}")
    
    except Exception as e:
        print(f"❌ Error processing button callback: {e}")
        print(f"❌ Callback data: {query.data}")
        print(f"❌ User ID: {user_id}")

async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle errors in the bot"""
    print(f"❌ Error: {context.error}")
    print(f"❌ Error type: {type(context.error)}")
    
    # Handle different types of updates
    if update and hasattr(update, 'message') and update.message:
        lang = reply_language(update.message.from_user, update.message.text or update.message.caption)
        error_message = get_text('error_processing', lang)
        await update.message.reply_text(error_message)
    elif update and hasattr(update, 'callback_query') and update.callback_query:
        lang = get_user_language(update.callback_query.from_user)
        error_message = get_text('error_processing', lang)
        try:
            await update.callback_query.message.reply_text(error_message)
        except Exception as e:
            print(f"❌ Could not send error message to callback query: {e}")

if __name__ == '__main__':
    main()