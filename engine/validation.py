from engine.battery import ALLOWED_SYSTEM_VOLTAGES
from engine.errors import UserError

MONTH_NAMES = ("Jan", "Feb", "Mar", "Apr", "May", "Jun",
               "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def _validate_appliances(appliances):
    if not appliances:
        raise UserError("err.no_appliances")
    for a in appliances:
        name = a.get("name", "?")
        if a["watts"] <= 0:
            raise UserError("err.watts_positive", name=name)
        if not 0 < a["hours"] <= 24:
            raise UserError("err.hours_range", name=name)
        if a["quantity"] < 1:
            raise UserError("err.quantity_min", name=name)
        if a.get("surge_factor", 1) < 1:
            raise UserError("err.surge_min", name=name)


def validate_offgrid(inputs):
    """Check the values a user can type, with translatable errors."""
    _validate_appliances(inputs["appliances"])
    if not 0 < inputs["peak_sun_hours"] <= 12:
        raise UserError("err.psh_range")
    if inputs["autonomy_days"] <= 0:
        raise UserError("err.autonomy_positive")
    if not 0 < inputs["depth_of_discharge"] <= 1:
        raise UserError("err.dod_range")
    if inputs["system_voltage_v"] not in ALLOWED_SYSTEM_VOLTAGES:
        allowed = ", ".join(str(v) for v in ALLOWED_SYSTEM_VOLTAGES)
        raise UserError("err.voltage_allowed", allowed=allowed)


def validate_gridtied(inputs):
    """Check the monthly values a user can type, with translatable errors."""
    consumption = inputs["monthly_consumption_kwh"]
    psh = inputs["monthly_psh"]
    if len(consumption) != 12 or len(psh) != 12:
        raise ValueError("Monthly lists must have 12 values")
    for i, (cons, hours) in enumerate(zip(consumption, psh)):
        month = MONTH_NAMES[i]
        if cons < 0:
            raise UserError("err.consumption_negative", month=month)
        if not 0 < hours <= 12:
            raise UserError("err.psh_month_range", month=month)
    if sum(consumption) <= 0:
        raise UserError("err.consumption_zero")