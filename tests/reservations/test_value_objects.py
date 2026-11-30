import dataclasses
from datetime import datetime, timedelta, timezone

import pytest
from typeguard import TypeCheckError
from valid8 import ValidationError

from reservations.value_objects import DEFAULT_TARIFF, Minutes, Money, Tariff, billable_minutes, compute_price


START = datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)


# Money
def test_money_correct_values():
    for cents in [0, 1234, 100_000_000]:
        assert Money(cents).value_in_cents == cents

@pytest.mark.parametrize("cents", [-1, 100_000_001])
def test_money_out_of_range(cents):
    with pytest.raises(ValidationError):
        Money(cents)

@pytest.mark.parametrize("cents", [1.5, "100", None])
def test_money_wrong_type(cents):
    with pytest.raises(TypeCheckError):
        Money(cents)

@pytest.mark.parametrize("cents, text", [(1234, "12.34"), (5, "0.05"), (0, "0.00")])
def test_money_str(cents, text):
    assert str(Money(cents)) == text

def test_money_is_immutable():
    with pytest.raises(dataclasses.FrozenInstanceError):
        Money(100).value_in_cents = 0


# Minutes
def test_minutes_correct_values():
    for value in [0, 90, 525_600]:
        assert Minutes(value).value == value

@pytest.mark.parametrize("value", [-1, 525_601])
def test_minutes_out_of_range(value):
    with pytest.raises(ValidationError):
        Minutes(value)

@pytest.mark.parametrize("value", [1.0, "5"])
def test_minutes_wrong_type(value):
    with pytest.raises(TypeCheckError):
        Minutes(value)


# Tariff
def test_default_tariff():
    assert DEFAULT_TARIFF.per_minute == Money(25)

def test_tariff_cannot_be_free():
    with pytest.raises(ValidationError):
        Tariff(Money(0))

def test_tariff_wrong_type():
    with pytest.raises(TypeCheckError):
        Tariff(25)


# billable_minutes
@pytest.mark.parametrize("duration, minutes", [
    (timedelta(microseconds=1), 1),
    (timedelta(seconds=59), 1),
    (timedelta(seconds=60), 1),
    (timedelta(seconds=61), 2),
    (timedelta(hours=2), 120),
])
def test_billable_minutes_every_started_minute_is_paid(duration, minutes):
    assert billable_minutes(START, START + duration) == Minutes(minutes)

@pytest.mark.parametrize("duration", [timedelta(0), timedelta(seconds=-30)])
def test_billable_minutes_end_must_be_after_start(duration):
    with pytest.raises(ValidationError):
        billable_minutes(START, START + duration)

def test_billable_minutes_more_than_one_year():
    with pytest.raises(ValidationError):
        billable_minutes(START, START + timedelta(days=366))

def test_billable_minutes_wrong_type():
    with pytest.raises(TypeCheckError):
        billable_minutes("2026-12-01 10:00", START)


# compute_price
@pytest.mark.parametrize("minutes, cents", [(0, 0), (1, 25), (10, 250)])
def test_compute_price_with_default_tariff(minutes, cents):
    assert compute_price(DEFAULT_TARIFF, Minutes(minutes)) == Money(cents)

def test_compute_price_too_high():
    with pytest.raises(ValidationError):
        compute_price(Tariff(Money(1000)), Minutes(525_600))

def test_compute_price_wrong_type():
    with pytest.raises(TypeCheckError):
        compute_price(DEFAULT_TARIFF, 10)
