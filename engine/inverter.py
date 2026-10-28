def inverter_requirements(appliances, safety_factor=1.25):
    """Minimum inverter ratings, in W.

    Uses optional keys per appliance:
      surge_factor: starting power / rated power (>= 1, default 1)
      simultaneous: can be on together with the others (default True)
    Assumes only one appliance starts at a time.
    """
    if safety_factor < 1:
        raise ValueError("Safety factor must be >= 1")
    running = 0.0
    max_extra = 0.0
    for a in appliances:
        if not a.get("simultaneous", True):
            continue
        surge_factor = a.get("surge_factor", 1)
        if surge_factor < 1:
            raise ValueError("Surge factor must be >= 1")
        running += a["watts"] * a["quantity"]
        max_extra = max(max_extra, a["watts"] * (surge_factor - 1))
    if running <= 0:
        raise ValueError("No simultaneous loads to size the inverter for")
    return {
        "running_w": running,
        "continuous_w": running * safety_factor,
        "surge_w": running + max_extra,
    }


def inverter_dc_current_a(inverter_w, system_voltage_v, efficiency=0.90):
    """Maximum DC current drawn from the battery bank, in A."""
    if inverter_w <= 0 or system_voltage_v <= 0:
        raise ValueError("Power and voltage must be > 0")
    if not 0 < efficiency <= 1:
        raise ValueError("Efficiency must be between 0 and 1")
    return inverter_w / (system_voltage_v * efficiency)