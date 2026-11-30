from datetime import datetime, timedelta, timezone

import pytest
import valid8
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from core.value_objects import Address
from reservations.models import Reservation
from reservations.value_objects import Money, Tariff
from vehicles.models import Vehicle

pytestmark = pytest.mark.django_db

ADDRESS = {"street": "Via Roma 1", "city": "Milano", "zip_code": "20100"}
DROPOFF = {"street": "Via Po 2", "city": "Milano", "zip_code": "20121"}
START = datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)


@pytest.fixture
def user():
    return get_user_model().objects.create_user(username="mario", password="Password123!")


@pytest.fixture
def other_user():
    return get_user_model().objects.create_user(username="luigi", password="Password123!")


@pytest.fixture
def vehicle():
    return Vehicle.objects.create(brand="Fiat", model="Panda", plate="AB123CD", address=ADDRESS)


@pytest.fixture
def other_vehicle():
    return Vehicle.objects.create(brand="Fiat", model="500", plate="CD456EF", address=ADDRESS)


def active(user, vehicle, **changes):
    data = {"user": user, "vehicle": vehicle, "starts_at": START, "pickup_address": ADDRESS, "cents_per_minute": 25}
    return {**data, **changes}


def completed(user, vehicle, **changes):
    data = active(user, vehicle, status="COMPLETED", ends_at=START + timedelta(minutes=5),
                  dropoff_address=DROPOFF, total_cents=125)
    return {**data, **changes}


def cancelled(user, vehicle, **changes):
    data = active(user, vehicle, status="CANCELLED", ends_at=START + timedelta(minutes=5))
    return {**data, **changes}


def test_create_active(user, vehicle):
    r = Reservation.objects.create(**active(user, vehicle))
    r.refresh_from_db()

    assert r.status == "ACTIVE"
    assert r.ends_at is None
    assert r.dropoff_address is None
    assert r.total_cents is None
    assert r.pickup_address == Address(**ADDRESS)


def test_str(user, vehicle):
    r = Reservation(**active(user, vehicle))
    assert str(r) == "Fiat Panda - AB123CD (ACTIVE)"


def test_tariff_and_price(user, vehicle):
    r = Reservation(**active(user, vehicle, cents_per_minute=30))

    assert r.tariff == Tariff(Money(30))
    assert r.price(START + timedelta(seconds=61)) == Money(60)
    assert r.price(START + timedelta(days=7)) == Money(302_400)

    for ends_at in [START, START - timedelta(seconds=1), START + timedelta(days=7, seconds=1)]:
        with pytest.raises(valid8.ValidationError):
            r.price(ends_at)


def test_missing_tariff(user, vehicle):
    data = active(user, vehicle)
    del data["cents_per_minute"]
    with pytest.raises(IntegrityError), transaction.atomic():
        Reservation.objects.create(**data)


def test_one_active_per_vehicle(user, other_user, vehicle):
    Reservation.objects.create(**active(user, vehicle))
    with pytest.raises(IntegrityError), transaction.atomic():
        Reservation.objects.create(**active(other_user, vehicle))


def test_one_active_per_user(user, vehicle, other_vehicle):
    Reservation.objects.create(**active(user, vehicle))
    with pytest.raises(IntegrityError), transaction.atomic():
        Reservation.objects.create(**active(user, other_vehicle))


def test_closed_reservations_do_not_block(user, vehicle):
    Reservation.objects.create(**completed(user, vehicle))
    Reservation.objects.create(**cancelled(user, vehicle))
    Reservation.objects.create(**active(user, vehicle))

    assert Reservation.objects.count() == 3


def test_ends_after_starts(user, vehicle):
    for ends_at in [START, START - timedelta(seconds=1)]:
        with pytest.raises(IntegrityError), transaction.atomic():
            Reservation.objects.create(**cancelled(user, vehicle, ends_at=ends_at))

    Reservation.objects.create(**cancelled(user, vehicle, ends_at=START + timedelta(seconds=1)))


def test_tariff_range(user, vehicle):
    for cents in [0, 100]:
        with pytest.raises(IntegrityError), transaction.atomic():
            Reservation.objects.create(**active(user, vehicle, cents_per_minute=cents))

    for cents in [1, 99]:
        Reservation.objects.create(**active(user, vehicle, cents_per_minute=cents)).delete()


def test_total_max(user, vehicle):
    with pytest.raises(IntegrityError), transaction.atomic():
        Reservation.objects.create(**completed(user, vehicle, total_cents=1_000_001))

    Reservation.objects.create(**completed(user, vehicle, total_cents=1_000_000))


def test_status_fields_coherence(user, vehicle):
    later = START + timedelta(minutes=5)
    wrong_data = [
        active(user, vehicle, ends_at=later),
        active(user, vehicle, dropoff_address=DROPOFF),
        active(user, vehicle, total_cents=125),
        active(user, vehicle, status="PAID"),
        completed(user, vehicle, ends_at=None),
        completed(user, vehicle, dropoff_address=None),
        completed(user, vehicle, total_cents=None),
        cancelled(user, vehicle, ends_at=None),
        cancelled(user, vehicle, total_cents=125),
    ]
    for data in wrong_data:
        with pytest.raises(IntegrityError), transaction.atomic():
            Reservation.objects.create(**data)

    correct_data = [
        active(user, vehicle),
        completed(user, vehicle),
        cancelled(user, vehicle),
        cancelled(user, vehicle, dropoff_address=DROPOFF),
    ]
    for data in correct_data:
        Reservation.objects.create(**data).delete()


def test_full_clean_valid(user, vehicle):
    Reservation(**active(user, vehicle)).full_clean()
    Reservation(**completed(user, vehicle)).full_clean()


def test_full_clean_field_errors(user, vehicle):
    wrong_fields = [("cents_per_minute", 0), ("cents_per_minute", 100), ("total_cents", 1_000_001)]
    for field, value in wrong_fields:
        with pytest.raises(ValidationError) as exc:
            Reservation(**completed(user, vehicle, **{field: value})).full_clean()
        assert field in exc.value.message_dict


def test_admin_registered():
    assert admin.site.is_registered(Reservation)
