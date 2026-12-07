from datetime import datetime, timedelta, timezone

import pytest
import valid8
from django.contrib.auth import get_user_model
from django.utils import timezone as dj_timezone
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient
from typeguard import TypeCheckError

from core.value_objects import Address
from reservations.models import Reservation
from vehicles.models import Vehicle

pytestmark = pytest.mark.django_db
UserModel = get_user_model()

PICKUP = {"street": "Via Roma 1", "city": "Milano", "zip_code": "20100"}
DROPOFF = {"street": "Via Torino 20", "city": "Milano", "zip_code": "20123"}
START = datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)


@pytest.fixture
def user():
    return UserModel.objects.create_user(
        username="mario@example.com",
        email="mario@example.com",
        password="Sicura2026!@#",
    )


@pytest.fixture
def other_user():
    return UserModel.objects.create_user(
        username="luigi@example.com",
        email="luigi@example.com",
        password="Sicura2026!@#",
    )


@pytest.fixture
def vehicle():
    return Vehicle.objects.create(brand="Fiat", model="Panda", plate="AB123CD", address=PICKUP)


def _auth_client(u) -> APIClient:
    token, _ = Token.objects.get_or_create(user=u)
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")
    return client


def test_end_model_completes_reservation_and_updates_vehicle_address(user, vehicle):
    r = Reservation.objects.create(
        user=user,
        vehicle=vehicle,
        status=Reservation.Status.ACTIVE,
        starts_at=START,
        pickup_address=PICKUP,
        cents_per_minute=25,
    )
    end_time = START + timedelta(minutes=4, seconds=10)  # 5 billable minutes -> 125 cents

    r.end(end_time, Address(**DROPOFF))
    vehicle.refresh_from_db()

    assert r.status == Reservation.Status.COMPLETED
    assert r.ends_at == end_time
    assert r.dropoff_address == Address(**DROPOFF)
    assert r.total_cents == 125
    assert r.updated_at == end_time
    assert vehicle.address == Address(**DROPOFF)


def test_end_model_rejects_wrong_status_and_invalid_inputs(user, vehicle):
    reserved = Reservation.objects.create(
        user=user,
        vehicle=vehicle,
        status=Reservation.Status.RESERVED,
        pickup_address=PICKUP,
        cents_per_minute=25,
    )
    with pytest.raises(valid8.ValidationError):
        reserved.end(START + timedelta(minutes=5), Address(**DROPOFF))
    vehicle.refresh_from_db()
    assert vehicle.address == Address(**PICKUP)
    reserved.delete()

    active = Reservation.objects.create(
        user=user,
        vehicle=vehicle,
        status=Reservation.Status.ACTIVE,
        starts_at=START,
        pickup_address=PICKUP,
        cents_per_minute=25,
    )
    with pytest.raises(TypeCheckError):
        active.end(START + timedelta(minutes=5), DROPOFF)

    # Beyond 7 days -> price() fails
    with pytest.raises(valid8.ValidationError):
        active.end(START + timedelta(days=7, seconds=1), Address(**DROPOFF))
    vehicle.refresh_from_db()
    assert vehicle.address == Address(**PICKUP)


def test_end_model_stale_copy_fails(user, vehicle):
    first = Reservation.objects.create(
        user=user,
        vehicle=vehicle,
        status=Reservation.Status.ACTIVE,
        starts_at=START,
        pickup_address=PICKUP,
        cents_per_minute=25,
    )
    second = Reservation.objects.get(pk=first.pk)
    other_dropoff = {"street": "Via Verdi 9", "city": "Milano", "zip_code": "20121"}

    first.end(START + timedelta(minutes=2), Address(**DROPOFF))
    with pytest.raises(valid8.ValidationError):
        second.end(START + timedelta(minutes=3), Address(**other_dropoff))

    vehicle.refresh_from_db()
    assert vehicle.address == Address(**DROPOFF)


def test_end_reservation_endpoint_success_and_vehicle_becomes_available(user, vehicle):
    now = dj_timezone.now()
    r = Reservation.objects.create(
        user=user,
        vehicle=vehicle,
        status=Reservation.Status.ACTIVE,
        starts_at=now - timedelta(minutes=3),
        pickup_address=PICKUP,
        cents_per_minute=25,
    )
    assert not Vehicle.objects.available(now).filter(pk=vehicle.pk).exists()

    client = _auth_client(user)
    list_resp = client.get("/api/v1/reservations/")
    assert list_resp.status_code == 200
    assert len(list_resp.data) == 1
    assert list_resp.data[0]["id"] == r.pk

    resp = client.patch(
        f"/api/v1/reservations/{r.pk}/end/",
        {"dropoff_address": DROPOFF},
        format="json",
    )
    assert resp.status_code == 200
    assert resp.data["status"] == "COMPLETED"
    assert resp.data["dropoff_address"] == DROPOFF
    assert resp.data["total_cents"] >= 75

    vehicle.refresh_from_db()
    assert vehicle.address == Address(**DROPOFF)
    assert Vehicle.objects.available(dj_timezone.now()).filter(pk=vehicle.pk).exists()


def test_end_reservation_endpoint_auth_ownership_and_errors(user, other_user, vehicle):
    now = dj_timezone.now()
    r = Reservation.objects.create(
        user=user,
        vehicle=vehicle,
        status=Reservation.Status.ACTIVE,
        starts_at=now - timedelta(minutes=2),
        pickup_address=PICKUP,
        cents_per_minute=25,
    )

    # Anonymous -> 401
    assert APIClient().patch(
        f"/api/v1/reservations/{r.pk}/end/", {"dropoff_address": DROPOFF}, format="json"
    ).status_code == 401

    # Another user -> 404 (not 403)
    assert _auth_client(other_user).patch(
        f"/api/v1/reservations/{r.pk}/end/", {"dropoff_address": DROPOFF}, format="json"
    ).status_code == 404

    client = _auth_client(user)
    # Invalid address -> 400
    assert client.patch(
        f"/api/v1/reservations/{r.pk}/end/", {"dropoff_address": {"street": "", "city": "", "zip_code": ""}}, format="json"
    ).status_code == 400

    # End once -> 200, end again -> 409
    assert client.patch(
        f"/api/v1/reservations/{r.pk}/end/", {"dropoff_address": DROPOFF}, format="json"
    ).status_code == 200
    assert client.patch(
        f"/api/v1/reservations/{r.pk}/end/", {"dropoff_address": DROPOFF}, format="json"
    ).status_code == 409
