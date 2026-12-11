from datetime import datetime, timedelta, timezone as dt_timezone

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from core.value_objects import Address
from reservations.models import RESERVATION_TTL, Reservation
from users.permissions import ROLE_ADMIN, ROLE_FM, ROLE_HR
from vehicles.models import Vehicle

pytestmark = pytest.mark.django_db

UserModel = get_user_model()

ADDRESS = {"street": "Via Roma 1", "city": "Milano", "zip_code": "20100"}
OTHER_ADDRESS = {"street": "Via Po 2", "city": "Torino", "zip_code": "10121"}


def list_url():
    return reverse("admin-reservations-list")


def detail_url(pk):
    return reverse("admin-reservations-detail", kwargs={"pk": pk})


def cancel_url(pk):
    return reverse("admin-reservations-cancel", kwargs={"pk": pk})


@pytest.fixture
def admin_client():
    user = UserModel.objects.create_user(username="admin", password="x")
    user.groups.add(Group.objects.get_or_create(name=ROLE_ADMIN)[0])
    client = APIClient()
    client.force_authenticate(user)
    return client


@pytest.fixture
def mario():
    return UserModel.objects.create_user(username="mario", email="mario.rossi@example.com", password="x",
                                         first_name="Mario", last_name="Rossi")


@pytest.fixture
def luigi():
    return UserModel.objects.create_user(username="luigi", email="luigi.verdi@example.com", password="x",
                                         first_name="Luigi", last_name="Verdi")


@pytest.fixture
def panda():
    return Vehicle.objects.create(brand="Fiat", model="Panda", plate="AB123CD", address=ADDRESS)


@pytest.fixture
def golf():
    return Vehicle.objects.create(brand="Volkswagen", model="Golf", plate="EF456GH", address=OTHER_ADDRESS)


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


def expired(user, vehicle):
    return book(user, vehicle, created_at=timezone.now() - RESERVATION_TTL - timedelta(seconds=1))


def ids(response):
    assert response.status_code == status.HTTP_200_OK, response.content
    return [r["id"] for r in response.json()]


def test_anonymous_gets_401(mario, panda):
    r = book(mario, panda)
    client = APIClient()

    assert client.get(list_url()).status_code == status.HTTP_401_UNAUTHORIZED
    assert client.patch(cancel_url(r.pk)).status_code == status.HTTP_401_UNAUTHORIZED


def test_regular_user_gets_403_even_on_own_reservation(mario, panda):
    r = book(mario, panda)
    client = APIClient()
    client.force_authenticate(mario)

    assert client.get(list_url()).status_code == status.HTTP_403_FORBIDDEN
    assert client.get(detail_url(r.pk)).status_code == status.HTTP_403_FORBIDDEN
    assert client.patch(detail_url(r.pk), {"cents_per_minute": 1}, format="json").status_code == 403
    assert client.patch(cancel_url(r.pk)).status_code == status.HTTP_403_FORBIDDEN
    r.refresh_from_db()
    assert (r.status, r.cents_per_minute) == ("RESERVED", 25)


@pytest.mark.parametrize("role", [None, ROLE_FM, ROLE_HR])
def test_non_admin_role_gets_403(mario, panda, role):
    r = book(mario, panda)
    staff = UserModel.objects.create_user(username="staff", password="x", is_staff=True)
    if role is not None:
        staff.groups.add(Group.objects.get_or_create(name=role)[0])
    client = APIClient()
    client.force_authenticate(staff)

    assert client.get(list_url()).status_code == status.HTTP_403_FORBIDDEN
    assert client.patch(detail_url(r.pk), {"cents_per_minute": 1}, format="json").status_code == 403
    assert client.patch(cancel_url(r.pk)).status_code == status.HTTP_403_FORBIDDEN
    r.refresh_from_db()
    assert (r.status, r.cents_per_minute) == ("RESERVED", 25)


def test_superuser_is_admin(mario, panda):
    r = book(mario, panda)
    client = APIClient()
    client.force_authenticate(UserModel.objects.create_superuser(username="root", password="x"))

    assert ids(client.get(list_url())) == [r.pk]


