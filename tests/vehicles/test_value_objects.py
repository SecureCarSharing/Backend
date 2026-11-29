import pytest
from django.core.exceptions import ValidationError

from vehicles.fields import PlateField
from vehicles.value_objects import Plate


def test_to_python_from_string():
    assert PlateField().to_python("AB123CD") == Plate(number="AB123CD")


def test_to_python_keeps_value_object():
    plate = Plate(number="AB123CD")
    assert PlateField().to_python(plate) == plate


@pytest.mark.parametrize("plate", ["AB12", "AB125A", "125CC", "AAFF","IA125AA","IA125AQ","OO125AA","U125AA"])
def test_invalid_value_raises_validation_error(plate):
    with pytest.raises(ValidationError):
        PlateField().clean(plate, None)