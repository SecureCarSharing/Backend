import valid8
from django.core.exceptions import ValidationError
from typeguard import TypeCheckError

from .value_objects import Money, Tariff


def validate_cents(value) -> None:
    try:
        Money(value)
    except (valid8.ValidationError, TypeCheckError) as e:
        raise ValidationError('Invalid amount.') from e


def validate_tariff(value) -> None:
    try:
        Tariff(Money(value))
    except (valid8.ValidationError, TypeCheckError) as e:
        raise ValidationError('Invalid tariff.') from e
