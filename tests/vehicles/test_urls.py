import pytest

from django.urls import reverse
from vehicles.models import Vehicle

JSON = "application/json"
ADDRESS = {"street": "Via Roma 1", "city": "Milano", "zip_code": "20100"}

VALID_DATA = {
    "brand": "Fiat",
    "model": "Panda",
    "plate": "AB 123 CD",
    "address": ADDRESS,
}

@pytest.mark.django_db
def test_list(client):
    veicoli = [{**VALID_DATA, "plate": f"AB {100 + i} CD"} for i in range(4)]
    for data in veicoli:
        Vehicle.objects.create(**data)

    response = client.get(reverse("vehicles-list"))
    assert response.status_code == 200
    assert len(response.json()) == len(veicoli)


@pytest.mark.django_db
def test_detail_ok(client):
    v = Vehicle.objects.create(**VALID_DATA)
    url = reverse("vehicles-detail", kwargs={"pk": v.pk})

    response = client.get(url)
    assert response.status_code == 200
    data = response.json()
    assert data["brand"] == "FIAT"
    assert data["model"] == "Panda"
    assert data["plate"] == "AB 123 CD"
    assert data["address"] == VALID_DATA["address"]

@pytest.mark.django_db
def test_create(client):
    response = client.post(reverse("vehicles-list"), VALID_DATA, content_type=JSON)
    assert response.status_code == 201
    assert Vehicle.objects.count() == 1

@pytest.mark.django_db
def test_create_invalid_place(client):
    response = client.post(reverse("vehicles-list"), {**VALID_DATA, "plate": "AB12"}, content_type=JSON)
    assert response.status_code == 400
    assert "plate" in response.json()
    assert Vehicle.objects.count() == 0

@pytest.mark.django_db
def test_create_duplicate_place(client):
    Vehicle.objects.create(**VALID_DATA)
    response = client.post(reverse("vehicles-list"), VALID_DATA, content_type=JSON)
    assert response.status_code == 400
    assert "plate" in response.json()
    assert Vehicle.objects.count() == 1

@pytest.mark.django_db
def test_update_partial(client):
    v = Vehicle.objects.create(**VALID_DATA)
    url = reverse("vehicles-detail", kwargs={"pk": v.pk})
    response = client.patch(url, {"model": "Tipo"}, content_type=JSON)
    assert response.status_code == 200
    assert "model" in response.json()
    assert response.json()["model"] == "Tipo"


@pytest.mark.django_db
def test_delete(client):
    Vehicle.objects.create(**{**VALID_DATA, "plate": "AB123CF"})
    Vehicle.objects.create(**{**VALID_DATA, "plate": "AB124CF"})
    v = Vehicle.objects.create(**{**VALID_DATA, "plate": "AB125CF"})

    response = client.delete(reverse("vehicles-detail", kwargs={"pk": v.pk}))

    assert response.status_code == 204
    assert not Vehicle.objects.filter(pk=v.pk).exists()
    assert Vehicle.objects.count() == 2

@pytest.mark.django_db
def test_retrieve_same(client):
    created = client.post(reverse("vehicles-list"), VALID_DATA, content_type=JSON)
    assert created.status_code == 201

    fetched = client.get(reverse("vehicles-detail", kwargs={"pk": created.json()["id"]}))
    assert fetched.status_code == 200
    assert fetched.json() == created.json()