def test_no_create_put_or_delete(admin_client, mario, panda):
    r = book(mario, panda)

    assert admin_client.post(list_url(), {}, format="json").status_code == status.HTTP_405_METHOD_NOT_ALLOWED
    assert admin_client.put(detail_url(r.pk), {}, format="json").status_code == status.HTTP_405_METHOD_NOT_ALLOWED
    assert admin_client.delete(detail_url(r.pk)).status_code == status.HTTP_405_METHOD_NOT_ALLOWED
    assert Reservation.objects.count() == 1


def test_list_shows_everyone_newest_first(admin_client, mario, luigi, panda, golf):
    old = finished(mario, panda, created_at=timezone.now() - timedelta(days=2))
    new = book(luigi, golf)

    assert ids(admin_client.get(list_url())) == [new.pk, old.pk]


def test_list_includes_user_and_vehicle(admin_client, mario, panda):
    book(mario, panda)

    data = admin_client.get(list_url()).json()[0]
    assert data["user"] == {"id": mario.pk, "email": "mario.rossi@example.com", "name": "Mario", "surname": "Rossi"}
    assert data["vehicle"]["plate"] == "AB 123 CD"
    assert data["status"] == "RESERVED"
    assert data["expires_at"] is not None
    assert data["cents_per_minute"] == 25


def test_list_expires_lapsed_reservations(admin_client, mario, panda):
    r = expired(mario, panda)

    response = admin_client.get(list_url())
    assert response.json()[0]["status"] == "CANCELLED"
    r.refresh_from_db()
    assert r.status == "CANCELLED"
    assert r.ends_at == r.created_at + RESERVATION_TTL


def test_status_filter_sees_lapsed_reservations_as_cancelled(admin_client, mario, panda):
    r = expired(mario, panda)

    assert ids(admin_client.get(list_url(), {"status": "RESERVED"})) == []
    assert ids(admin_client.get(list_url(), {"status": "CANCELLED"})) == [r.pk]


def test_detail(admin_client, mario, panda):
    r = book(mario, panda)

    response = admin_client.get(detail_url(r.pk))
    assert response.status_code == status.HTTP_200_OK
    assert response.json()["user"]["email"] == "mario.rossi@example.com"
    assert admin_client.get(detail_url(r.pk + 1)).status_code == status.HTTP_404_NOT_FOUND
    assert admin_client.get(detail_url("abc")).status_code == status.HTTP_404_NOT_FOUND


def test_detail_expires_lapsed_reservation(admin_client, mario, panda):
    r = expired(mario, panda)

    data = admin_client.get(detail_url(r.pk)).json()
    assert (data["status"], data["expires_at"]) == ("CANCELLED", None)
    r.refresh_from_db()
    assert r.ends_at == r.created_at + RESERVATION_TTL


@pytest.mark.parametrize("query", ["mario", "ROSSI", "mario.rossi@", "Mario Rossi", "  rossi  "])
def test_filter_by_user(admin_client, mario, luigi, panda, golf, query):
    mine = book(mario, panda)
    book(luigi, golf)

    assert ids(admin_client.get(list_url(), {"user": query})) == [mine.pk]


def test_filter_by_user_needs_every_word(admin_client, mario, panda):
    book(mario, panda)

    assert ids(admin_client.get(list_url(), {"user": "Mario Verdi"})) == []


@pytest.mark.parametrize("query", ["AB123CD", "ab 123 cd", "AB-123", "123", "fiat", "Fiat Panda", "pan"])
def test_filter_by_vehicle(admin_client, mario, luigi, panda, golf, query):
    on_panda = book(mario, panda)
    book(luigi, golf)

    assert ids(admin_client.get(list_url(), {"vehicle": query})) == [on_panda.pk]


def test_filter_by_status(admin_client, mario, luigi, panda, golf):
    finished(mario, panda)
    active = ride(luigi, golf)

    assert ids(admin_client.get(list_url(), {"status": "ACTIVE"})) == [active.pk]


