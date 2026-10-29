import pytest
from engine.production import specific_yield_kwh_per_kwp, monthly_production_kwh


def test_specific_yield():
    assert specific_yield_kwh_per_kwp([5.0] * 12, 0.80) == pytest.approx(1460)


def test_monthly_production():
    prod = monthly_production_kwh(2.8, [5.0] * 12, 0.80)
    assert prod[0] == pytest.approx(347.2)  # January, 31 days
    assert sum(prod) == pytest.approx(4088)


def test_rejects_wrong_number_of_months():
    with pytest.raises(ValueError):
        monthly_production_kwh(2.8, [5.0] * 11, 0.80)