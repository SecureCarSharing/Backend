import pytest

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from reservations.models import Reservation
from users.permissions import ROLE_FM
from vehicles.models import Vehicle

ADDRESS = {"street": "Via Roma 1", "city": "Milano", "zip_code": "20100"}

VALID_DATA = {
    "brand": "Fiat",
    "model": "Panda",
    "plate": "AB 123 CD",
    "address": ADDRESS,
}

UserModel = get_user_model()


@pytest.fixture
def anon_client():
    return APIClient()


@pytest.fixture
def user_client(db):
    client = APIClient()
    client.force_authenticate(UserModel.objects.create_user(username="user", password="x"))
    return client


@pytest.fixture
def admin_client(db):
    user = UserModel.objects.create_user(username="admin", password="x")
    user.groups.add(Group.objects.get_or_create(name=ROLE_FM)[0])
    client = APIClient()
    client.force_authenticate(user)
    return client


def book(vehicle, **changes):
    user = UserModel.objects.create_user(username=f"booker{vehicle.pk}", password="x")
    data = {"user": user, "vehicle": vehicle, "pickup_address": ADDRESS, "cents_per_minute": 25}
    return Reservation.objects.create(**{**data, **changes})


def admin_list_url():
    return reverse("admin-vehicles-list")


def admin_detail_url(pk):
    return reverse("admin-vehicles-detail", kwargs={"pk": pk})


# Customer endpoint: /api/v1/vehicles/

@pytest.mark.django_db
def test_list(user_client):
    veicoli = [{**VALID_DATA, "plate": f"AB {100 + i} CD"} for i in range(4)]
    for data in veicoli:
        Vehicle.objects.create(**data)

    response = user_client.get(reverse("vehicles-list"))
    assert response.status_code == status.HTTP_200_OK
    assert len(response.json()) == len(veicoli)


@pytest.mark.django_db
def test_detail_ok(user_client):
    v = Vehicle.objects.create(**VALID_DATA)
    url = reverse("vehicles-detail", kwargs={"pk": v.pk})

    response = user_client.get(url)
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert data["brand"] == "FIAT"
    assert data["model"] == "Panda"
    assert data["plate"] == "AB 123 CD"
    assert data["address"] == VALID_DATA["address"]


@pytest.mark.django_db
def test_list_requires_authentication(anon_client):
    response = anon_client.get(reverse("vehicles-list"))
    assert response.status_code == status.HTTP_401_UNAUTHORIZED


@pytest.mark.django_db
def test_customer_endpoint_is_read_only(user_client):
    v = Vehicle.objects.create(**VALID_DATA)
    detail = reverse("vehicles-detail", kwargs={"pk": v.pk})

    assert user_client.post(reverse("vehicles-list"), {**VALID_DATA, "plate": "ZZ 999 ZZ"},
                            format="json").status_code == status.HTTP_405_METHOD_NOT_ALLOWED
    assert user_client.patch(detail, {"model": "Tipo"}, format="json").status_code == status.HTTP_405_METHOD_NOT_ALLOWED
    assert user_client.delete(detail).status_code == status.HTTP_405_METHOD_NOT_ALLOWED
    assert Vehicle.objects.count() == 1
    assert Vehicle.objects.get(pk=v.pk).model.name == "Panda"


@pytest.mark.django_db
def test_list_shows_only_available(user_client):
    free = Vehicle.objects.create(**VALID_DATA)
    reserved = Vehicle.objects.create(**{**VALID_DATA, "plate": "AB 124 CD"})
    active = Vehicle.objects.create(**{**VALID_DATA, "plate": "AB 125 CD"})
    book(reserved)
    book(active, status="ACTIVE", starts_at=timezone.now())

    response = user_client.get(reverse("vehicles-list"))
    assert response.status_code == status.HTTP_200_OK
    assert [v["id"] for v in response.json()] == [free.pk]


@pytest.mark.django_db
def test_detail_of_busy_vehicle_is_not_found(user_client):
    v = Vehicle.objects.create(**VALID_DATA)
    book(v)

    response = user_client.get(reverse("vehicles-detail", kwargs={"pk": v.pk}))
    assert response.status_code == status.HTTP_404_NOT_FOUND


# Admin endpoint

@pytest.mark.django_db
def test_admin_list(admin_client):
    for i in range(3):
        Vehicle.objects.create(**{**VALID_DATA, "plate": f"AB {100 + i} CD"})

    response = admin_client.get(admin_list_url())
    assert response.status_code == status.HTTP_200_OK
    assert len(response.json()) == 3


