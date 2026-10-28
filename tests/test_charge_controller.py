import pytest
from engine.charge_controller import mppt_min_current_a, pwm_min_current_a


def test_mppt_current():
    # 200 / 12 * 1.25 = 20.83 A
    assert mppt_min_current_a(200, 12) == pytest.approx(20.83, abs=0.01)


def test_pwm_current():
    assert pwm_min_current_a(9, 2) == pytest.approx(22.5)


def test_rejects_zero_battery_voltage():
    with pytest.raises(ValueError):
        mppt_min_current_a(200, 0)

def test_rejects_zero_array_power():
    with pytest.raises(ValueError):
        mppt_min_current_a(0, 12)

def test_rejects_negative_safety_factor():
    with pytest.raises(ValueError):
        mppt_min_current_a(200, 12, safety_factor=0.5)