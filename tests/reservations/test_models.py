from datetime import datetime, timedelta, timezone

import pytest
import valid8
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from typeguard import TypeCheckError

from core.value_objects import Address
from reservations.models import RESERVATION_TTL, Reservation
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


def reserved(user, vehicle, **changes):
    data = {"user": user, "vehicle": vehicle, "pickup_address": ADDRESS, "cents_per_minute": 25}
    return {**data, **changes}


def active(user, vehicle, **changes):
    data = reserved(user, vehicle, status="ACTIVE", starts_at=START)
    return {**data, **changes}


def completed(user, vehicle, **changes):
    data = active(user, vehicle, status="COMPLETED", ends_at=START + timedelta(minutes=5),
                  dropoff_address=DROPOFF, total_cents=125)
    return {**data, **changes}


def cancelled(user, vehicle, **changes):
    data = active(user, vehicle, status="CANCELLED", ends_at=START + timedelta(minutes=5))
    return {**data, **changes}


def test_create_reserved(user, vehicle):
    r = Reservation.objects.create(**reserved(user, vehicle))
    r.refresh_from_db()

    assert r.status == "RESERVED"
    assert r.starts_at is None
    assert r.ends_at is None
    assert r.dropoff_address is None
    assert r.total_cents is None
    assert r.pickup_address == Address(**ADDRESS)


def test_str(user, vehicle):
    r = Reservation(**reserved(user, vehicle))
    assert str(r) == "Fiat Panda - AB123CD (RESERVED)"


def test_tariff_and_price(user, vehicle):
    r = Reservation(**active(user, vehicle, cents_per_minute=30))

    assert r.tariff == Tariff(Money(30))
    assert r.price(START + timedelta(seconds=61)) == Money(60)
    assert r.price(START + timedelta(days=7)) == Money(302_400)

    for ends_at in [START, START - timedelta(seconds=1), START + timedelta(days=7, seconds=1)]:
        with pytest.raises(valid8.ValidationError):
            r.price(ends_at)


def test_price_requires_active_with_start(user, vehicle):
    wrong_reservations = [
        reserved(user, vehicle),
        cancelled(user, vehicle),
        completed(user, vehicle),
        active(user, vehicle, starts_at=None),
    ]
    for data in wrong_reservations:
        r = Reservation(**data)
        with pytest.raises(valid8.ValidationError):
            r.price(START + timedelta(minutes=5))


def test_missing_tariff(user, vehicle):
    data = reserved(user, vehicle)
    del data["cents_per_minute"]
    with pytest.raises(IntegrityError), transaction.atomic():
        Reservation.objects.create(**data)


def test_one_open_per_vehicle(user, other_user, vehicle):
    for first in [reserved, active]:
        r = Reservation.objects.create(**first(user, vehicle))
        with pytest.raises(IntegrityError), transaction.atomic():
            Reservation.objects.create(**reserved(other_user, vehicle))
        r.delete()


def test_one_open_per_user(user, vehicle, other_vehicle):
    for first in [reserved, active]:
        r = Reservation.objects.create(**first(user, vehicle))
        with pytest.raises(IntegrityError), transaction.atomic():
            Reservation.objects.create(**reserved(user, other_vehicle))
        r.delete()


def test_closed_reservations_do_not_block(user, vehicle):
    Reservation.objects.create(**completed(user, vehicle))
    Reservation.objects.create(**cancelled(user, vehicle))
    Reservation.objects.create(**cancelled(user, vehicle, starts_at=None))
    Reservation.objects.create(**reserved(user, vehicle))

    assert Reservation.objects.count() == 4


def test_ends_after_starts(user, vehicle):
    for ends_at in [START, START - timedelta(seconds=1)]:
        with pytest.raises(IntegrityError), transaction.atomic():
            Reservation.objects.create(**cancelled(user, vehicle, ends_at=ends_at))

    Reservation.objects.create(**cancelled(user, vehicle, ends_at=START + timedelta(seconds=1)))


def test_tariff_range(user, vehicle):
    for cents in [0, 100]:
        with pytest.raises(IntegrityError), transaction.atomic():
            Reservation.objects.create(**reserved(user, vehicle, cents_per_minute=cents))

    for cents in [1, 99]:
        Reservation.objects.create(**reserved(user, vehicle, cents_per_minute=cents)).delete()


def test_total_max(user, vehicle):
    with pytest.raises(IntegrityError), transaction.atomic():
        Reservation.objects.create(**completed(user, vehicle, total_cents=1_000_001))

    Reservation.objects.create(**completed(user, vehicle, total_cents=1_000_000))


