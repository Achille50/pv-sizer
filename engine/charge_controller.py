def mppt_min_current_a(array_wp, battery_voltage_v, safety_factor=1.25):
    """Minimum MPPT controller output current, in A."""
    if array_wp <= 0 or battery_voltage_v <= 0:
        raise ValueError("Power and voltage must be > 0")
    if safety_factor < 1:
        raise ValueError("Safety factor must be >= 1")
    return array_wp / battery_voltage_v * safety_factor


def pwm_min_current_a(isc_a, parallel_strings, safety_factor=1.25):
    """Minimum PWM controller current, in A, from module Isc."""
    if isc_a <= 0 or parallel_strings < 1:
        raise ValueError("Isc must be > 0 and strings >= 1")
    if safety_factor < 1:
        raise ValueError("Safety factor must be >= 1")
    return isc_a * parallel_strings * safety_factor