def test_filter_by_date(admin_client, mario, panda):
    day = datetime(2026, 11, 20, 12, 0, tzinfo=dt_timezone.utc)
    before = finished(mario, panda, created_at=day - timedelta(days=1))
    during = finished(mario, panda, created_at=day)
    after = finished(mario, panda, created_at=day + timedelta(days=1))

    assert ids(admin_client.get(list_url(), {"date_from": "2026-11-20", "date_to": "2026-11-20"})) == [during.pk]
    assert ids(admin_client.get(list_url(), {"date_from": "2026-11-20"})) == [after.pk, during.pk]
    assert ids(admin_client.get(list_url(), {"date_to": "2026-11-20"})) == [during.pk, before.pk]


def test_filters_combine(admin_client, mario, luigi, panda, golf):
    target = finished(mario, panda)
    finished(mario, golf)
    finished(luigi, panda)

    assert ids(admin_client.get(list_url(), {"user": "mario", "vehicle": "panda", "status": "COMPLETED"})) == [target.pk]


@pytest.mark.parametrize("params", [{"status": "LOST"}, {"date_from": "20/11/2026"}, {"date_to": "domani"},
                                    {"user": "x" * 101}, {"vehicle": "x" * 101}])
def test_invalid_filter_gives_400(admin_client, params):
    assert admin_client.get(list_url(), params).status_code == status.HTTP_400_BAD_REQUEST


def test_change_vehicle(admin_client, mario, panda, golf):
    r = book(mario, panda)

    response = admin_client.patch(detail_url(r.pk), {"vehicle": golf.pk}, format="json")
    assert response.status_code == status.HTTP_200_OK, response.content
    assert response.json()["vehicle"]["id"] == golf.pk
    assert response.json()["user"]["id"] == mario.pk
    r.refresh_from_db()
    assert r.vehicle == golf
    assert r.pickup_address == Address(**OTHER_ADDRESS)


def test_change_to_busy_vehicle_gives_409(admin_client, mario, luigi, panda, golf):
    r = book(mario, panda)
    book(luigi, golf)

    response = admin_client.patch(detail_url(r.pk), {"vehicle": golf.pk}, format="json")
    assert response.status_code == status.HTTP_409_CONFLICT
    assert response.json()["detail"] == "Il veicolo scelto non è disponibile."
    r.refresh_from_db()
    assert r.vehicle == panda


def test_change_to_vehicle_of_expired_reservation(admin_client, mario, luigi, panda, golf):
    r = book(mario, panda)
    lapsed = expired(luigi, golf)

    response = admin_client.patch(detail_url(r.pk), {"vehicle": golf.pk}, format="json")
    assert response.status_code == status.HTTP_200_OK, response.content
    lapsed.refresh_from_db()
    assert lapsed.status == "CANCELLED"
    r.refresh_from_db()
    assert r.vehicle == golf


def test_change_tariff_keeps_vehicle_and_expiry(admin_client, mario, panda):
    r = book(mario, panda)

    data = admin_client.patch(detail_url(r.pk), {"cents_per_minute": 10}, format="json").json()
    assert data["vehicle"]["id"] == panda.pk
    assert data["expires_at"] == r.expires_at.isoformat().replace("+00:00", "Z")


@pytest.mark.parametrize("make", [ride, finished, expired])
def test_change_vehicle_only_while_reserved(admin_client, mario, panda, golf, make):
    r = make(mario, panda)

    response = admin_client.patch(detail_url(r.pk), {"vehicle": golf.pk}, format="json")
    assert response.status_code == status.HTTP_409_CONFLICT
    r.refresh_from_db()
    assert r.vehicle == panda


@pytest.mark.parametrize("make", [book, ride])
def test_change_tariff(admin_client, mario, panda, make):
    r = make(mario, panda)
    before = r.status

    response = admin_client.patch(detail_url(r.pk), {"cents_per_minute": 10}, format="json")
    assert response.status_code == status.HTTP_200_OK, response.content
    assert response.json()["cents_per_minute"] == 10
    r.refresh_from_db()
    assert (r.status, r.cents_per_minute) == (before, 10)


