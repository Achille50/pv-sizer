import pytest
from engine.inverter import inverter_requirements, inverter_dc_current_a

APPLIANCES = [
    {"name": "Fan", "watts": 60, "hours": 5, "quantity": 1},
    {"name": "LED lamp", "watts": 9, "hours": 6, "quantity": 4},
    {"name": "Fridge", "watts": 100, "hours": 8, "quantity": 1, "surge_factor": 4},
]


def test_inverter_requirements():
    r = inverter_requirements(APPLIANCES, 1.25)
    assert r["running_w"] == 196
    assert r["continuous_w"] == pytest.approx(245)
    assert r["surge_w"] == pytest.approx(496)


def test_non_simultaneous_load_is_excluded():
    loads = [dict(APPLIANCES[0], simultaneous=False)] + APPLIANCES[1:]
    assert inverter_requirements(loads)["running_w"] == 136


def test_rejects_no_simultaneous_loads():
    with pytest.raises(ValueError):
        inverter_requirements([dict(APPLIANCES[0], simultaneous=False)])


def test_dc_current_12v():
    assert inverter_dc_current_a(1000, 12) == pytest.approx(92.59, abs=0.01)


def test_dc_current_48v_is_four_times_lower():
    assert inverter_dc_current_a(1000, 48) == pytest.approx(23.15, abs=0.01)