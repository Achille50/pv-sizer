import math
from decimal import Decimal, InvalidOperation, ROUND_CEILING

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
    """Series/parallel layout using identical batteries.

    Decimal arithmetic avoids rounding a required capacity down at a
    parallel-string boundary.
    """
    try:
        required = Decimal(str(required_ah))
        system_voltage = Decimal(str(system_voltage_v))
        battery_voltage = Decimal(str(battery_voltage_v))
        battery_capacity = Decimal(str(battery_ah))
    except (InvalidOperation, TypeError, ValueError):
        raise ValueError("Capacities and voltages must be valid numbers") from None

    values = (required, system_voltage, battery_voltage, battery_capacity)
    if any(not value.is_finite() for value in values):
        raise ValueError("Capacities and voltages must be finite numbers")
    if required <= 0 or battery_voltage <= 0 or battery_capacity <= 0:
        raise ValueError("Capacities and voltages must be > 0")
    if system_voltage not in tuple(Decimal(str(v)) for v in ALLOWED_SYSTEM_VOLTAGES):
        raise ValueError(f"System voltage must be one of {ALLOWED_SYSTEM_VOLTAGES}")

    series_ratio = system_voltage / battery_voltage
    if series_ratio != series_ratio.to_integral_value() or series_ratio < 1:
        raise ValueError("System voltage must be a multiple of battery voltage")
    series = int(series_ratio)

    parallel = int((required / battery_capacity).to_integral_value(
        rounding=ROUND_CEILING
    ))

    # Guard the engineering invariant explicitly: installed capacity must
    # never be below the required capacity.
    if Decimal(parallel) * battery_capacity < required:
        parallel += 1

    return {"series": series, "parallel": parallel, "total": series * parallel}
