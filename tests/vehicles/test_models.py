from datetime import datetime, timedelta, timezone as dt_timezone

import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.forms.models import model_to_dict
from core.value_objects import Address
from reservations.models import RESERVATION_TTL, Reservation
from vehicles.models import Vehicle
from vehicles.value_objects import Plate

pytestmark = pytest.mark.django_db

ADDRESS = {"street": "Via Roma 1", "city": "Milano", "zip_code": "20100"}

VALID_DATA = {
    "brand": "Fiat",
    "model": "Panda",
    "plate": "AB123CD",
    "address": ADDRESS,
}

def test_create_vehicle():
    v = Vehicle.objects.create(**VALID_DATA)
    v.refresh_from_db()

    assert Vehicle.objects.count() == 1
    assert v.plate == Plate("AB123CD")


def test_str():
    v = Vehicle(**VALID_DATA)
    assert str(v) == "Fiat Panda - AB123CD"


def test_plate_unique():
    Vehicle.objects.create(**VALID_DATA)
    with pytest.raises(IntegrityError), transaction.atomic():
        Vehicle.objects.create(**VALID_DATA)


def test_plate_unique_full_clean():
    Vehicle.objects.create(**VALID_DATA)
    with pytest.raises(ValidationError) as exc:
        Vehicle(**VALID_DATA).full_clean()
    assert "plate" in exc.value.message_dict


@pytest.mark.parametrize("field", ["brand", "model", "plate", "address"])
def test_required_fields(field):
    v = Vehicle(**{**VALID_DATA, field: ""})
    with pytest.raises(ValidationError) as exc:
        v.full_clean()
    assert field in exc.value.message_dict


def test_address_roundtrip():
    v = Vehicle.objects.create(**VALID_DATA)
    v.refresh_from_db()
    assert v.address == Address(**ADDRESS)


def test_address_stored_as_json_object():
    Vehicle.objects.create(**VALID_DATA)
    assert Vehicle.objects.filter(address__city="Milano").exists()


def test_invalid_address_blocks_save():
    with pytest.raises(ValidationError):
        Vehicle.objects.create(**{**VALID_DATA, "address": {"street": "Via Roma 1"}})


def test_address_serialized_as_dict():
    v = Vehicle(**{**VALID_DATA, "address": Address(**ADDRESS)})
    assert model_to_dict(v)["address"] == ADDRESS


# Vehicle.objects.available(now)

DROPOFF = {"street": "Via Po 2", "city": "Milano", "zip_code": "20121"}
START = datetime(2026, 12, 1, 10, 0, tzinfo=dt_timezone.utc)


def make_vehicle(plate):
    return Vehicle.objects.create(**{**VALID_DATA, "plate": plate})


def book(vehicle, **changes):
    user = get_user_model().objects.create_user(username=f"u{get_user_model().objects.count()}", password="x")
    data = {"user": user, "vehicle": vehicle, "pickup_address": ADDRESS, "cents_per_minute": 25}
    return Reservation.objects.create(**{**data, **changes})


def available_pks(now):
    return set(Vehicle.objects.available(now).values_list("pk", flat=True))


def test_available_without_reservations():
    make_vehicle("AB123CD")
    assert Vehicle.objects.available(START).count() == 1


def test_available_excludes_active():
    busy = make_vehicle("AB123CD")
    free = make_vehicle("AB124CD")
    r = book(busy, status="ACTIVE", starts_at=START)
    assert available_pks(r.created_at) == {free.pk}


def test_available_excludes_fresh_reserved():
    busy = make_vehicle("AB123CD")
    free = make_vehicle("AB124CD")
    r = book(busy)
    assert available_pks(r.created_at) == {free.pk}
    assert available_pks(r.created_at + RESERVATION_TTL - timedelta(seconds=1)) == {free.pk}


def test_available_includes_expired_reserved():
    v = make_vehicle("AB123CD")
    r = book(v)
    assert available_pks(r.created_at + RESERVATION_TTL) == {v.pk}


@pytest.mark.parametrize("closed", [
    {"status": "COMPLETED", "starts_at": START, "ends_at": START + timedelta(minutes=5),
     "dropoff_address": DROPOFF, "total_cents": 125},
    {"status": "CANCELLED", "ends_at": START + timedelta(minutes=5)},
])
def test_available_includes_closed_reservations(closed):
    v = make_vehicle("AB123CD")
    r = book(v, **closed)
    assert available_pks(r.created_at) == {v.pk}


def test_available_excludes_vehicle_with_old_and_open_reservations():
    v = make_vehicle("AB123CD")
    book(v, status="CANCELLED", ends_at=START)
    r = book(v, status="ACTIVE", starts_at=START)
    assert available_pks(r.created_at) == set()