@pytest.mark.django_db
def test_admin_list_filter_by_brand(admin_client):
    Vehicle.objects.create(**VALID_DATA)
    Vehicle.objects.create(**{**VALID_DATA, "brand": "Opel", "plate": "AB 124 CD"})

    response = admin_client.get(admin_list_url(), {"brand": "opel"})
    assert response.status_code == status.HTTP_200_OK
    assert [v["plate"] for v in response.json()] == ["AB 124 CD"]


@pytest.mark.django_db
def test_admin_list_includes_busy_vehicles(admin_client):
    free = Vehicle.objects.create(**VALID_DATA)
    busy = Vehicle.objects.create(**{**VALID_DATA, "plate": "AB 124 CD"})
    book(busy, status="ACTIVE", starts_at=timezone.now())

    response = admin_client.get(admin_list_url())
    assert response.status_code == status.HTTP_200_OK
    assert [v["id"] for v in response.json()] == [free.pk, busy.pk]


@pytest.mark.django_db
def test_create(admin_client):
    response = admin_client.post(admin_list_url(), VALID_DATA, format="json")
    assert response.status_code == status.HTTP_201_CREATED
    assert Vehicle.objects.count() == 1


@pytest.mark.django_db
def test_create_invalid_plate(admin_client):
    response = admin_client.post(admin_list_url(), {**VALID_DATA, "plate": "AB12"}, format="json")
    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert "plate" in response.json()
    assert Vehicle.objects.count() == 0


@pytest.mark.django_db
def test_create_duplicate_plate(admin_client):
    Vehicle.objects.create(**VALID_DATA)
    response = admin_client.post(admin_list_url(), VALID_DATA, format="json")
    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert "plate" in response.json()
    assert Vehicle.objects.count() == 1


@pytest.mark.django_db
def test_update_partial(admin_client):
    v = Vehicle.objects.create(**VALID_DATA)
    response = admin_client.patch(admin_detail_url(v.pk), {"model": "Tipo"}, format="json")
    assert response.status_code == status.HTTP_200_OK
    assert response.json()["model"] == "Tipo"


@pytest.mark.django_db
def test_delete(admin_client):
    Vehicle.objects.create(**{**VALID_DATA, "plate": "AB123CF"})
    Vehicle.objects.create(**{**VALID_DATA, "plate": "AB124CF"})
    v = Vehicle.objects.create(**{**VALID_DATA, "plate": "AB125CF"})

    response = admin_client.delete(admin_detail_url(v.pk))

    assert response.status_code == status.HTTP_204_NO_CONTENT
    assert not Vehicle.objects.filter(pk=v.pk).exists()
    assert Vehicle.objects.count() == 2


@pytest.mark.django_db
def test_retrieve_same(admin_client):
    created = admin_client.post(admin_list_url(), VALID_DATA, format="json")
    assert created.status_code == status.HTTP_201_CREATED

    fetched = admin_client.get(admin_detail_url(created.json()["id"]))
    assert fetched.status_code == status.HTTP_200_OK
    assert fetched.json() == created.json()


@pytest.mark.django_db
def test_admin_endpoint_rejects_anonymous(anon_client):
    v = Vehicle.objects.create(**VALID_DATA)

    assert anon_client.get(admin_list_url()).status_code == status.HTTP_401_UNAUTHORIZED
    assert anon_client.post(admin_list_url(), {**VALID_DATA, "plate": "ZZ 999 ZZ"},
                            format="json").status_code == status.HTTP_401_UNAUTHORIZED
    assert anon_client.delete(admin_detail_url(v.pk)).status_code == status.HTTP_401_UNAUTHORIZED
    assert Vehicle.objects.count() == 1


@pytest.mark.django_db
def test_admin_endpoint_rejects_non_staff(user_client):
    v = Vehicle.objects.create(**VALID_DATA)

    assert user_client.get(admin_list_url()).status_code == status.HTTP_403_FORBIDDEN
    assert user_client.get(admin_detail_url(v.pk)).status_code == status.HTTP_403_FORBIDDEN
    assert user_client.post(admin_list_url(), {**VALID_DATA, "plate": "ZZ 999 ZZ"},
                            format="json").status_code == status.HTTP_403_FORBIDDEN
    assert user_client.patch(admin_detail_url(v.pk), {"model": "Tipo"},
                             format="json").status_code == status.HTTP_403_FORBIDDEN
    assert user_client.delete(admin_detail_url(v.pk)).status_code == status.HTTP_403_FORBIDDEN
    assert Vehicle.objects.count() == 1
    assert Vehicle.objects.get(pk=v.pk).model.name == "Panda"
