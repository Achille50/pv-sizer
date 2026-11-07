from dataclasses import dataclass
from typing import Callable

from engine.errors import UserError
from solar import nasa_power, pvgis
from solar.cache import cache_key
from solar.resource import PROVIDER_NAME as PVGIS_NAME
from functools import partial

@dataclass(frozen=True)
class Provider:
    name: str
    fetch: Callable    # fetch(latitude, longitude, tilt, orientation) -> resource dict
    uses_tilt: bool    # False: the provider only gives horizontal-plane data


# In order of preference.
PROVIDERS = (
    Provider(PVGIS_NAME, pvgis.fetch_monthly_resource, True),
    Provider(nasa_power.PROVIDER, nasa_power.fetch_monthly_resource, False),
)


class SolarUnavailable(UserError):
    """No provider, and no cached copy, could supply solar data."""

    def __init__(self, attempts):
        super().__init__("err.solar_unavailable")
        self.attempts = attempts


def _key(provider, latitude, longitude, tilt, orientation):
    if provider.uses_tilt:
        return cache_key(provider.name, latitude, longitude, tilt, orientation)
    return cache_key(provider.name, latitude, longitude, 0, None)


def _outcome(resource, origin, index, attempts):
    return {"resource": resource, "origin": origin,
            "is_fallback": index > 0, "attempts": attempts}


def get_solar_resource(latitude, longitude, tilt=10.0, orientation=180.0, *,
                       providers=PROVIDERS, cache=None):
    """Monthly solar resource for a location, from the best source available.

    Returns {"resource", "origin", "is_fallback", "attempts"}.
    origin is "cache", "live" or "stale_cache". Data from different providers
    is never mixed: the result always comes from exactly one provider.
    """
    if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
        raise UserError("err.coordinates_range")
    if not (0 <= tilt <= 90 and 0 <= orientation <= 360):
        raise UserError("err.surface_range")

    attempts = []
    stale = []   # (index, resource) found in the cache but too old

    for index, provider in enumerate(providers):
        key = _key(provider, latitude, longitude, tilt, orientation)
        found = cache.lookup(key) if cache is not None else None
        if found and found[1]:
            attempts.append({"provider": provider.name, "outcome": "cache"})
            return _outcome(found[0], "cache", index, attempts)
        if found:
            stale.append((index, found[0]))
        try:
            resource = provider.fetch(latitude, longitude, tilt, orientation)
        except UserError as error:   # expected failure: try the next provider
            attempts.append({"provider": provider.name, "outcome": "failed",
                             "key": error.key, "params": error.params})
            continue
        if cache is not None:
            cache.store(key, resource)
        attempts.append({"provider": provider.name, "outcome": "live"})
        return _outcome(resource, "live", index, attempts)

    if stale:
        index, resource = stale[0]
        attempts.append({"provider": providers[index].name, "outcome": "stale_cache"})
        return _outcome(resource, "stale_cache", index, attempts)
    raise SolarUnavailable(attempts)

# For web requests, where a person is waiting: shorter timeouts, fewer retries.
INTERACTIVE_PROVIDERS = (
    Provider(
        PVGIS_NAME,
        partial(pvgis.fetch_monthly_resource,
                fetch_json=partial(pvgis.http_get_json, timeout=45, attempts=2)),
        True,
    ),
    Provider(
        nasa_power.PROVIDER,
        partial(nasa_power.fetch_monthly_resource,
                fetch_json=partial(nasa_power.http_get_json, timeout=45, attempts=2)),
        False,
    ),
)