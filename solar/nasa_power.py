import math
import re
from datetime import datetime, timezone
from functools import partial

from engine.errors import UserError
from solar.http import get_json
from solar.resource import average_days_per_month

PROVIDER = "NASA POWER"
BASE_URL = "https://power.larc.nasa.gov/api"
http_get_json = partial(get_json, base_url=BASE_URL, provider=PROVIDER)

IRRADIATION = "ALLSKY_SFC_SW_DWN"   # horizontal plane, kWh/m2/day = peak sun hours
TEMPERATURE = "T2M"
MONTH_KEYS = ("JAN", "FEB", "MAR", "APR", "MAY", "JUN",
              "JUL", "AUG", "SEP", "OCT", "NOV", "DEC")


def _monthly(block, fill_value):
    values = [block[m] for m in MONTH_KEYS]
    if any(not isinstance(v, (int, float)) or not math.isfinite(v) or v == fill_value
           for v in values):
        raise ValueError("missing or invalid monthly value")
    return [float(v) for v in values]


def parse_climatology(data, *, latitude, longitude, retrieved_at):
    """Turn a NASA POWER climatology response into a solar-resource dict.

    The values are for the HORIZONTAL plane: tilt is not applied.
    """
    try:
        header = data["header"]
        fill = float(header.get("fill_value", -999.0))
        block = data["properties"]["parameter"][IRRADIATION]
        if "m^2/day" not in data["parameters"][IRRADIATION]["units"]:
            raise ValueError("unexpected unit")
        psh = _monthly(block, fill)
        annual_mean = float(block["ANN"])
        version = header["api"]["version"]
        years = re.findall(r"\b(\d{4})\b", header["range"])
        start_year, end_year = int(years[0]), int(years[1])
        elevation = data["geometry"]["coordinates"][2]
    except (KeyError, IndexError, TypeError, ValueError, AttributeError):
        raise UserError("err.solar_bad_response", provider=PROVIDER) from None

    try:   # temperature is useful but optional
        temperature = _monthly(data["properties"]["parameter"][TEMPERATURE], fill)
    except (KeyError, TypeError, ValueError, AttributeError):
        temperature = None

    days = average_days_per_month(start_year, end_year)
    weighted_mean = sum(p * d for p, d in zip(psh, days)) / sum(days)
    if (end_year < start_year or min(psh) <= 0 or max(psh) > 12
            or annual_mean <= 0 or abs(weighted_mean - annual_mean) > 0.01 * annual_mean):
        raise UserError("err.solar_bad_response", provider=PROVIDER)

    irradiation = [p * d for p, d in zip(psh, days)]
    return {
        "source_kind": "retrieved",
        "provider": PROVIDER,
        "api_version": version,
        "database": ", ".join(header.get("sources") or []) or None,
        "plane": "horizontal",
        "license": "CC BY 4.0",
        "latitude": latitude,
        "longitude": longitude,
        "elevation_m": elevation,
        "surface_tilt_deg": 0.0,
        "surface_orientation_deg": None,
        "period": {"start_year": start_year, "end_year": end_year},
        "retrieved_at": retrieved_at,
        "monthly_irradiation_kwh_m2": irradiation,
        "annual_irradiation_kwh_m2": sum(irradiation),
        "monthly_psh_h_per_day": psh,
        "monthly_temperature_c": temperature,
    }


def fetch_monthly_resource(latitude, longitude, tilt=0.0, orientation=180.0, *,
                           fetch_json=http_get_json, retrieved_at=None):
    """Monthly solar resource from NASA POWER.

    tilt and orientation are accepted so that every provider has the same call,
    but they are NOT applied: the values are for the horizontal plane.
    """
    if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
        raise UserError("err.coordinates_range")
    data = fetch_json("temporal/climatology/point", {
        "latitude": latitude, "longitude": longitude, "community": "re",
        "parameters": f"{IRRADIATION},{TEMPERATURE}", "format": "json",
    })
    if retrieved_at is None:
        retrieved_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    return parse_climatology(data, latitude=latitude, longitude=longitude,
                             retrieved_at=retrieved_at)