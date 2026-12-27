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
CLOCK = re.compile(r'(?<!\d)([01]?\d|2[0-3]):[0-5]\d(?!\d)')
SMALL_TALK = {'привет', 'спасибо', 'как дела', 'здравствуйте', 'добрый день', 'привіт', 'дякую', 'hi', 'hello', 'hey', 'thanks', 'thank you',
              'test', 'тест', 'שלום', 'היי', 'תודה', 'תודה רבה', 'מה נשמע'}
MAX_RESULTS = 3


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


def _search(query, lang):
    key = os.getenv('GOOGLE_MAPS_API_KEY')
    if not key:
        return []
    numbers = _house_numbers(query)
    latin = _latin(query)
    spellings = [query] if latin == query.lower() else [query, latin]
    try:
        client = googlemaps.Client(key=key, timeout=5)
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
    return places[:MAX_RESULTS]


def find_places(text, lang='en') -> List[Place]:
    url = _maps_url(text)
    if url:
        url = unquote(unquote(_expand(url)))
        pair, name = _from_url(url), _name_in_url(url)
        if pair:
            return [Place(*pair, name)]
        return _search(name, lang) if name else []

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

    query = ASKING.sub('', ' '.join(URL.sub('', text).split()))
    if query.lower().strip(' !?.,') in SMALL_TALK:
        return []
    if len(query) > MAX_QUERY or CLOCK.search(query):
        raise NotOnlyAddress
    # Without a letter there is nothing to search for; emoji and bare numbers end here.
    return _search(query, lang) if len(re.findall(r'[^\W\d_]', query)) >= 3 else []


def waze_url(place):
    return f'https://waze.com/ul?ll={place.lat},{place.lng}&navigate=yes'


def google_url(place):
    return f'https://www.google.com/maps/search/?api=1&query={place.lat},{place.lng}'
