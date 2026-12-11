from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from core.value_objects import Address
from reservations.models import RESERVATION_TTL, Reservation
from users.permissions import ROLE_ADMIN
from vehicles.models import Vehicle

pytestmark = pytest.mark.django_db

UserModel = get_user_model()

ADDRESS = {"street": "Via Roma 1", "city": "Milano", "zip_code": "20100"}
OTHER_ADDRESS = {"street": "Via Po 2", "city": "Torino", "zip_code": "10121"}

FIELDS = {"id", "vehicle", "status", "pickup_address", "dropoff_address", "starts_at", "ends_at", "expires_at",
          "cents_per_minute", "total_cents", "created_at", "updated_at"}


def list_url():
    return reverse("reservations-list")


def detail_url(pk):
    return reverse("reservations-detail", kwargs={"pk": pk})


def cancel_url(pk):
    return reverse("reservations-cancel", kwargs={"pk": pk})


@pytest.fixture
def mario():
    return UserModel.objects.create_user(username="mario", email="mario.rossi@example.com", password="x",
                                         first_name="Mario", last_name="Rossi")


@pytest.fixture
def luigi():
    return UserModel.objects.create_user(username="luigi", email="luigi.verdi@example.com", password="x",
                                         first_name="Luigi", last_name="Verdi")


@pytest.fixture
def client(mario):
    client = APIClient()
    client.force_authenticate(mario)
    return client


@pytest.fixture
def panda():
    return Vehicle.objects.create(brand="Fiat", model="Panda", plate="AB123CD", address=ADDRESS)


@pytest.fixture
def golf():
    return Vehicle.objects.create(brand="Volkswagen", model="Golf", plate="EF456GH", address=OTHER_ADDRESS)


@pytest.fixture
def clio():
    return Vehicle.objects.create(brand="Renault", model="Clio", plate="GH789LM", address=ADDRESS)


def book(user, vehicle, created_at=None, **changes):
    data = {"user": user, "vehicle": vehicle, "pickup_address": vehicle.address, "cents_per_minute": 25}
    reservation = Reservation.objects.create(**{**data, **changes})
    if created_at is not None:
        Reservation.objects.filter(pk=reservation.pk).update(created_at=created_at)
        reservation.refresh_from_db()
    return reservation


def ride(user, vehicle, **changes):
    return book(user, vehicle, status="ACTIVE", starts_at=timezone.now() - timedelta(minutes=10), **changes)


def finished(user, vehicle, created_at=None):
    starts_at = timezone.now() - timedelta(hours=1)
    return book(user, vehicle, created_at=created_at, status="COMPLETED", starts_at=starts_at,
                ends_at=starts_at + timedelta(minutes=5), dropoff_address=ADDRESS, total_cents=125)


def cancelled(user, vehicle, created_at=None):
    return book(user, vehicle, created_at=created_at, status="CANCELLED", ends_at=timezone.now())


def expired(user, vehicle):
    return book(user, vehicle, created_at=timezone.now() - RESERVATION_TTL - timedelta(seconds=1))


def ids(response):
    assert response.status_code == status.HTTP_200_OK, response.content
    return [r["id"] for r in response.json()]


def test_anonymous_gets_401(mario, panda, golf):
    r = book(mario, panda)
    client = APIClient()

    assert client.get(list_url()).status_code == status.HTTP_401_UNAUTHORIZED
    assert client.get(detail_url(r.pk)).status_code == status.HTTP_401_UNAUTHORIZED
    assert client.patch(detail_url(r.pk), {"vehicle": golf.pk}, format="json").status_code == 401
    assert client.patch(cancel_url(r.pk)).status_code == status.HTTP_401_UNAUTHORIZED
    r.refresh_from_db()
    assert (r.status, r.vehicle) == ("RESERVED", panda)


def test_no_put_or_delete(client, mario, panda):
    r = book(mario, panda)

    assert client.put(detail_url(r.pk), {}, format="json").status_code == status.HTTP_405_METHOD_NOT_ALLOWED
    assert client.delete(detail_url(r.pk)).status_code == status.HTTP_405_METHOD_NOT_ALLOWED
    assert Reservation.objects.filter(pk=r.pk, status="RESERVED").exists()


def test_list_empty(client):
    assert ids(client.get(list_url())) == []


def test_list_shows_only_own_newest_first(client, mario, luigi, panda, golf, clio):
    old = finished(mario, panda, created_at=timezone.now() - timedelta(days=2))
    middle = cancelled(mario, golf, created_at=timezone.now() - timedelta(days=1))
    new = book(mario, clio)
    book(luigi, panda)

    assert ids(client.get(list_url())) == [new.pk, middle.pk, old.pk]


def test_list_same_time_newest_id_first(client, mario, panda, golf):
    moment = timezone.now() - timedelta(days=1)
    first = finished(mario, panda, created_at=moment)
    second = finished(mario, golf, created_at=moment)

    assert ids(client.get(list_url())) == [second.pk, first.pk]


