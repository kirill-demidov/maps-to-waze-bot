# -*- coding: utf-8 -*-
"""
Translations for Maps to Waze Bot
Supports: Russian, English, Ukrainian, Hebrew
"""

from typing import Dict, Any

# Language codes
LANGUAGES = {
    'ru': 'Русский',
    'en': 'English', 
    'uk': 'Українська',
    'he': 'עברית'
}

# Translations dictionary
TRANSLATIONS = {
    'ru': {
        'welcome': "Привет! 👋\n\nПришлите место, и я открою его в Waze:\n\n• ссылку Google Maps, можно вместе с текстом\n• адрес или название: Дизенгоф 50 Тель-Авив\n• геометку Telegram\n• координаты: 32.0853, 34.7818",
        'help': "Пришлите место, и я открою его в Waze:\n\n• ссылку Google Maps, можно вместе с текстом\n• адрес или название: Дизенгоф 50 Тель-Авив\n• геометку Telegram\n• координаты: 32.0853, 34.7818\n\nАдрес ищу через Google, поэтому он уходит туда. Перед поездкой проверьте название места.\n\n/language - сменить язык",
        'menu': (
            "🔧 Меню бота\n\n"
            "Выберите действие:"
        ),
        'language_menu': (
            "🌐 Выберите язык:\n\n"
            "Выберите предпочитаемый язык для бота:"
        ),
        'language_changed': "✅ Язык изменен на: {language}",
        'error_general': "❌ Не нашёл такое место.\n\nДобавьте город или пришлите ссылку Google Maps.",
        'error_limit': "На сегодня поиск адресов закончился: {limit} в день на человека. Завтра он снова заработает.\n\nСсылки Google Maps с точкой, координаты и геометки можно присылать без ограничений.",
        'not_sure': "⚠️ Не уверен, что это то место. Проверьте город и дом:",
        'several_places': "Нашёл несколько мест. Выберите нужное:",
        'error_not_only_address': "Здесь не только адрес, могу ошибиться. Пришлите только адрес, например: Дизенгоф 50 Тель-Авив",
        'error_processing': (
            "❌ Произошла ошибка при обработке вашего сообщения.\n"
            "Пожалуйста, попробуйте еще раз или отправьте /help для справки."
        ),
        'buttons': {
            'menu': '🔧 Меню',
            'help': '❓ Помощь',
            'language': '🌐 Язык',
            'analytics': '📊 Аналитика',
            'back': '⬅️ Назад',
            'ru': '🇷🇺 Русский',
            'en': '🇺🇸 English',
            'uk': '🇺🇦 Українська',
            'he': '🇮🇱 עברית'
        }
    },
    
    'en': {
        'welcome': "Hi! 👋\n\nSend me a place and I will open it in Waze:\n\n• a Google Maps link, with or without text\n• an address or a name: Dizengoff 50 Tel Aviv\n• a Telegram location\n• coordinates: 32.0853, 34.7818",
        'help': "Send me a place and I will open it in Waze:\n\n• a Google Maps link, with or without text\n• an address or a name: Dizengoff 50 Tel Aviv\n• a Telegram location\n• coordinates: 32.0853, 34.7818\n\nI look addresses up with Google, so they are sent there. Check the place name before you drive.\n\n/language - change language",
        'menu': (
            "🔧 Bot Menu\n\n"
            "Choose an action:"
        ),
        'language_menu': (
            "🌐 Choose language:\n\n"
            "Select your preferred language for the bot:"
        ),
        'language_changed': "✅ Language changed to: {language}",
        'error_general': "❌ I could not find this place.\n\nAdd the city or send a Google Maps link.",
        'error_limit': "You have used all address searches for today: {limit} per person per day. They come back tomorrow.\n\nGoogle Maps links with a pin, coordinates and Telegram locations have no limit.",
        'not_sure': "⚠️ I am not sure this is the right place. Check the city and the house number:",
        'several_places': "I found several places. Choose one:",
        'error_not_only_address': "There is more than an address here, so I could get it wrong. Send only the address, for example: Dizengoff 50 Tel Aviv",
        'error_processing': (
            "❌ An error occurred while processing your message.\n"
            "Please try again or send /help for assistance."
        ),
        'buttons': {
            'menu': '🔧 Menu',
            'help': '❓ Help',
            'language': '🌐 Language',
            'analytics': '📊 Analytics',
            'back': '⬅️ Back',
            'ru': '🇷🇺 Русский',
            'en': '🇺🇸 English',
            'uk': '🇺🇦 Українська',
            'he': '🇮🇱 עברית'
        }
    },
    
    'uk': {
        'welcome': "Привіт! 👋\n\nНадішліть місце, і я відкрию його у Waze:\n\n• посилання Google Maps, можна разом із текстом\n• адресу або назву: Дізенгоф 50 Тель-Авів\n• геомітку Telegram\n• координати: 32.0853, 34.7818",
        'help': "Надішліть місце, і я відкрию його у Waze:\n\n• посилання Google Maps, можна разом із текстом\n• адресу або назву: Дізенгоф 50 Тель-Авів\n• геомітку Telegram\n• координати: 32.0853, 34.7818\n\nАдресу шукаю через Google, тому вона передається туди. Перед поїздкою перевірте назву місця.\n\n/language - змінити мову",
        'menu': (
            "🔧 Меню бота\n\n"
            "Виберіть дію:"
        ),
        'language_menu': (
            "🌐 Виберіть мову:\n\n"
            "Виберіть бажану мову для бота:"
        ),
        'language_changed': "✅ Мову змінено на: {language}",
        'error_general': "❌ Не знайшов такого місця.\n\nДодайте місто або надішліть посилання Google Maps.",
        'error_limit': "На сьогодні пошук адрес закінчився: {limit} на день для однієї людини. Завтра він знову запрацює.\n\nПосилання Google Maps із точкою, координати й геомітки можна надсилати без обмежень.",
        'not_sure': "⚠️ Не впевнений, що це те місце. Перевірте місто й будинок:",
        'several_places': "Знайшов кілька місць. Виберіть потрібне:",
        'error_not_only_address': "Тут не лише адреса, можу помилитися. Надішліть лише адресу, наприклад: Дізенгоф 50 Тель-Авів",
        'error_processing': (
            "❌ Сталася помилка при обробці вашого повідомлення.\n"
            "Будь ласка, спробуйте ще раз або надішліть /help для довідки."
        ),
        'buttons': {
            'menu': '🔧 Меню',
            'help': '❓ Допомога',
            'language': '🌐 Мова',
            'analytics': '📊 Аналітика',
            'back': '⬅️ Назад',
            'ru': '🇷🇺 Русский',
            'en': '🇺🇸 English',
            'uk': '🇺🇦 Українська',
            'he': '🇮🇱 עברית'
        }
    },
    
    'he': {
        'welcome': "שלום! 👋\n\nשלחו מקום ואפתח אותו ב-Waze:\n\n• קישור של Google Maps, אפשר יחד עם טקסט\n• כתובת או שם: דיזנגוף 50 תל אביב\n• מיקום מטלגרם\n• קואורדינטות: 32.0853, 34.7818",
        'help': "שלחו מקום ואפתח אותו ב-Waze:\n\n• קישור של Google Maps, אפשר יחד עם טקסט\n• כתובת או שם: דיזנגוף 50 תל אביב\n• מיקום מטלגרם\n• קואורדינטות: 32.0853, 34.7818\n\nהחיפוש נעשה דרך Google, ולכן הכתובת נשלחת לשם. לפני הנסיעה בדקו את שם המקום.\n\n/language - החלפת שפה",
        'menu': (
            "🔧 תפריט הבוט\n\n"
            "בחר פעולה:"
        ),
        'language_menu': (
            "🌐 בחר שפה:\n\n"
            "בחר את השפה המועדפת שלך לבוט:"
        ),
        'language_changed': "✅ השפה שונתה ל: {language}",
        'error_general': "❌ לא מצאתי את המקום.\n\nהוסיפו עיר או שלחו קישור של Google Maps.",
        'error_limit': "חיפושי הכתובות להיום נגמרו: {limit} ביום לאדם. מחר הם יחזרו.\n\nקישורי Google Maps עם נקודה, קואורדינטות ומיקומים מטלגרם אפשר לשלוח בלי הגבלה.",
        'not_sure': "⚠️ לא בטוח שזה המקום הנכון. בדקו את העיר ואת מספר הבית:",
        'several_places': "מצאתי כמה מקומות. בחרו אחד:",
        'error_not_only_address': "יש כאן יותר מכתובת ואני עלול לטעות. שלחו רק את הכתובת, למשל: דיזנגוף 50 תל אביב",
        'error_processing': (
            "❌ אירעה שגיאה בעיבוד ההודעה שלך.\n"
            "אנא נסה שוב או שלח /help לעזרה."
        ),
        'buttons': {
            'menu': '🔧 תפריט',
            'help': '❓ עזרה',
            'language': '🌐 שפה',
            'analytics': '📊 אנליטיקה',
            'back': '⬅️ חזור',
            'ru': '🇷🇺 Русский',
            'en': '🇺🇸 English',
            'uk': '🇺🇦 Українська',
            'he': '🇮🇱 עברית'
        }
    }
}

def get_text(key: str, lang: str = 'en', **kwargs) -> str:
    """Get translated text for given key and language"""
    if lang not in TRANSLATIONS:
        lang = 'en'
    
    if key not in TRANSLATIONS[lang]:
        # Fallback to English
        if key in TRANSLATIONS['en']:
            return TRANSLATIONS['en'][key].format(**kwargs)
        return f"Missing translation: {key}"
    
    return TRANSLATIONS[lang][key].format(**kwargs)

def get_button_text(key: str, lang: str = 'en') -> str:
    """Get button text for given key and language"""
    if lang not in TRANSLATIONS:
        lang = 'en'
    
    buttons = TRANSLATIONS[lang].get('buttons', {})
    if key not in buttons:
        # Fallback to English
        english_buttons = TRANSLATIONS['en'].get('buttons', {})
        return english_buttons.get(key, key)
    
    return buttons[key]

def get_language_name(lang_code: str) -> str:
    """Get language name for language code"""
    return LANGUAGES.get(lang_code, lang_code)

def is_valid_language(lang_code: str) -> bool:
    """Check if language code is valid"""
    return lang_code in LANGUAGES 