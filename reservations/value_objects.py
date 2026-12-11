from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from typeguard import check_type
from valid8 import validate


@dataclass(frozen=True, order=True)
class Money:
    value_in_cents: int

    __max_value = 1_000_000

    def __post_init__(self):
        check_type(self.value_in_cents, int)
        validate('value_in_cents', self.value_in_cents, min_value=0, max_value=self.__max_value,
                 custom=lambda v: not isinstance(v, bool))

    def __str__(self):
        return f'{self.value_in_cents // 100}.{self.value_in_cents % 100:02}'


@dataclass(frozen=True, order=True)
class Minutes:
    value: int

    __max_value = 7 * 24 * 60

    def __post_init__(self):
        check_type(self.value, int)
        validate('value', self.value, min_value=0, max_value=self.__max_value,
                 custom=lambda v: not isinstance(v, bool))


@dataclass(frozen=True)
class Tariff:
    per_minute: Money

    __max_value = 99

    def __post_init__(self):
        check_type(self.per_minute, Money)
        validate('per_minute', self.per_minute.value_in_cents, min_value=1, max_value=self.__max_value)


DEFAULT_TARIFF = Tariff(Money(25))


def billable_minutes(starts_at: datetime, ends_at: datetime) -> Minutes:
    check_type(starts_at, datetime)
    check_type(ends_at, datetime)
    validate('starts_at', starts_at, custom=lambda v: v.utcoffset() is not None)
    validate('ends_at', ends_at, custom=lambda v: v.utcoffset() is not None)
    starts_utc = starts_at.astimezone(timezone.utc)
    ends_utc = ends_at.astimezone(timezone.utc)
    validate('ends_at', ends_utc, min_value=starts_utc, min_strict=True)
    duration = ends_utc - starts_utc
    minutes, rest = divmod(duration, timedelta(minutes=1))
    if rest:
        minutes += 1
    return Minutes(minutes)


def compute_price(tariff: Tariff, minutes: Minutes) -> Money:
    check_type(tariff, Tariff)
    check_type(minutes, Minutes)
    return Money(tariff.per_minute.value_in_cents * minutes.value)
