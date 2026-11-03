import json
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

from engine.errors import UserError
from solar.resource import PROVIDER_NAME, parse_pvgis_performance

BASE_URL = "https://photovoltaic-geographic-information-system.ec.europa.eu/api/v6"

# Real-irradiance sources in order of preference. CLEAR-SKY is a model without
# clouds, so it is never used for sizing.
PREFERRED_SOURCES = ("SARAH-3", "ERA5")
YEARS = (2014, 2024)   # period used for the multi-year averages


def http_get_json(path, params, timeout=120, attempts=3,
                  opener=urllib.request.urlopen, sleep=time.sleep):
    """GET a PVGIS endpoint and return parsed JSON.

    Retries slow or broken connections and server-side errors, but not
    requests that PVGIS rejected (retrying cannot fix those).
    """
    url = f"{BASE_URL}/{path}?{urllib.parse.urlencode(params)}"
    request = urllib.request.Request(
        url, headers={"Accept": "application/json", "User-Agent": "Solvion/0.1"})
    last_error = "unknown error"
    for attempt in range(1, attempts + 1):
        try:
            with opener(request, timeout=timeout) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as err:
            last_error = f"HTTP {err.code}"
            if err.code != 429 and err.code < 500:
                break
        except (urllib.error.URLError, TimeoutError,
                json.JSONDecodeError, UnicodeDecodeError) as err:
            last_error = str(getattr(err, "reason", err))
        if attempt < attempts:
            sleep(2 * attempt)
    raise UserError("err.solar_unreachable", provider=PROVIDER_NAME, detail=last_error)


def fetch_monthly_resource(latitude, longitude, tilt=10.0, orientation=180.0, *,
                           fetch_json=http_get_json, retrieved_at=None):
    """Monthly solar resource on a tilted plane from PVGIS v6.

    orientation is measured from north (180 = facing south).
    """
    if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
        raise UserError("err.coordinates_range")
    if not (0 <= tilt <= 90 and 0 <= orientation <= 360):
        raise UserError("err.surface_range")

    try:
        available = fetch_json("coverage/available-sources-in-selected-location",
                               {"longitude": longitude, "latitude": latitude}
                               )["irradiance_sources"]
        database = next((s for s in PREFERRED_SOURCES if s in available), None)
    except (KeyError, TypeError):
        raise UserError("err.solar_bad_response", provider=PROVIDER_NAME) from None
    if database is None:
        raise UserError("err.solar_no_coverage", provider=PROVIDER_NAME)

    data = fetch_json("performance/broadband", {
        "longitude": longitude, "latitude": latitude,
        "surface_orientation": orientation, "surface_tilt": tilt,
        "start_time": f"{YEARS[0]}-01-01T00:00:00",
        "end_time": f"{YEARS[1]}-12-31T23:59:59",
        "frequency": "Hourly", "irradiance_source": database,
        "peak-power": 1, "analysis": "Simple", "statistics": "true", "verbose": 0,
    })
    if retrieved_at is None:
        retrieved_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    return parse_pvgis_performance(
        data, latitude=latitude, longitude=longitude, tilt=tilt,
        orientation=orientation, database=database, retrieved_at=retrieved_at)