def test_status_fields_coherence(user, vehicle):
    later = START + timedelta(minutes=5)
    wrong_data = [
        reserved(user, vehicle, starts_at=START),
        reserved(user, vehicle, ends_at=later),
        reserved(user, vehicle, dropoff_address=DROPOFF),
        reserved(user, vehicle, total_cents=125),
        reserved(user, vehicle, status="PAID"),
        active(user, vehicle, starts_at=None),
        active(user, vehicle, ends_at=later),
        active(user, vehicle, dropoff_address=DROPOFF),
        active(user, vehicle, total_cents=125),
        completed(user, vehicle, starts_at=None),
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
        reserved(user, vehicle),
        active(user, vehicle),
        completed(user, vehicle),
        cancelled(user, vehicle),
        cancelled(user, vehicle, starts_at=None),
        cancelled(user, vehicle, dropoff_address=DROPOFF),
    ]
    for data in correct_data:
        Reservation.objects.create(**data).delete()


def test_full_clean_valid(user, vehicle):
    for data in [reserved(user, vehicle), active(user, vehicle), completed(user, vehicle),
                 cancelled(user, vehicle, starts_at=None)]:
        Reservation(**data).full_clean()


def test_full_clean_field_errors(user, vehicle):
    wrong_fields = [("cents_per_minute", 0), ("cents_per_minute", 100), ("total_cents", 1_000_001)]
    for field, value in wrong_fields:
        with pytest.raises(ValidationError) as exc:
            Reservation(**completed(user, vehicle, **{field: value})).full_clean()
        assert field in exc.value.message_dict


def test_start(user, vehicle):
    r = Reservation.objects.create(**reserved(user, vehicle))
    now = r.created_at + RESERVATION_TTL - timedelta(seconds=1)

    r.start(now)

    assert r.status == "ACTIVE"
    assert r.starts_at == now
    assert r.updated_at == now


def test_start_wrong_status(user, vehicle):
    for data in [active(user, vehicle), completed(user, vehicle), cancelled(user, vehicle)]:
        r = Reservation.objects.create(**data)
        with pytest.raises(valid8.ValidationError):
            r.start(r.created_at + timedelta(seconds=1))
        r.refresh_from_db()
        assert r.status == data["status"]
        assert r.starts_at == START
        r.delete()


def test_start_at_creation_instant(user, vehicle):
    r = Reservation.objects.create(**reserved(user, vehicle))

    r.start(r.created_at)

    assert r.status == "ACTIVE"
    assert r.starts_at == r.created_at


def test_start_expired(user, vehicle):
    r = Reservation.objects.create(**reserved(user, vehicle))
    for now in [r.created_at + RESERVATION_TTL, r.created_at + RESERVATION_TTL + timedelta(seconds=1)]:
        with pytest.raises(valid8.ValidationError):
            r.start(now)
    r.refresh_from_db()
    assert r.status == "RESERVED"
    assert r.starts_at is None


def test_start_before_reservation(user, vehicle):
    r = Reservation.objects.create(**reserved(user, vehicle))
    with pytest.raises(valid8.ValidationError):
        r.start(r.created_at - timedelta(seconds=1))
    r.refresh_from_db()
    assert r.status == "RESERVED"


def test_start_stale_copy(user, vehicle):
    first = Reservation.objects.create(**reserved(user, vehicle))
    second = Reservation.objects.get(pk=first.pk)
    t = first.created_at + timedelta(seconds=1)

    first.start(t)
    with pytest.raises(valid8.ValidationError):
        second.start(t + timedelta(seconds=1))

    second.refresh_from_db()
    assert second.starts_at == t


def test_admin_registered():
    assert admin.site.is_registered(Reservation)


@pytest.fixture
def far_vehicle():
    return Vehicle.objects.create(brand="Fiat", model="Tipo", plate="EF789GH", address=DROPOFF)


def created(data, created_at=None):
    r = Reservation.objects.create(**data)
    if created_at is not None:
        Reservation.objects.filter(pk=r.pk).update(created_at=created_at)
        r.refresh_from_db()
    return r


def test_expires_at(user, vehicle):
    r = created(reserved(user, vehicle))

    assert r.expires_at == r.created_at + RESERVATION_TTL
    assert Reservation(**reserved(user, vehicle)).expires_at is None
    for data in [active(user, vehicle), completed(user, vehicle), cancelled(user, vehicle)]:
        assert Reservation(**data, created_at=START).expires_at is None


