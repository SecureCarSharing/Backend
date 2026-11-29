import pytest
from django.core.exceptions import ValidationError
from vehicles.fields import PlateField,BrandField,ModelNameField
from vehicles.value_objects import Plate,Brand,ModelName


# Plate
def test_to_python_from_string():
    assert PlateField().to_python("AB123CD") == Plate(number="AB123CD")

def test_to_python_keeps_value_object():
    plate = Plate(number="AB123CD")
    assert PlateField().to_python(plate) == plate

@pytest.mark.parametrize("plate", ["AB12", "AB125A", "125CC", "AAFF","IA125AA","IA125AQ","OO125AA","U125AA"])
def test_invalid_value_raises_validation_error(plate):
    with pytest.raises(ValidationError):
        PlateField().clean(plate, None)


# Brand
def test_brand_to_python_from_string():
    assert BrandField().to_python("Ferrari") == Brand(name="Ferrari")

def test_brand_31_chars_value_error():
    assert Brand('Ferrari123456789123456789123456') == Brand(name='Ferrari123456789123456789123456')

def test_brand_30_chars_value_error():
    with pytest.raises(ValueError):
        Brand("Ferrari12345678912345678912345")

def test_first_char_not_letter():
    with pytest.raises(ValueError):
        Brand("2a")

def test_single_char_brand():
    with pytest.raises(ValueError):
        Brand("2a")

@pytest.mark.parametrize("brand", ["2a+", "Ab[", "Ferragni.", "Citroën","A","B","McL'aren","Ferrari-"])
def test_third_char_special_brand(brand):
    with pytest.raises(ValueError):
        Brand(brand)


# Model
def test_model_name_to_python_from_string():
    assert ModelNameField().to_python("Model Y") == ModelName(name="Model Y")

def test_model_name_empty():
    with pytest.raises(ValueError):
        ModelName("")

def test_model_name_max_chars():
    with pytest.raises(ValueError):
        ModelName("A" * 51)

@pytest.mark.parametrize("model", ["Mégane", "Série 3", "+.", "Golf-","-Polo","720s."])
def test_model_name_special_names(model):
    with pytest.raises(ValueError):
        ModelName(model)
