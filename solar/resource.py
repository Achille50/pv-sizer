import calendar
import math

from engine.errors import UserError

PROVIDER_NAME = "PVGIS"


def _unit(block):
    """PVGIS v6 writes 'units' in the statistics block and 'unit' elsewhere."""
    return block.get("units") or block.get("unit") or ""


def _monthly_list(block, expected_unit):
    values = block["value"]
    if (not isinstance(values, list) or len(values) != 12
            or not all(isinstance(v, (int, float)) and math.isfinite(v) for v in values)):
        raise ValueError("expected 12 numbers")
    if expected_unit not in _unit(block):
        raise ValueError(f"unexpected unit {_unit(block)!r}")
    return [float(v) for v in values]


def average_days_per_month(start_year, end_year):
    """Mean number of days in each month over the years of a data period."""
    years = range(start_year, end_year + 1)
    return [sum(calendar.monthrange(y, m)[1] for y in years) / len(years)
            for m in range(1, 13)]


def parse_pvgis_performance(data, *, latitude, longitude, tilt, orientation,
                            database, retrieved_at):
    """Turn a PVGIS v6 performance response into a solar-resource dict.

    Uses the monthly global irradiation on the tilted plane (kWh/m2 per month,
    multi-year mean). Peak sun hours = irradiation / days in the month.
    Latitude, longitude, tilt and orientation are the requested values in degrees.
    """
    try:
        stats = data["statistics"]
        performance = data["photovoltaic_performance"]
        irradiation = _monthly_list(
            stats["monthly_global_inclined_irradiance_before_reflectivity_summary"],
            "kWh/m")
        yearly = float(
            stats["yearly_average_global_inclined_irradiance_before_reflectivity"]["value"])
        start_year = int(str(performance["start_time"])[:4])
        end_year = int(str(performance["end_time"])[:4])
    except (KeyError, TypeError, ValueError, AttributeError):
        raise UserError("err.solar_bad_response", provider=PROVIDER_NAME) from None

    try:   # temperature is useful but optional
        temperature = _monthly_list(stats["average_temperature_per_month"], "C")
    except (KeyError, TypeError, ValueError, AttributeError):
        temperature = None
    elevation = (performance.get("elevation") or {}).get("value")

    if (end_year < start_year or yearly <= 0 or min(irradiation) <= 0
            or abs(sum(irradiation) - yearly) > 0.01 * yearly):
        raise UserError("err.solar_bad_response", provider=PROVIDER_NAME)

    days = average_days_per_month(start_year, end_year)
    psh = [h / d for h, d in zip(irradiation, days)]
    if max(psh) > 12:
        raise UserError("err.solar_bad_response", provider=PROVIDER_NAME)

    return {
        "source_kind": "retrieved",
        "provider": PROVIDER_NAME,
        "api_version": "v6",
        "database": database,
        "plane": "tilted",
        "license": None,
        "latitude": latitude,
        "longitude": longitude,
        "elevation_m": elevation,
        "surface_tilt_deg": tilt,
        "surface_orientation_deg": orientation,
        "period": {"start_year": start_year, "end_year": end_year},
        "retrieved_at": retrieved_at,
        "monthly_irradiation_kwh_m2": irradiation,
        "annual_irradiation_kwh_m2": yearly,
        "monthly_psh_h_per_day": psh,
        "monthly_temperature_c": temperature,
    }


def manual_resource(monthly_psh):
    """Peak sun hours typed in by the user (Engineering Mode).

    Always marked as user-provided; never presented as retrieved data.
    """
    if len(monthly_psh) != 12 or any(not 0 < h <= 12 for h in monthly_psh):
        raise UserError("err.psh_range")
    return {
        "source_kind": "manual", "provider": "user", "api_version": None,
        "database": None, "latitude": None, "longitude": None, "elevation_m": None,
        "surface_tilt_deg": None, "surface_orientation_deg": None, "period": None,
        "retrieved_at": None, "monthly_irradiation_kwh_m2": None,
        "annual_irradiation_kwh_m2": None,
        "monthly_psh_h_per_day": [float(h) for h in monthly_psh],
        "monthly_temperature_c": None,
        "plane": None,
        "license": None
    }


def worst_month(resource):
    """(index 0-11, peak sun hours) of the month with the least sun."""
    psh = resource["monthly_psh_h_per_day"]
    index = min(range(12), key=lambda i: psh[i])
    return index, psh[index]