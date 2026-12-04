"""Place search with the public OpenStreetMap Nominatim service.

Follows the Nominatim usage policy: at most one request per second in total, an identifying
User-Agent, cached results, attribution, and no search-as-you-type (the caller searches only
when the user asks).
"""
import hashlib
import http.client
import json
import math
import os
import threading
import time
import urllib.parse
import urllib.request

from engine.errors import UserError

SEARCH_URL = "https://nominatim.openstreetmap.org/search"
APP_NAME = "Solvion/0.1"
MIN_INTERVAL_S = 1.1          # the public service allows at most one request per second
CACHE_DAYS = 30
MAX_RESULTS = 5
MIN_QUERY = 2
MAX_QUERY = 120
MAX_NAME = 200
MAX_RESPONSE_BYTES = 200_000
TIMEOUT_S = 10


ALLOWED_PREFIX = "https://nominatim.openstreetmap.org/"


def http_fetch(url, user_agent):
    """GET a JSON document. Only the fixed Nominatim address is ever requested."""
    if not url.startswith(ALLOWED_PREFIX):
        raise ValueError("unexpected address")
    request = urllib.request.Request(
        url, headers={"User-Agent": user_agent, "Accept": "application/json"})
    # the address was checked above: only the fixed https Nominatim address gets here
    with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:  # nosec B310
        data = response.read(MAX_RESPONSE_BYTES + 1)
    if len(data) > MAX_RESPONSE_BYTES:
        raise ValueError("response too large")
    return json.loads(data.decode("utf-8"))


def _is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _valid_place(place):
    if not isinstance(place, dict):
        return False
    name, lat, lon = place.get("name"), place.get("latitude"), place.get("longitude")
    return (isinstance(name, str) and bool(name) and _is_number(lat) and _is_number(lon)
            and -90 <= lat <= 90 and -180 <= lon <= 180)


def parse_places(raw):
    """Clean a Nominatim answer: keep at most five valid places, drop everything else."""
    if not isinstance(raw, list):
        raise ValueError("unexpected response")
    places = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        try:
            place = {"name": str(item["display_name"]).strip()[:MAX_NAME],
                     "latitude": round(float(item["lat"]), 5),
                     "longitude": round(float(item["lon"]), 5)}
        except (KeyError, TypeError, ValueError):
            continue
        if _valid_place(place):
            places.append(place)
        if len(places) == MAX_RESULTS:
            break
    return places


class PlaceSearch:
    def __init__(self, cache_dir, contact="", fetch=None, clock=time.time, sleep=time.sleep):
        self._dir = cache_dir
        self._fetch = fetch or http_fetch
        self._clock = clock
        self._sleep = sleep
        self._lock = threading.Lock()
        self._last = 0.0
        agent = f"{APP_NAME} (preliminary PV sizing tool"
        self._user_agent = agent + (f"; {contact})" if contact else ")")

    def search(self, query, lang="en"):
        """Places matching a typed name, as [{"name", "latitude", "longitude"}]."""
        text = " ".join(query.split()) if isinstance(query, str) else ""
        if not MIN_QUERY <= len(text) <= MAX_QUERY:
            raise UserError("err.place_query", min=MIN_QUERY, max=MAX_QUERY)
        lang = lang if lang in ("en", "fr") else "en"
        key = hashlib.sha256(f"{lang}\n{text.casefold()}".encode("utf-8")).hexdigest()
        cached = self._read(key)
        if cached is not None:
            return cached
        places = self._live(text, lang)
        self._write(key, places)
        return places

    def _live(self, text, lang):
        params = {"q": text, "format": "jsonv2", "limit": MAX_RESULTS,
                  "accept-language": lang, "dedupe": 1}
        url = SEARCH_URL + "?" + urllib.parse.urlencode(params)
        with self._lock:                       # one request at a time, one second apart
            wait = self._last + MIN_INTERVAL_S - self._clock()
            if wait > 0:
                self._sleep(wait)
            try:
                raw = self._fetch(url, self._user_agent)
            except (OSError, ValueError, http.client.HTTPException):
                raise UserError("err.place_unavailable") from None
            finally:
                self._last = self._clock()
        try:
            return parse_places(raw)
        except ValueError:
            raise UserError("err.place_unavailable") from None

    def _read(self, key):
        try:
            data = json.loads((self._dir / f"{key}.json").read_text(encoding="utf-8"))
            if self._clock() - float(data["saved_at"]) > CACHE_DAYS * 86400:
                return None
            places = data["places"]
            if not isinstance(places, list) or not all(_valid_place(p) for p in places):
                return None
            return places
        except (OSError, ValueError, KeyError, TypeError):
            return None

    def _write(self, key, places):
        try:
            self._dir.mkdir(parents=True, exist_ok=True)
            path = self._dir / f"{key}.json"
            temporary = path.with_suffix(".tmp")
            temporary.write_text(json.dumps({"saved_at": self._clock(), "places": places}),
                                 encoding="utf-8")
            os.replace(temporary, path)
        except OSError:
            pass                                # the cache is an optimisation, never a requirement