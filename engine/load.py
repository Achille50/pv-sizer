def appliance_daily_wh(watts, hours_per_day, quantity=1):
    """Energy used per day by one appliance type, in Wh."""
    if watts <= 0 or quantity < 1:
        raise ValueError("Watts must be > 0 and quantity >= 1")
    if not 0 < hours_per_day <= 24:
        raise ValueError("Hours per day must be between 0 and 24")
    return watts * hours_per_day * quantity


def total_daily_wh(appliances):
    """Sum of daily Wh for a list of appliance dicts."""
    return sum(
        appliance_daily_wh(a["watts"], a["hours"], a["quantity"])
        for a in appliances
    )