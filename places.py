"""Find the places a message points to: a Google Maps link, coordinates, or a typed address."""
import logging
import os
import re
from difflib import SequenceMatcher
from typing import List, NamedTuple
from urllib.parse import unquote, unquote_plus

import googlemaps
import requests

logger = logging.getLogger(__name__)

NUMBER = r'(-?\d{1,3}(?:\.\d+)?)'
DECIMAL = r'(-?\d{1,3}\.\d+)'
URL = re.compile(r'https?://[^\s<>"]+', re.I)
MAPS_URL = re.compile(r'^https?://(maps\.app\.goo\.gl|goo\.gl/maps|maps\.google\.|(www\.)?google\.[a-z.]+/maps)', re.I)
SHORT_URL = re.compile(r'^https?://(maps\.app\.)?goo\.gl/', re.I)
DMS = re.compile(r'(\d+)°\s*(\d+)[\'′]\s*([\d.]+)["″]\s*([NS])[\s,]*(\d+)°\s*(\d+)[\'′]\s*([\d.]+)["″]\s*([EW])')
MAX_QUERY = 70
SMALL_TALK = {'привет', 'спасибо', 'как дела', 'здравствуйте', 'добрый день', 'привіт', 'дякую', 'hi', 'hello', 'hey', 'thanks', 'thank you',
              'test', 'тест', 'שלום', 'היי', 'תודה', 'תודה רבה', 'מה נשמע'}
MAX_RESULTS = 3
MAX_PIECES = 3


# "How do I get to": Google finds nothing when these words stay in the query.
ASKING = re.compile(
    r"^\s*(?:(?:пожалуйста|плиз|please|בבקשה)[\s,]+)?(?:"
    r"(?:подскажи(?:те)?[\s,]+)?(?:как|где)\s+(?:мне\s+|нам\s+)?(?:доехать|добраться|проехать|попасть|находится|найти)(?:\s+(?:до|на|в|к))?"
    r"|(?:маршрут|поехали|едем|отвези(?:те)?(?:\s+меня)?|вези)(?:\s+(?:до|на|в|к))?"
    r"|як\s+(?:мені\s+)?(?:доїхати|дістатися|проїхати)(?:\s+(?:до|на|в))?"
    r"|(?:how\s+(?:do\s+i|can\s+i|to)\s+(?:get|drive|go)|navigate|drive|take\s+me|directions|route|go)\s+to"
    r"|where\s+is"
    r"|איך\s+(?:מגיעים|להגיע|נוסעים|אני\s+מגיע)\s+(?:אל\s+|ל[-־]?)"
    r"|(?:סע|קח\s+אותי|נווט)\s+(?:אל\s+|ל[-־]?))\s*[:,]?\s*", re.I)
# Parts of an invitation that are not the place: when, door codes, phones.
WHEN = re.compile(
    r"(?:\b(?:в|на|к|at|on|ב|בשעה)[\s-]*)?(?<!\d)(?:[01]?\d|2[0-3])[:.][0-5]\d(?!\d)(?:\s*(?:am|pm))?"
    r"|\b(?:в\s+)?\d{1,2}\s+(?:утра|дня|вечера|часов|часа)\b|\b(?:at\s+)?\d{1,2}\s*(?:am|pm)\b"
    r"|\b(?:сегодня|завтра|послезавтра|вечером|утром|днём|днем|today|tomorrow|tonight|сьогодні|היום|מחר|הערב)\b"
    r"|\b(?:(?:в|во|у)\s+)?(?:эт(?:от|у|о)\s+)?(?:понедельник|вторник|среду|четверг|пятницу|субботу|воскресенье|неділю|суботу)\b"
    r"|\b(?:on\s+)?(?:mon|tues|wednes|thurs|fri|satur|sun)day\b|(?:ב?יום\s+(?:ראשון|שני|שלישי|רביעי|חמישי|שישי)|ב?שבת)(?![א-ת])", re.I)