@pytest.mark.parametrize("make", [finished, expired])
def test_change_tariff_of_closed_reservation_gives_409(admin_client, mario, panda, make):
    r = make(mario, panda)

    response = admin_client.patch(detail_url(r.pk), {"cents_per_minute": 10}, format="json")
    assert response.status_code == status.HTTP_409_CONFLICT
    r.refresh_from_db()
    assert r.cents_per_minute == 25


@pytest.mark.parametrize("body", [
    {}, {"status": "CANCELLED"}, {"cents_per_minute": 0}, {"cents_per_minute": 100}, {"cents_per_minute": "x"},
    {"cents_per_minute": 2.5}, {"cents_per_minute": None}, {"vehicle": None}, {"vehicle": 9999}, {"vehicle": "x"},
])
def test_invalid_change_gives_400(admin_client, mario, panda, body):
    r = book(mario, panda)

    response = admin_client.patch(detail_url(r.pk), body, format="json")
    assert response.status_code == status.HTTP_400_BAD_REQUEST
    r.refresh_from_db()
    assert (r.status, r.vehicle, r.cents_per_minute) == ("RESERVED", panda, 25)


def test_change_both_is_all_or_nothing(admin_client, mario, luigi, panda, golf):
    r = book(mario, panda)
    book(luigi, golf)

    response = admin_client.patch(detail_url(r.pk), {"vehicle": golf.pk, "cents_per_minute": 10}, format="json")
    assert response.status_code == status.HTTP_409_CONFLICT
    r.refresh_from_db()
    assert (r.vehicle, r.cents_per_minute) == (panda, 25)


def test_change_both(admin_client, mario, panda, golf):
    r = book(mario, panda)

    response = admin_client.patch(detail_url(r.pk), {"vehicle": golf.pk, "cents_per_minute": 10}, format="json")
    assert response.status_code == status.HTTP_200_OK
    r.refresh_from_db()
    assert (r.vehicle, r.cents_per_minute) == (golf, 10)


def test_ignores_other_fields(admin_client, mario, luigi, panda):
    r = book(mario, panda)

    body = {"cents_per_minute": 10, "status": "COMPLETED", "user": luigi.pk, "total_cents": 1}
    assert admin_client.patch(detail_url(r.pk), body, format="json").status_code == status.HTTP_200_OK
    r.refresh_from_db()
    assert (r.status, r.user, r.total_cents) == ("RESERVED", mario, None)


def test_change_missing_reservation_gives_404(admin_client):
    assert admin_client.patch(detail_url(1), {"cents_per_minute": 10}, format="json").status_code == 404


def test_cancel_reserved(admin_client, mario, panda):
    r = book(mario, panda)

    response = admin_client.patch(cancel_url(r.pk))
    assert response.status_code == status.HTTP_200_OK
    assert response.json()["status"] == "CANCELLED"
    assert response.json()["expires_at"] is None
    r.refresh_from_db()
    assert r.status == "CANCELLED"
    assert r.ends_at is not None


def test_cancel_ride_in_progress_charges_nothing_and_frees_the_vehicle(admin_client, mario, luigi, panda):
    r = ride(mario, panda)

    assert admin_client.patch(cancel_url(r.pk)).status_code == status.HTTP_200_OK
    r.refresh_from_db()
    assert r.status == "CANCELLED"
    assert r.ends_at > r.starts_at
    assert r.total_cents is None
    book(luigi, panda)


@pytest.mark.parametrize("make", [finished, expired])
def test_cancel_closed_reservation_gives_409(admin_client, mario, panda, make):
    r = make(mario, panda)
    before = r.status

    response = admin_client.patch(cancel_url(r.pk))
    assert response.status_code == status.HTTP_409_CONFLICT
    r.refresh_from_db()
    assert r.status == before


def test_cancel_twice_gives_409(admin_client, mario, panda):
    r = book(mario, panda)

    assert admin_client.patch(cancel_url(r.pk)).status_code == status.HTTP_200_OK
    assert admin_client.patch(cancel_url(r.pk)).status_code == status.HTTP_409_CONFLICT


def test_cancel_missing_reservation_gives_404(admin_client):
    assert admin_client.patch(cancel_url(1)).status_code == status.HTTP_404_NOT_FOUND
