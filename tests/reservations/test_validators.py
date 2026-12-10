import pytest
from django.core.exceptions import ValidationError

from reservations.validators import validate_cents, validate_tariff


def test_validate_cents():
    wrong_values = [-1, 1_000_001, True, '5', 1.5, None]
    for value in wrong_values:
        with pytest.raises(ValidationError):
            validate_cents(value)

    correct_values = [0, 125, 1_000_000]
    for value in correct_values:
        validate_cents(value)


def test_validate_tariff():
    wrong_values = [-1, 0, 100, True, '5', 1.5, None]
    for value in wrong_values:
        with pytest.raises(ValidationError):
            validate_tariff(value)

    correct_values = [1, 25, 99]
    for value in correct_values:
        validate_tariff(value)


def test_validator_message_does_not_echo_value():
    with pytest.raises(ValidationError) as exc:
        validate_cents(1_000_001)
    assert '1000001' not in str(exc.value)
