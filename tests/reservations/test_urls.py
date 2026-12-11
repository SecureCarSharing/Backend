import json
from unittest.mock import patch

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.authtoken.models import Token
from rest_framework.status import (HTTP_200_OK, HTTP_201_CREATED, HTTP_400_BAD_REQUEST, HTTP_401_UNAUTHORIZED,
                                   HTTP_404_NOT_FOUND, HTTP_405_METHOD_NOT_ALLOWED, HTTP_409_CONFLICT)
from rest_framework.test import APIClient

from reservations.models import RESERVATION_TTL, Reservation, ReservationQuerySet
from vehicles.models import Vehicle

pytestmark = pytest.mark.django_db

ADDRESS = {"street": "Via Roma 1", "city": "Milano", "zip_code": "20100"}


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


def create_reservation(owner, vehicle):
    return Reservation.objects.create(user=owner, vehicle=vehicle, pickup_address=ADDRESS, cents_per_minute=25)


@pytest.fixture
def reservation(user, vehicle):
    return create_reservation(user, vehicle)


def get_client(user=None):
    res = APIClient()
    if user is not None:
        token, _ = Token.objects.get_or_create(user=user)
        res.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")
    return res


def parse(response):
    response.render()
    content = response.content.decode()
    return json.loads(content)


def reserve(client, vehicle):
    return client.post(reverse("reservations-list"), data={"vehicle": vehicle.pk}, format="json")


def start_path(reservation):
    return reverse("reservations-start", kwargs={"pk": reservation.pk})


def expire(reservation):
    Reservation.objects.filter(pk=reservation.pk).update(created_at=reservation.created_at - RESERVATION_TTL)


def test_reservation_anon_user_get_unauthorized(reservation, other_vehicle):
    client = get_client()
    responses = [
        reserve(client, other_vehicle),
        client.patch(start_path(reservation)),
    ]
    for response in responses:
        assert response.status_code == HTTP_401_UNAUTHORIZED
    assert Reservation.objects.count() == 1
    reservation.refresh_from_db()
    assert reservation.status == "RESERVED"


def test_reservation_invalid_token_unauthorized(vehicle):
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION="Token 0123456789abcdef0123456789abcdef01234567")
    response = reserve(client, vehicle)
    assert response.status_code == HTTP_401_UNAUTHORIZED
    assert Reservation.objects.count() == 0


def test_reservation_add_a_new_reservation(user, vehicle):
    response = reserve(get_client(user), vehicle)
    assert response.status_code == HTTP_201_CREATED
    obj = parse(response)
    assert obj["status"] == "RESERVED"
    assert obj["vehicle"]["id"] == vehicle.pk
    assert obj["pickup_address"] == ADDRESS
    assert obj["cents_per_minute"] == 25
    assert obj["starts_at"] is None
    assert Reservation.objects.get(pk=obj["id"]).user == user


def test_reservation_extra_fields_are_ignored(user, other_user, vehicle):
    data = {"vehicle": vehicle.pk, "user": other_user.pk, "status": "ACTIVE", "cents_per_minute": 1,
            "pickup_address": {"street": "Via Falsa 1", "city": "Roma", "zip_code": "00100"}}
    response = get_client(user).post(reverse("reservations-list"), data=data, format="json")
    assert response.status_code == HTTP_201_CREATED
    obj = parse(response)
    assert obj["status"] == "RESERVED"
    assert obj["cents_per_minute"] == 25
    assert obj["pickup_address"] == ADDRESS
    assert Reservation.objects.get(pk=obj["id"]).user == user


def test_reservation_busy_vehicle_or_user_conflict(other_user, vehicle):
    create_reservation(other_user, vehicle)
    free_user = get_user_model().objects.create_user(username="anna", password="Password123!")
    free_vehicle = Vehicle.objects.create(brand="Fiat", model="Uno", plate="EF789GH", address=ADDRESS)
    cases = [
        (get_client(free_user), vehicle),
        (get_client(other_user), free_vehicle),
    ]
    for client, wanted in cases:
        response = reserve(client, wanted)
        assert response.status_code == HTTP_409_CONFLICT
    assert Reservation.objects.count() == 1


def test_reservation_expired_are_cancelled_on_create(user, other_user, vehicle, other_vehicle):
    old_of_vehicle = create_reservation(other_user, vehicle)
    old_of_user = create_reservation(user, other_vehicle)
    expire(old_of_vehicle)
    expire(old_of_user)
    response = reserve(get_client(user), vehicle)
    assert response.status_code == HTTP_201_CREATED
    for old in [old_of_vehicle, old_of_user]:
        old.refresh_from_db()
        assert old.status == "CANCELLED"
        assert old.ends_at is not None
        assert old.starts_at is None


