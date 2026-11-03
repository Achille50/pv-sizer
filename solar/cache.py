import hashlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

DEFAULT_DIRECTORY = Path("data/cache/solar")
CACHE_PRECISION = 2     # decimal places of latitude/longitude (about 1 km)
MAX_AGE_DAYS = 90


def cache_key(provider, latitude, longitude, tilt, orientation):
    """What identifies a cached result. The provider is part of the key."""
    return {
        "provider": provider,
        "latitude": round(latitude, CACHE_PRECISION),
        "longitude": round(longitude, CACHE_PRECISION),
        "tilt": tilt,
        "orientation": orientation,
    }


class SolarCache:
    def __init__(self, directory=DEFAULT_DIRECTORY, max_age_days=MAX_AGE_DAYS, clock=None):
        self.directory = Path(directory)
        self.max_age = timedelta(days=max_age_days)
        self.clock = clock or (lambda: datetime.now(timezone.utc))

    def _path(self, key):
        text = json.dumps(key, sort_keys=True)
        return self.directory / f"{hashlib.sha256(text.encode('utf-8')).hexdigest()[:32]}.json"

    def lookup(self, key):
        """(resource, is_fresh), or None when nothing usable is stored."""
        try:
            entry = json.loads(self._path(key).read_text(encoding="utf-8"))
            stored_at = datetime.fromisoformat(entry["stored_at"])
            resource = entry["resource"]
            if entry["key"] != key or not isinstance(resource, dict):
                return None
        except (OSError, ValueError, KeyError, TypeError):
            return None   # missing or damaged file: behave as if the cache were empty
        return resource, (self.clock() - stored_at) <= self.max_age

    def store(self, key, resource):
        """Save a result. Failing to write must never break a calculation."""
        try:
            self.directory.mkdir(parents=True, exist_ok=True)
            path = self._path(key)
            entry = {"key": key, "resource": resource,
                     "stored_at": self.clock().isoformat(timespec="seconds")}
            temp = path.with_suffix(".tmp")
            temp.write_text(json.dumps(entry), encoding="utf-8")
            temp.replace(path)   # replace in one step so a crash cannot leave half a file
        except OSError:
            pass