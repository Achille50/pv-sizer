DAYS_IN_MONTH = (31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)  # non-leap year


def _validate(monthly_psh, performance_ratio):
    if len(monthly_psh) != 12:
        raise ValueError("Peak sun hours must have 12 monthly values")
    if any(not 0 < h <= 12 for h in monthly_psh):
        raise ValueError("Each monthly peak sun hours value must be between 0 and 12")
    if not 0 < performance_ratio <= 1:
        raise ValueError("Performance ratio must be between 0 and 1")


def specific_yield_kwh_per_kwp(monthly_psh, performance_ratio):
    """Annual energy per kWp of array, in kWh/kWp/year."""
    _validate(monthly_psh, performance_ratio)
    return sum(h * d for h, d in zip(monthly_psh, DAYS_IN_MONTH)) * performance_ratio


def monthly_production_kwh(array_kwp, monthly_psh, performance_ratio):
    """Estimated production for each month, in kWh (12 values)."""
    if array_kwp <= 0:
        raise ValueError("Array power must be > 0")
    _validate(monthly_psh, performance_ratio)
    return [array_kwp * h * d * performance_ratio
            for h, d in zip(monthly_psh, DAYS_IN_MONTH)]