def test_reservation_expired_of_others_untouched(user, other_user, vehicle, other_vehicle):
    unrelated = create_reservation(other_user, other_vehicle)
    expire(unrelated)
    response = reserve(get_client(user), vehicle)
    assert response.status_code == HTTP_201_CREATED
    unrelated.refresh_from_db()
    assert unrelated.status == "RESERVED"


def change_vehicle_during_create(change):
    def expire_then_change(queryset, now):
        change()
        return 0
    return patch.object(ReservationQuerySet, "expire", expire_then_change)


def test_reservation_uses_vehicle_address_read_in_transaction(user, vehicle):
    moved = {"street": "Via Po 2", "city": "Torino", "zip_code": "10100"}
    with change_vehicle_during_create(lambda: Vehicle.objects.filter(pk=vehicle.pk).update(address=moved)):
        response = reserve(get_client(user), vehicle)
    assert response.status_code == HTTP_201_CREATED
    assert parse(response)["pickup_address"] == moved


def test_reservation_vehicle_deleted_during_create_conflict(user, vehicle):
    with change_vehicle_during_create(lambda: Vehicle.objects.filter(pk=vehicle.pk).delete()):
        response = reserve(get_client(user), vehicle)
    assert response.status_code == HTTP_409_CONFLICT
    assert Reservation.objects.count() == 0


def test_reservation_wrong_vehicle_bad_request_without_echo(user):
    client = get_client(user)
    values = [999999, "abc", "<script>", "", None]
    for value in values:
        response = client.post(reverse("reservations-list"), data={"vehicle": value}, format="json")
        assert response.status_code == HTTP_400_BAD_REQUEST
        assert "vehicle" in parse(response)
        if value:
            assert str(value) not in response.content.decode()
    response = client.post(reverse("reservations-list"), data={}, format="json")
    assert response.status_code == HTTP_400_BAD_REQUEST
    assert "vehicle" in parse(response)
    assert Reservation.objects.count() == 0


def test_reservation_start(user, reservation):
    response = get_client(user).patch(start_path(reservation))
    assert response.status_code == HTTP_200_OK
    obj = parse(response)
    assert obj["status"] == "ACTIVE"
    assert obj["starts_at"] is not None
    reservation.refresh_from_db()
    assert reservation.status == "ACTIVE"


def test_reservation_start_ignores_body(user, other_user, reservation):
    data = {"status": "COMPLETED", "total_cents": 0, "cents_per_minute": 1, "user": other_user.pk}
    response = get_client(user).patch(start_path(reservation), data=data, format="json")
    assert response.status_code == HTTP_200_OK
    reservation.refresh_from_db()
    assert reservation.status == "ACTIVE"
    assert reservation.total_cents is None
    assert reservation.cents_per_minute == 25
    assert reservation.user == user


def test_reservation_start_not_own_or_missing_not_found(user, other_user, vehicle):
    reservation = create_reservation(other_user, vehicle)
    client = get_client(user)
    paths = [start_path(reservation), reverse("reservations-start", kwargs={"pk": reservation.pk + 1})]
    for path in paths:
        response = client.patch(path)
        assert response.status_code == HTTP_404_NOT_FOUND
    reservation.refresh_from_db()
    assert reservation.status == "RESERVED"


def test_reservation_start_twice_or_expired_conflict(user, other_user, vehicle, other_vehicle):
    started = create_reservation(user, vehicle)
    expired = create_reservation(other_user, other_vehicle)
    assert get_client(user).patch(start_path(started)).status_code == HTTP_200_OK
    expire(expired)
    cases = [(user, started), (other_user, expired)]
    for owner, reservation in cases:
        response = get_client(owner).patch(start_path(reservation))
        assert response.status_code == HTTP_409_CONFLICT
    expired.refresh_from_db()
    assert expired.status == "RESERVED"


def test_reservation_start_other_methods_not_allowed(user, reservation):
    client = get_client(user)
    responses = [client.get(start_path(reservation)), client.delete(start_path(reservation))]
    for response in responses:
        assert response.status_code == HTTP_405_METHOD_NOT_ALLOWED
    assert Reservation.objects.filter(pk=reservation.pk, status="RESERVED").exists()


def test_reservation_schema_documents_start():
    response = APIClient().get(reverse("schema"))
    assert response.status_code == HTTP_200_OK
    assert "/api/v1/reservations/{id}/start/" in response.content.decode()