def test_admin_sees_only_own_reservations(mario, luigi, panda, golf):
    book(mario, panda)
    own = book(luigi, golf)
    luigi.groups.add(Group.objects.get_or_create(name=ROLE_ADMIN)[0])
    client = APIClient()
    client.force_authenticate(luigi)

    assert ids(client.get(list_url())) == [own.pk]


def test_list_reserved_fields(client, mario, panda):
    r = book(mario, panda)

    data = client.get(list_url()).json()[0]
    assert set(data) == FIELDS
    assert data["id"] == r.pk
    assert data["status"] == "RESERVED"
    assert data["vehicle"] == {"id": panda.pk, "plate": "AB 123 CD", "model": "Panda", "address": ADDRESS,
                               "brand": "FIAT"}
    assert data["pickup_address"] == ADDRESS
    assert data["dropoff_address"] is None
    assert data["starts_at"] is data["ends_at"] is data["total_cents"] is None
    assert data["cents_per_minute"] == 25
    assert data["expires_at"] is not None


def test_list_completed_fields(client, mario, panda):
    finished(mario, panda)

    data = client.get(list_url()).json()[0]
    assert data["status"] == "COMPLETED"
    assert data["expires_at"] is None
    assert data["dropoff_address"] == ADDRESS
    assert data["total_cents"] == 125
    assert data["starts_at"] is not None
    assert data["ends_at"] is not None


def test_list_expires_own_lapsed_reservations(client, mario, luigi, panda, golf):
    mine = expired(mario, panda)
    theirs = expired(luigi, golf)

    data = client.get(list_url()).json()
    assert [(r["id"], r["status"], r["expires_at"]) for r in data] == [(mine.pk, "CANCELLED", None)]
    mine.refresh_from_db()
    theirs.refresh_from_db()
    assert mine.status == "CANCELLED"
    assert mine.ends_at == mine.created_at + RESERVATION_TTL
    assert theirs.status == "RESERVED"


def test_list_keeps_reservation_not_yet_expired(client, mario, panda):
    r = book(mario, panda, created_at=timezone.now() - RESERVATION_TTL + timedelta(seconds=30))

    assert client.get(list_url()).json()[0]["status"] == "RESERVED"
    r.refresh_from_db()
    assert r.status == "RESERVED"


def test_detail(client, mario, panda):
    r = book(mario, panda)

    response = client.get(detail_url(r.pk))
    assert response.status_code == status.HTTP_200_OK
    assert response.json()["id"] == r.pk
    assert "user" not in response.json()


def test_detail_expires_lapsed_reservation(client, mario, panda):
    r = expired(mario, panda)

    assert client.get(detail_url(r.pk)).json()["status"] == "CANCELLED"


def test_detail_of_other_user_gives_404(client, luigi, panda):
    r = book(luigi, panda)

    assert client.get(detail_url(r.pk)).status_code == status.HTTP_404_NOT_FOUND


@pytest.mark.parametrize("pk", [9999, "abc"])
def test_detail_missing_gives_404(client, pk):
    assert client.get(detail_url(pk)).status_code == status.HTTP_404_NOT_FOUND


def test_change_vehicle(client, mario, panda, golf):
    r = book(mario, panda)
    created_at, expires_at = r.created_at, r.expires_at

    response = client.patch(detail_url(r.pk), {"vehicle": golf.pk}, format="json")
    assert response.status_code == status.HTTP_200_OK, response.content
    data = response.json()
    assert data["vehicle"]["id"] == golf.pk
    assert data["pickup_address"] == OTHER_ADDRESS
    assert data["status"] == "RESERVED"
    assert "user" not in data
    r.refresh_from_db()
    assert r.vehicle == golf
    assert r.pickup_address == Address(**OTHER_ADDRESS)
    assert (r.created_at, r.expires_at) == (created_at, expires_at)


def test_change_vehicle_frees_the_old_one(client, mario, luigi, panda, golf):
    r = book(mario, panda)

    assert client.patch(detail_url(r.pk), {"vehicle": golf.pk}, format="json").status_code == 200
    book(luigi, panda)


def test_change_to_vehicle_of_expired_reservation(client, mario, luigi, panda, golf):
    r = book(mario, panda)
    lapsed = expired(luigi, golf)

    response = client.patch(detail_url(r.pk), {"vehicle": golf.pk}, format="json")
    assert response.status_code == status.HTTP_200_OK, response.content
    lapsed.refresh_from_db()
    assert lapsed.status == "CANCELLED"
    assert lapsed.ends_at == lapsed.created_at + RESERVATION_TTL


@pytest.mark.parametrize("make", [book, ride])
def test_change_to_busy_vehicle_gives_409(client, mario, luigi, panda, golf, make):
    r = book(mario, panda)
    make(luigi, golf)

    response = client.patch(detail_url(r.pk), {"vehicle": golf.pk}, format="json")
    assert response.status_code == status.HTTP_409_CONFLICT
    assert response.json()["detail"] == "Il veicolo scelto non è disponibile."
    r.refresh_from_db()
    assert (r.vehicle, r.pickup_address) == (panda, Address(**ADDRESS))


