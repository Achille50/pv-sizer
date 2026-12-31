import pytest
from engine.strings import voc_at_temperature, series_limits, array_configuration

MODULE = {"wp": 100, "voc": 22.0, "vmp": 18.0, "isc": 6.0, "imp": 5.55, "temp_coeff_voc": -0.003}
CONTROLLER = {"vmax": 100, "vmppt_min": 30}


def test_voc_rises_when_cold():
    assert voc_at_temperature(22.0, -0.003, 10) == pytest.approx(22.99, abs=0.01)


def test_voc_at_25c_equals_stc():
    assert voc_at_temperature(22.0, -0.003, 25) == pytest.approx(22.0)


def test_rejects_percent_instead_of_fraction():
    with pytest.raises(ValueError):
        voc_at_temperature(22.0, -0.3, 10)


def test_series_limits():
    lim = series_limits(MODULE, CONTROLLER)
    assert lim["vmp_hot_v"] == pytest.approx(15.12, abs=0.01)
    assert lim["vmp_cold_v"] == pytest.approx(19.08, abs=0.01)
    assert lim["temp_coeff_vmp_source"] == "conservative_assumption"
    assert lim["min_series"] == 2
    assert lim["max_series"] == 4


def test_manufacturer_vmp_coefficient_is_used_when_available():
    module = {**MODULE, "temp_coeff_vmp": -0.0045}
    lim = series_limits(module, CONTROLLER)
    assert lim["vmp_hot_v"] == pytest.approx(14.76, abs=0.01)
    assert lim["temp_coeff_vmp_source"] == "equipment_entry"


def test_maximum_mppt_voltage_limits_series_count():
    controller = {**CONTROLLER, "vmppt_max": 60}
    lim = series_limits(MODULE, controller)
    assert lim["max_series"] == 3
    cfg = array_configuration(5, MODULE, controller)
    assert cfg["series"] == 3
    assert cfg["string_vmp_cold_v"] <= 60


def test_configuration_for_5_modules():
    cfg = array_configuration(5, MODULE, CONTROLLER)
    assert (cfg["series"], cfg["parallel"], cfg["total"]) == (3, 2, 6)
    assert cfg["installed_wp"] == 600
    assert cfg["string_voc_cold_v"] == pytest.approx(68.97, abs=0.01)
    assert cfg["array_isc_a"] == 12
    assert cfg["array_imp_a"] == pytest.approx(11.1)


def test_min_series_forces_oversizing():
    # only 1 module needed, but the controller needs at least 2 in series
    cfg = array_configuration(1, MODULE, CONTROLLER)
    assert (cfg["series"], cfg["parallel"], cfg["total"]) == (2, 1, 2)


def test_no_valid_configuration():
    weak_controller = {"vmax": 40, "vmppt_min": 30}
    with pytest.raises(ValueError):
        array_configuration(4, MODULE, weak_controller)