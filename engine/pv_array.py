import math


def required_pv_power_wp(daily_energy_wh, peak_sun_hours, performance_ratio=0.70):
    """Required PV array power in Wp.

    daily_energy_wh: daily load, Wh/day
    peak_sun_hours: design-month PSH, h/day
    performance_ratio: lumped system losses, 0 < PR <= 1
    """
    if daily_energy_wh <= 0:
        raise ValueError("Daily energy must be > 0")
    if not 0 < peak_sun_hours <= 12:
        raise ValueError("Peak sun hours must be between 0 and 12")
    if not 0 < performance_ratio <= 1:
        raise ValueError("Performance ratio must be between 0 and 1")
    return daily_energy_wh / (peak_sun_hours * performance_ratio)


def modules_needed(required_wp, module_wp):
    """Number of modules, rounded up."""
    if required_wp <= 0 or module_wp <= 0:
        raise ValueError("Powers must be > 0")
    # round() first: floating-point noise like 2.0000000001 must not add a module
    return math.ceil(round(required_wp / module_wp, 6))