@pytest.mark.parametrize("make", [ride, finished, cancelled, expired])
def test_change_vehicle_only_while_reserved(client, mario, panda, golf, make):
    r = make(mario, panda)
    before = r.status

    response = client.patch(detail_url(r.pk), {"vehicle": golf.pk}, format="json")
    assert response.status_code == status.HTTP_409_CONFLICT
    assert response.json()["detail"] == "La prenotazione non può più essere modificata."
    r.refresh_from_db()
    assert (r.vehicle, r.status) == (panda, before)


@pytest.mark.parametrize("body, message", [
    ({}, "Indica il veicolo."),
    ({"vehicle": None}, "Indica il veicolo."),
    ({"vehicle": 9999}, "Veicolo inesistente."),
    ({"vehicle": "x"}, "Veicolo non valido."),
    ({"vehicle": [1]}, "Veicolo non valido."),
    ({"cents_per_minute": 1}, "Indica il veicolo."),
])
def test_invalid_change_gives_400(client, mario, panda, body, message):
    r = book(mario, panda)

    response = client.patch(detail_url(r.pk), body, format="json")
    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.json() == {"vehicle": [message]}
    r.refresh_from_db()
    assert (r.vehicle, r.cents_per_minute) == (panda, 25)


def test_change_ignores_other_fields(client, mario, luigi, panda, golf):
    r = book(mario, panda)

    body = {"vehicle": golf.pk, "status": "COMPLETED", "user": luigi.pk, "cents_per_minute": 1, "total_cents": 1}
    assert client.patch(detail_url(r.pk), body, format="json").status_code == status.HTTP_200_OK
    r.refresh_from_db()
    assert (r.vehicle, r.status, r.user, r.cents_per_minute, r.total_cents) == (golf, "RESERVED", mario, 25, None)


def test_change_reservation_of_other_user_gives_404(client, luigi, panda, golf):
    r = book(luigi, panda)

    response = client.patch(detail_url(r.pk), {"vehicle": golf.pk}, format="json")
    assert response.status_code == status.HTTP_404_NOT_FOUND
    r.refresh_from_db()
    assert r.vehicle == panda


def test_change_missing_reservation_gives_404(client, golf):
    assert client.patch(detail_url(9999), {"vehicle": golf.pk}, format="json").status_code == 404


def test_cancel(client, mario, panda):
    r = book(mario, panda)

    response = client.patch(cancel_url(r.pk))
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert data["status"] == "CANCELLED"
    assert data["expires_at"] is None
    assert data["ends_at"] is not None
    assert data["total_cents"] is None
    r.refresh_from_db()
    assert r.status == "CANCELLED"
    assert r.ends_at > r.created_at
    assert r.starts_at is None


def test_cancel_ignores_body(client, mario, panda):
    r = book(mario, panda)

    response = client.patch(cancel_url(r.pk), {"status": "COMPLETED", "total_cents": 1}, format="json")
    assert response.status_code == status.HTTP_200_OK
    r.refresh_from_db()
    assert (r.status, r.total_cents) == ("CANCELLED", None)


def test_cancel_frees_user_and_vehicle(client, mario, luigi, panda, golf):
    r = book(mario, panda)

    assert client.patch(cancel_url(r.pk)).status_code == status.HTTP_200_OK
    book(mario, golf)
    book(luigi, panda)


@pytest.mark.parametrize("make", [ride, finished, cancelled])
def test_cancel_only_before_the_ride(client, mario, panda, make):
    r = make(mario, panda)
    before = (r.status, r.ends_at, r.total_cents)

    response = client.patch(cancel_url(r.pk))
    assert response.status_code == status.HTTP_409_CONFLICT
    assert response.json()["detail"] == "Si può annullare solo una prenotazione non ancora avviata."
    r.refresh_from_db()
    assert (r.status, r.ends_at, r.total_cents) == before


def test_cancel_twice_gives_409(client, mario, panda):
    r = book(mario, panda)

    assert client.patch(cancel_url(r.pk)).status_code == status.HTTP_200_OK
    assert client.patch(cancel_url(r.pk)).status_code == status.HTTP_409_CONFLICT


def test_cancel_reservation_of_other_user_gives_404(client, luigi, panda):
    r = book(luigi, panda)

    assert client.patch(cancel_url(r.pk)).status_code == status.HTTP_404_NOT_FOUND
    r.refresh_from_db()
    assert r.status == "RESERVED"


def test_cancel_missing_reservation_gives_404(client):
    assert client.patch(cancel_url(9999)).status_code == status.HTTP_404_NOT_FOUND


def test_schema_documents_reservation_endpoints():
    response = APIClient().get(reverse("schema"))

    assert response.status_code == status.HTTP_200_OK
    schema = response.content.decode()
    assert "/api/v1/reservations/{id}/cancel/" in schema
    assert "/api/v1/admin/reservations/{id}/cancel/" in schema