def test_expire(user, other_user, vehicle, other_vehicle):
    now = START + RESERVATION_TTL
    lapsed = created(reserved(user, vehicle), created_at=START)
    fresh = created(reserved(other_user, other_vehicle), created_at=START + timedelta(seconds=1))

    assert Reservation.objects.expire(now) == 1

    lapsed.refresh_from_db()
    fresh.refresh_from_db()
    assert (lapsed.status, lapsed.ends_at, lapsed.updated_at) == ("CANCELLED", START + RESERVATION_TTL, now)
    assert (lapsed.starts_at, lapsed.total_cents) == (None, None)
    assert fresh.status == "RESERVED"


def test_expire_frees_user_and_vehicle(user, other_user, vehicle, other_vehicle):
    created(reserved(user, vehicle), created_at=START)

    Reservation.objects.expire(START + RESERVATION_TTL)

    Reservation.objects.create(**reserved(user, other_vehicle))
    Reservation.objects.create(**reserved(other_user, vehicle))


def test_expire_only_reserved(user, vehicle):
    for data in [active(user, vehicle), completed(user, vehicle), cancelled(user, vehicle)]:
        r = created(data, created_at=START)
        assert Reservation.objects.expire(START + timedelta(days=1)) == 0
        r.refresh_from_db()
        assert (r.status, r.ends_at) == (data["status"], data.get("ends_at"))
        r.delete()


def test_expire_respects_filter(user, other_user, vehicle, other_vehicle):
    mine = created(reserved(user, vehicle), created_at=START)
    theirs = created(reserved(other_user, other_vehicle), created_at=START)

    assert Reservation.objects.filter(user=user).expire(START + RESERVATION_TTL) == 1

    mine.refresh_from_db()
    theirs.refresh_from_db()
    assert (mine.status, theirs.status) == ("CANCELLED", "RESERVED")


def test_cancel(user, vehicle):
    r = created(reserved(user, vehicle))
    now = r.created_at + timedelta(seconds=1)

    r.cancel(now)

    assert (r.status, r.ends_at, r.updated_at) == ("CANCELLED", now, now)
    assert (r.starts_at, r.total_cents, r.dropoff_address) == (None, None, None)


def test_cancel_wrong_status(user, vehicle):
    for data in [active(user, vehicle), completed(user, vehicle), cancelled(user, vehicle)]:
        r = created(data)
        with pytest.raises(valid8.ValidationError):
            r.cancel(r.created_at + timedelta(seconds=1))
        r.refresh_from_db()
        assert (r.status, r.ends_at) == (data["status"], data.get("ends_at"))
        r.delete()


def test_cancel_stale_copy(user, vehicle):
    first = created(reserved(user, vehicle))
    second = Reservation.objects.get(pk=first.pk)
    t = first.created_at + timedelta(seconds=1)

    first.cancel(t)
    with pytest.raises(valid8.ValidationError):
        second.cancel(t + timedelta(seconds=1))

    second.refresh_from_db()
    assert second.ends_at == t


def test_cancel_after_start_from_stale_copy(user, vehicle):
    first = created(reserved(user, vehicle))
    second = Reservation.objects.get(pk=first.pk)
    t = first.created_at + timedelta(seconds=1)

    first.start(t)
    with pytest.raises(valid8.ValidationError):
        second.cancel(t + timedelta(seconds=1))

    second.refresh_from_db()
    assert (second.status, second.starts_at, second.ends_at) == ("ACTIVE", t, None)


def test_change_vehicle(user, vehicle, far_vehicle):
    r = created(reserved(user, vehicle))
    created_at = r.created_at
    now = created_at + RESERVATION_TTL - timedelta(seconds=1)

    r.change_vehicle(far_vehicle, now)

    assert (r.vehicle, r.pickup_address, r.status) == (far_vehicle, Address(**DROPOFF), "RESERVED")
    assert (r.created_at, r.updated_at) == (created_at, now)
    assert r.expires_at == created_at + RESERVATION_TTL


def test_change_vehicle_expired(user, vehicle, far_vehicle):
    r = created(reserved(user, vehicle))
    for now in [r.created_at + RESERVATION_TTL, r.created_at + RESERVATION_TTL + timedelta(seconds=1)]:
        with pytest.raises(valid8.ValidationError):
            r.change_vehicle(far_vehicle, now)
    r.refresh_from_db()
    assert (r.vehicle, r.pickup_address) == (vehicle, Address(**ADDRESS))


def test_change_vehicle_before_reservation(user, vehicle, far_vehicle):
    r = created(reserved(user, vehicle))
    with pytest.raises(valid8.ValidationError):
        r.change_vehicle(far_vehicle, r.created_at - timedelta(seconds=1))
    r.refresh_from_db()
    assert r.vehicle == vehicle


