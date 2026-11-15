from engine.errors import UserError
from solar.resource import manual_resource, worst_month
from solar.service import INTERACTIVE_PROVIDERS, get_solar_resource
from web.forms import MONTHS, parse_number


def _blank(text):
    return not str(text or "").strip()


def default_surface(latitude):
    """Default (tilt, orientation) in degrees for a site.

    A rule of thumb, not an optimisation: tilt about the latitude, at least 10 and
    at most 60 degrees; facing the equator (orientation is measured from north,
    so 180 = south in the northern hemisphere, 0 = north in the southern).
    """
    tilt = max(10, min(round(abs(latitude)), 60))
    orientation = 180 if latitude >= 0 else 0
    return tilt, orientation


def parse_location(values):
    """(latitude, longitude, tilt, orientation) from raw form strings."""
    if _blank(values.get("latitude")) or _blank(values.get("longitude")):
        raise UserError("err.location_required")
    latitude = parse_number(values["latitude"], "err.lat_nan")
    longitude = parse_number(values["longitude"], "err.lon_nan")
    default_tilt, default_orientation = default_surface(latitude)
    tilt = (default_tilt if _blank(values.get("tilt"))
            else parse_number(values["tilt"], "err.tilt_nan"))
    orientation = (default_orientation if _blank(values.get("orientation"))
                   else parse_number(values["orientation"], "err.orientation_nan"))
    return latitude, longitude, tilt, orientation


def parse_manual_psh(values):
    """The 12 typed monthly peak-sun-hour values (Engineering Mode override)."""
    raw = list(values.get("psh") or [])[:12]
    raw += [""] * (12 - len(raw))
    result = []
    for index, text in enumerate(raw):
        month = MONTHS[index]
        value = parse_number(text, "err.psh_month_nan", month=month)
        if not 0 < value <= 12:
            raise UserError("err.psh_month_range", month=month)
        result.append(value)
    return result


def _legacy_psh(values):
    """Sun hours typed in older forms and project files (treated as manual data)."""
    psh = values.get("psh")
    if psh and all(str(v).strip() for v in psh):
        return parse_manual_psh(values)
    single = str(values.get("peak_sun_hours") or "").strip()
    if single:
        return [parse_number(single, "err.psh_nan")] * 12
    return None


def _manual_outcome(resource):
    return {"resource": resource, "origin": "manual", "is_fallback": False, "attempts": []}


def resolve_solar(values, *, cache=None, providers=INTERACTIVE_PROVIDERS):
    """Decide where the solar data comes from and return it.

    Returns {"resource", "origin", "is_fallback", "attempts"}; origin is
    "manual", "cache", "live" or "stale_cache".
    """
    if values.get("manual_solar") == "on":
        return _manual_outcome(manual_resource(parse_manual_psh(values)))
    if _blank(values.get("latitude")) and _blank(values.get("longitude")):
        legacy = _legacy_psh(values)
        if legacy is not None:
            return _manual_outcome(manual_resource(legacy))
    latitude, longitude, tilt, orientation = parse_location(values)
    return get_solar_resource(latitude, longitude, tilt, orientation,
                              providers=providers, cache=cache)


def solar_warnings(outcome):
    """Notices the interface must show next to the data (translated later)."""
    resource = outcome["resource"]
    warnings = []
    if resource["source_kind"] == "manual":
        warnings.append("manual")
    if outcome["is_fallback"]:
        warnings.append("fallback")
    if resource.get("plane") == "horizontal":
        warnings.append("horizontal_plane")
    if outcome["origin"] == "stale_cache":
        warnings.append("stale")
    return warnings

def solar_view(outcome):
    """Everything the templates need to show the data source box."""
    resource = outcome["resource"]
    index, psh = worst_month(resource)
    return {
        "outcome": outcome,
        "resource": resource,
        "warnings": solar_warnings(outcome),
        "design_month": index,
        "design_psh": psh,
    }