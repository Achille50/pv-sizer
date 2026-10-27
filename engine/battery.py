import math

ALLOWED_SYSTEM_VOLTAGES = (12, 24, 48)


def battery_bank_energy_wh(daily_energy_wh, autonomy_days,
                           depth_of_discharge, efficiency=0.90):
    """Nominal battery energy needed, in Wh."""
    if daily_energy_wh <= 0 or autonomy_days <= 0:
        raise ValueError("Daily energy and autonomy days must be > 0")
    if not 0 < depth_of_discharge <= 1:
        raise ValueError("Depth of discharge must be between 0 and 1")
    if not 0 < efficiency <= 1:
        raise ValueError("Efficiency must be between 0 and 1")
    return daily_energy_wh * autonomy_days / (depth_of_discharge * efficiency)


def battery_bank_capacity_ah(energy_wh, system_voltage_v):
    """Battery bank capacity in Ah at the system voltage."""
    if energy_wh <= 0:
        raise ValueError("Energy must be > 0")
    if system_voltage_v not in ALLOWED_SYSTEM_VOLTAGES:
        raise ValueError(f"System voltage must be one of {ALLOWED_SYSTEM_VOLTAGES}")
    return energy_wh / system_voltage_v


def battery_configuration(required_ah, system_voltage_v,
                          battery_voltage_v, battery_ah):
    """Series/parallel layout using identical batteries."""
    if min(required_ah, battery_voltage_v, battery_ah) <= 0:
        raise ValueError("Capacities and voltages must be > 0")
    series = round(system_voltage_v / battery_voltage_v)
    if series < 1 or abs(series * battery_voltage_v - system_voltage_v) > 1e-6:
        raise ValueError("System voltage must be a multiple of battery voltage")
    parallel = math.ceil(round(required_ah / battery_ah, 6))
    return {"series": series, "parallel": parallel, "total": series * parallel}