import pytest
from engine.pv_array import required_pv_power_wp, modules_needed


def test_required_power_example():
    # 516 / (5.0 * 0.70) = 147.43 Wp
    assert required_pv_power_wp(516, 5.0, 0.70) == pytest.approx(147.43, abs=0.01)


def test_modules_round_up():
    assert modules_needed(147.43, 100) == 2


def test_exact_fit_does_not_add_a_module():
    assert modules_needed(200, 100) == 2


def test_rejects_zero_sun_hours():
    with pytest.raises(ValueError):
        required_pv_power_wp(516, 0, 0.70)