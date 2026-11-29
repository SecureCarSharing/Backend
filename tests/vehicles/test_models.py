import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.forms.models import model_to_dict
from core.value_objects import Address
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