def test_change_vehicle_wrong_status(user, vehicle, far_vehicle):
    for data in [active(user, vehicle), completed(user, vehicle), cancelled(user, vehicle)]:
        r = created(data)
        with pytest.raises(valid8.ValidationError):
            r.change_vehicle(far_vehicle, r.created_at + timedelta(seconds=1))
        r.refresh_from_db()
        assert (r.vehicle, r.status) == (vehicle, data["status"])
        r.delete()


def test_change_to_busy_vehicle(user, other_user, vehicle, other_vehicle):
    for make in [reserved, active]:
        r = created(reserved(user, vehicle))
        other = created(make(other_user, other_vehicle))
        with pytest.raises(IntegrityError), transaction.atomic():
            r.change_vehicle(other_vehicle, r.created_at + timedelta(seconds=1))
        r.refresh_from_db()
        assert r.vehicle == vehicle
        r.delete()
        other.delete()


def test_change_to_vehicle_of_expired_reservation(user, other_user, vehicle, other_vehicle):
    lapsed = created(reserved(other_user, other_vehicle), created_at=START)
    r = created(reserved(user, vehicle))

    r.change_vehicle(other_vehicle, r.created_at + timedelta(seconds=1))

    lapsed.refresh_from_db()
    assert r.vehicle == other_vehicle
    assert (lapsed.status, lapsed.ends_at) == ("CANCELLED", START + RESERVATION_TTL)


def test_cancel_by_admin_reserved(user, vehicle):
    r = created(reserved(user, vehicle))
    now = r.created_at + timedelta(seconds=1)

    r.cancel_by_admin(now)

    assert (r.status, r.ends_at, r.updated_at) == ("CANCELLED", now, now)


def test_cancel_by_admin_ride_in_progress(user, vehicle):
    r = created(active(user, vehicle))
    now = START + timedelta(minutes=5)

    r.cancel_by_admin(now)

    assert (r.status, r.starts_at, r.ends_at, r.updated_at) == ("CANCELLED", START, now, now)
    assert (r.total_cents, r.dropoff_address) == (None, None)


def test_cancel_by_admin_ride_needs_end_after_start(user, vehicle):
    r = created(active(user, vehicle))
    for now in [START, START - timedelta(seconds=1)]:
        with pytest.raises(valid8.ValidationError):
            r.cancel_by_admin(now)
    r.refresh_from_db()
    assert (r.status, r.ends_at) == ("ACTIVE", None)


def test_cancel_by_admin_expired(user, vehicle):
    r = created(reserved(user, vehicle))
    for now in [r.created_at + RESERVATION_TTL, r.created_at + RESERVATION_TTL + timedelta(seconds=1)]:
        with pytest.raises(valid8.ValidationError):
            r.cancel_by_admin(now)
    r.refresh_from_db()
    assert r.status == "RESERVED"


def test_cancel_by_admin_closed(user, vehicle):
    for data in [completed(user, vehicle), cancelled(user, vehicle)]:
        r = created(data)
        with pytest.raises(valid8.ValidationError):
            r.cancel_by_admin(START + timedelta(days=1))
        r.refresh_from_db()
        assert (r.status, r.ends_at, r.total_cents) == (data["status"], data["ends_at"], data.get("total_cents"))
        r.delete()


def test_change_tariff(user, vehicle):
    for data in [reserved(user, vehicle), active(user, vehicle)]:
        r = created(data)
        now = r.created_at + timedelta(seconds=1)

        r.change_tariff(10, now)

        assert (r.cents_per_minute, r.status, r.updated_at) == (10, data.get("status", "RESERVED"), now)
        assert r.tariff == Tariff(Money(10))
        r.delete()


@pytest.mark.parametrize("cents", [0, 100, -1, True, 2.5, "10", None])
def test_change_tariff_invalid(user, vehicle, cents):
    r = created(reserved(user, vehicle))
    with pytest.raises((valid8.ValidationError, TypeCheckError)):
        r.change_tariff(cents, r.created_at + timedelta(seconds=1))
    r.refresh_from_db()
    assert r.cents_per_minute == 25


def test_change_tariff_closed(user, vehicle):
    for data in [completed(user, vehicle), cancelled(user, vehicle)]:
        r = created(data)
        with pytest.raises(valid8.ValidationError):
            r.change_tariff(10, r.created_at + timedelta(seconds=1))
        r.refresh_from_db()
        assert r.cents_per_minute == 25
        r.delete()


def test_change_tariff_out_of_time(user, vehicle):
    r = created(reserved(user, vehicle))
    for now in [r.created_at + RESERVATION_TTL, r.created_at - timedelta(seconds=1)]:
        with pytest.raises(valid8.ValidationError):
            r.change_tariff(10, now)
    r.refresh_from_db()
    assert r.cents_per_minute == 25