CODES = re.compile(r"\b(?:код|домофон|кв(?:артира)?|этаж|подъезд|тел(?:ефон)?|code|apt|apartment|floor|phone|קוד|דירה|קומה|כניסה|טלפון)\b[\s.:№#-]*[*#]?\d[\d#*-]*"
                   r"|(?<!\d)\+?\d[\d\s()-]{7,}\d(?!\d)|\b\d{1,2}(?:-?й)?\s+(?:этаж|подъезд|floor)\b", re.I)
# "We are meeting at a restaurant called X": keep X.
MEETING = re.compile(
    r"^[\s,.!-]*(?:.{0,40}?\b(?:встреча\w*|встрет\w+|жд[её]м|жду|увидимся|собира\w+|ужин\w*|обед\w*|столик|приходи\w*|приезжай\w*|давай(?:те)?|зустріч\w*|чекаємо"
    r"|meet(?:ing)?|dinner|lunch|see\s+you|come)\b(?:\s+(?!в\b|на\b|у\b|at\b|in\b)\w+){0,2}[\s,]+(?:в|во|на|у|возле|около|біля|at|in|to|near)\s+"
    r"|.{0,30}?(?:נפגשים|ניפגש|נפגש|פגישה|מחכים|ארוחת\s+(?:ערב|צהריים))\s+(?:אצל\s+|ב[-־]?))", re.I)
KIND = ('ресторане', 'ресторан', 'кафе', 'баре', 'бар', 'кофейне', 'пабе', 'пиццерии', 'restaurant', 'cafe', 'bar', 'pub', 'מסעדת', 'מסעדה', 'בית קפה', 'בר')

# Street names people write in the genitive or spell the Russian way.
SPELLING = ((re.compile(r'\bгерц(?:е)?л[яь]\b', re.I), 'Herzl'), (re.compile(r'\bхайф[аеуы]\b', re.I), 'Haifa'),
            (re.compile(r'\bротшильда?\b', re.I), 'Rothschild'), (re.compile(r'\bве[йи]цмана?\b', re.I), 'Weizmann'),
            (re.compile(r'\bжаботинск(?:ий|ого)\b', re.I), 'Jabotinsky'), (re.compile(r'\bневе[\s-]+цедек\b', re.I), 'Neve Tzedek'),
            (re.compile(r'\bиерусалим[ае]?\b', re.I), 'Jerusalem'), (re.compile(r'\bтель[\s-]*авив[ае]?\b', re.I), 'Tel Aviv'))
LATIN = dict(zip('абвгдезийклмнопрстуфыэіїє', 'abvgdeziyklmnoprstufyeiie'),
             ж='zh', х='kh', ц='ts', ч='ch', ш='sh', щ='sh', ё='yo', ю='yu', я='ya', ь='', ъ='')


class Place(NamedTuple):
    lat: float
    lng: float
    name: str = ''
    address: str = ''
    sure: bool = True  # False: similar to the request, the user has to check it


class NotOnlyAddress(Exception):
    """The message is a longer text. Searching it whole returns unrelated places."""


class LimitReached(Exception):
    """The user has no address searches left today."""


def _pair(match):
    if match:
        lat, lng = float(match.group(1)), float(match.group(2))
        if -90 <= lat <= 90 and -180 <= lng <= 180:
            return lat, lng
    return None


def _maps_url(text):
    return next((u.rstrip('.,;)') for u in URL.findall(text) if MAPS_URL.match(u)), None)


