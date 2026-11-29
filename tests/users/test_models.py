import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError

from users.fields import PhoneNumberField
from users.models import UserProfile
from users.value_objects import PhoneNumber

UserModel = get_user_model()


@pytest.mark.django_db
class TestUserProfileModel:
    def test_create_and_retrieve_user_profile(self):
        user = UserModel.objects.create_user(
            username="mario.rossi",
            email="mario.rossi@example.com",
            password="Sicura2026!@#",
        )
        profile = UserProfile.objects.create(user=user, phone=PhoneNumber("3331234567"))
        profile.full_clean()

        fetched = UserProfile.objects.get(pk=profile.pk)
        assert isinstance(fetched.phone, PhoneNumber)
        assert str(fetched.phone) == "3331234567"
        assert str(fetched) == f"UserProfile(user_id={user.pk})"
        assert "mario.rossi@example.com" not in str(fetched)
        assert "3331234567" not in str(fetched)

    def test_phone_number_field_conversions(self):
        field = PhoneNumberField()
        assert field.get_internal_type() == "CharField"
        assert field.from_db_value(None, None, None) is None
        assert field.from_db_value("3331234567", None, None) == PhoneNumber("3331234567")
        assert field.to_python(None) is None
        phone = PhoneNumber("3331234567")
        assert field.to_python(phone) is phone
        assert field.to_python("3331234567") == phone
        assert field.get_prep_value(None) is None
        assert field.get_prep_value(phone) == "3331234567"

        with pytest.raises(ValidationError):
            field.to_python("invalid-phone")
