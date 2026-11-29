import pytest
from django.core.exceptions import ValidationError

from vehicles.validators import validate_brand


@pytest.mark.parametrize("value", ["Fiat", "Alfa Romeo", "Mercedes-Benz"])
def test_validate_brand_valid(value):
    validate_brand(value)

@pytest.mark.parametrize("value", ["", "citroen"])
def test_validate_brand_invalid(value):
    with pytest.raises(ValidationError):
        validate_brand(value)