import dataclasses
from datetime import datetime, timedelta, timezone

import pytest
from typeguard import TypeCheckError
from valid8 import ValidationError

from reservations.value_objects import DEFAULT_TARIFF, Minutes, Money, Tariff, billable_minutes, compute_price


START = datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)


# Money
def test_money_format():
    wrong_values = [-1, 1_000_001]
    for value in wrong_values:
        with pytest.raises(ValidationError):
            Money(value)

    correct_values = [0, 1234, 1_000_000]
    for value in correct_values:
        assert Money(value).value_in_cents == value


def test_money_wrong_type():
    for value in [1.5, '100', None]:
        with pytest.raises(TypeCheckError):
            Money(value)


def test_money_str():
    assert str(Money(1234)) == '12.34'
    assert str(Money(5)) == '0.05'
    assert str(Money(0)) == '0.00'


def test_money_is_immutable():
    with pytest.raises(dataclasses.FrozenInstanceError):
        Money(100).value_in_cents = 0


# Minutes
def test_minutes_format():
    wrong_values = [-1, 10_081]
    for value in wrong_values:
        with pytest.raises(ValidationError):
            Minutes(value)

    correct_values = [0, 90, 10_080]
    for value in correct_values:
        assert Minutes(value).value == value


def test_minutes_wrong_type():
    for value in [1.0, '5']:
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
def test_billable_minutes_every_started_minute_is_paid():
    assert billable_minutes(START, START + timedelta(microseconds=1)) == Minutes(1)
    assert billable_minutes(START, START + timedelta(seconds=59)) == Minutes(1)
    assert billable_minutes(START, START + timedelta(seconds=60)) == Minutes(1)
    assert billable_minutes(START, START + timedelta(seconds=61)) == Minutes(2)
    assert billable_minutes(START, START + timedelta(hours=2)) == Minutes(120)


def test_billable_minutes_end_must_be_after_start():
    for duration in [timedelta(0), timedelta(seconds=-30)]:
        with pytest.raises(ValidationError):
            billable_minutes(START, START + duration)


def test_billable_minutes_at_most_one_week():
    assert billable_minutes(START, START + timedelta(days=7)) == Minutes(10_080)
    with pytest.raises(ValidationError):
        billable_minutes(START, START + timedelta(days=7, seconds=1))


def test_billable_minutes_wrong_type():
    with pytest.raises(TypeCheckError):
        billable_minutes('2026-12-01 10:00', START)


# compute_price
def test_compute_price_with_default_tariff():
    assert compute_price(DEFAULT_TARIFF, Minutes(0)) == Money(0)
    assert compute_price(DEFAULT_TARIFF, Minutes(1)) == Money(25)
    assert compute_price(DEFAULT_TARIFF, Minutes(10)) == Money(250)


def test_compute_price_too_high():
    with pytest.raises(ValidationError):
        compute_price(Tariff(Money(1000)), Minutes(10_080))


def test_compute_price_wrong_type():
    with pytest.raises(TypeCheckError):
        compute_price(DEFAULT_TARIFF, 10)