def _expand(url):
    if not SHORT_URL.match(url):
        return url
    try:
        # The browser User-Agent makes Google answer with a redirect to the full link.
        return requests.get(url, timeout=5, headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/120.0.0.0'}).url
    except requests.RequestException as error:
        logger.warning('Short link failed: %s', type(error).__name__)
        return url


def _from_url(url):
    """Pin first, then an explicit query, then the map centre, which may be far from the pin."""
    for pattern in (r'!3d' + NUMBER + r'!4d' + NUMBER,
                    r'[?&](?:q|query|ll|destination|daddr)=(?:loc:)?' + NUMBER + r',[\s+]*' + NUMBER + r'(?=$|[&#\s])',
                    r'/(?:search|place|dir/[^/]*)/' + NUMBER + r',[\s+]*' + NUMBER + r'(?=$|[/?&#])',
                    r'@' + NUMBER + r',' + NUMBER):
        pair = _pair(re.search(pattern, url))
        if pair:
            return pair
    return None


def _name_in_url(url):
    match = re.search(r'/(?:place|search)/([^/?@]+)', url) or re.search(r'[?&](?:q|query|destination|daddr)=([^&#]+)', url)
    name = unquote_plus(match.group(1)).strip() if match else ''
    return '' if re.fullmatch(r'[-\d.,°\'"NSEW\s+]*', name) else name


def _latin(text):
    for pattern, name in SPELLING:
        text = pattern.sub(name, text)
    return ''.join(LATIN.get(c, c) for c in text.lower())


def _house_numbers(text):
    return set(re.findall(r'(?<!\d)\d{1,4}(?!\d)', text))


def _mentions(query, city):
    """Whether the city is named in the query, small typos allowed: "tl aviv" is Tel Aviv-Yafo."""
    def words(text):
        return re.findall(r'[^\W\d_]+', re.sub("['’׳]", '', text.lower()))
    query, city = words(query), [w for w in words(city) if w not in ('yafo', 'יפו')]
    windows = (' '.join(query[i:i + len(city)]) for i in range(len(query) - len(city) + 1))
    return bool(city) and any(SequenceMatcher(None, w, ' '.join(city)).ratio() >= 0.75 for w in windows)


def _addresses(client, query):
    """Buildings with the requested house number. Sure only if the query names their city:
    Google may answer with the same street in another city and still call the match exact."""
    lang = 'he' if re.search('[א-ת]', query) else 'en'
    places = []
    for item in client.geocode(query, language=lang, region='il'):
        parts = {t: p['long_name'] for p in item['address_components'] for t in p['types']}
        exact = item['geometry']['location_type'] in ('ROOFTOP', 'RANGE_INTERPOLATED')
        if exact and _house_numbers(parts.get('street_number', '')) & _house_numbers(query):
            point = item['geometry']['location']
            address = re.sub(r', (Israel|ישראל)$', '', item['formatted_address'])
            places.append(Place(point['lat'], point['lng'], '', address, _mentions(query, parts.get('locality', ''))))
    return places


def _by_name(client, query, lang):
    places = []
    for item in client.places(query, language=lang, region='il').get('results', []):
        point = item['geometry']['location']
        places.append(Place(point['lat'], point['lng'], item.get('name', ''), item.get('formatted_address', '')))
    return places


def _client(allow):
    key = os.getenv('GOOGLE_MAPS_API_KEY')
    if not key:
        return None
    if not allow():
        raise LimitReached
    return googlemaps.Client(key=key, timeout=5)


def _letters(text):
    return re.sub(r'[^a-z0-9]', '', _latin(text))


def _same_name(query, places):
    """One place when its name is clearly what was asked for; a chain keeps all its branches."""
    words = [w for w in map(_letters, query.split()) if w]
    windows = [''.join(words[i:i + n]) for n in (1, 2, 3) for i in range(len(words) - n + 1)]
    def score(name):
        return max((SequenceMatcher(None, w, name).ratio() for w in windows), default=0) if len(name) > 3 else 0
    ranked = sorted(places, key=lambda p: -score(_letters(p.name)))
    if not ranked or score(_letters(ranked[0].name)) < 0.8:
        return places
    best = _letters(ranked[0].name)
    others = [_letters(p.name) for p in ranked[1:]]
    chain = any(best in name or SequenceMatcher(None, best, name).ratio() >= 0.75 for name in others)
    return places if chain else ranked[:1]


def _search(query, lang, allow):
    client = _client(allow)
    if not client:
        return []
    numbers = _house_numbers(query)
    latin = _latin(query)
    spellings = [query] if latin == query.lower() else [query, latin]
    try:
        if numbers:
            similar = []
            for spelling in spellings:
                found = _addresses(client, spelling)
                sure = [p for p in found if p.sure]
                if sure:
                    return sure[:1]
                similar += [p for p in found if p.address not in {s.address for s in similar}]
            if similar:
                return similar[:MAX_RESULTS]
        places = _by_name(client, query, lang)
    except Exception as error:  # the message of a Google error may contain the key
        logger.warning('Place search failed: %s', type(error).__name__)
        return []
    if numbers:  # another house on the same street is a wrong answer, not a close one
        places = [p._replace(sure=False) for p in places if numbers & _house_numbers(p.name + ' ' + p.address)]
    return _same_name(query, places)[:MAX_RESULTS]


def _tidy(text):
    return re.sub(r'(?:\s*,)+', ',', ' '.join(text.split())).strip(' ,.;:!?-')


def _without_kind(query):
    """Drop a leading "restaurant" or "cafe", typos included: with it Google adds unrelated places."""
    first, _, rest = query.partition(' ')
    similar = max(SequenceMatcher(None, first.lower(), kind).ratio() for kind in KIND)
    return rest if rest and similar >= (0.85 if len(first) > 4 else 1) else query


def _address_inside(text, allow):
    """Find an address in a longer message: a piece with a house number, alone or with the next piece as its city."""
    pieces = [_tidy(p) for p in re.split(r'[,;\n!?]|\.\s', text)]
    pieces = [p for p in pieces if p]
    tried = 0
    for i, piece in enumerate(pieces):
        if not _house_numbers(piece) or len(re.findall(r'[^\W\d_]', piece)) < 3 or tried == MAX_PIECES:
            continue
        tried += 1
        piece = _tidy(MEETING.sub('', piece, count=1))
        client = _client(allow)
        for query in dict.fromkeys([', '.join([piece] + pieces[i + 1:i + 2]), piece]):
            for spelling in dict.fromkeys([query, _latin(query)]):
                try:
                    sure = [p for p in _addresses(client, spelling[:MAX_QUERY]) if p.sure] if client else []
                except Exception as error:  # the message of a Google error may contain the key
                    logger.warning('Address search failed: %s', type(error).__name__)
                    sure = []
                if sure:
                    return sure[:1]
    raise NotOnlyAddress


def find_places(text, lang='en', allow=lambda: True) -> List[Place]:
    """allow() is asked right before a paid Google search; links with coordinates never get there."""
    url = _maps_url(text)
    if url:
        url = unquote(unquote(_expand(url)))
        pair, name = _from_url(url), _name_in_url(url)
        if pair:
            return [Place(*pair, name)]
        return _search(name, lang, allow) if name else []

    # Typed coordinates need a decimal point, so "Herzl 10, 4" is not taken for a location.
    pair = _pair(re.search(r'(?<![\d.])' + DECIMAL + r'\s*[,;\s]\s*' + DECIMAL + r'(?![\d.])', text))
    if pair:
        return [Place(*pair)]
    dms = DMS.search(text)
    if dms:
        d = dms.groups()
        lat = (int(d[0]) + int(d[1]) / 60 + float(d[2]) / 3600) * (-1 if d[3] == 'S' else 1)
        lng = (int(d[4]) + int(d[5]) / 60 + float(d[6]) / 3600) * (-1 if d[7] == 'W' else 1)
        return [Place(round(lat, 6), round(lng, 6))]

    text = ' '.join(URL.sub('', line).strip() for line in text.splitlines()).strip()
    if text.lower().strip(' !?.,') in SMALL_TALK:
        return []
    facts = CODES.sub(' ', WHEN.sub(' ', text))
    query, meeting = MEETING.subn('', facts, count=1)
    query = _tidy(ASKING.sub('', _tidy(query)))
    if meeting:
        query = _without_kind(query)
    # Without a letter there is nothing to search for; emoji and bare numbers end here.
    if len(re.findall(r'[^\W\d_]', query)) < 3:
        return []
    if len(query) <= MAX_QUERY and (meeting or facts == text or _house_numbers(query)):
        return _search(query, lang, allow)
    return _address_inside(facts, allow)


def waze_url(place):
    return f'https://waze.com/ul?ll={place.lat},{place.lng}&navigate=yes'


def google_url(place):
    return f'https://www.google.com/maps/search/?api=1&query={place.lat},{place.lng}'
