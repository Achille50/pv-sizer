import pytest
from engine.load import total_daily_wh, appliance_daily_wh


def test_two_appliances():
    appliances = [
        {"name": "Fan", "watts": 60, "hours": 5, "quantity": 1},
        {"name": "LED lamp", "watts": 9, "hours": 6, "quantity": 4},
    ]
    assert total_daily_wh(appliances) == 516


def test_rejects_more_than_24_hours():
    with pytest.raises(ValueError):
        appliance_daily_wh(60, 25)