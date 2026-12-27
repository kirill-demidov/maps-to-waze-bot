"""Find the places a message points to: a Google Maps link, coordinates, or a typed address."""
import logging
import os
import re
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


class Place(NamedTuple):
    lat: float
    lng: float
    name: str = ''
    address: str = ''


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


def _search(query, lang):
    key = os.getenv('GOOGLE_MAPS_API_KEY')
    if not key:
        return []
    try:
        found = googlemaps.Client(key=key, timeout=5).places(query, language=lang, region='il').get('results', [])
    except Exception as error:  # the message of a Google error may contain the key
        logger.warning('Place search failed: %s', type(error).__name__)
        return []
    places = []
    for item in found[:MAX_RESULTS]:
        point = item['geometry']['location']
        places.append(Place(point['lat'], point['lng'], item.get('name', ''), item.get('formatted_address', '')))
    return places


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

    query = ' '.join(URL.sub('', text).split())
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
