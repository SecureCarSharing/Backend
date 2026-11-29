from unittest.mock import patch

import pytest
from django.contrib.auth import get_user_model
from django.db import IntegrityError
from django.urls import reverse
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from users.models import UserProfile
from users.serializers import GENERIC_LOGIN_ERROR, GENERIC_REGISTRATION_ERROR

UserModel = get_user_model()


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def registration_payload():
    return {
        "name": "Mario",
        "surname": "Rossi",
        "email": "mario.rossi@example.com",
        "phone": "3331234567",
        "password1": "Sicura2026!@#",
        "password2": "Sicura2026!@#",
    }


@pytest.mark.django_db
class TestAuthEndpoints:
    def test_registration_success(self, api_client, registration_payload):
        url = reverse("rest_register")
        response = api_client.post(url, registration_payload, format="json")

        assert response.status_code == status.HTTP_201_CREATED
        assert "key" in response.data
        assert "password" not in response.data

        user = UserModel.objects.get(email="mario.rossi@example.com")
        assert user.first_name == "Mario"
        assert user.last_name == "Rossi"
        assert user.password != "Sicura2026!@#"
        assert user.check_password("Sicura2026!@#")
        assert str(user.profile.phone) == "3331234567"
        assert Token.objects.filter(user=user, key=response.data["key"]).exists()

    def test_registration_duplicate_email_returns_generic_error(
        self, api_client, registration_payload
    ):
        url = reverse("rest_register")
        first = api_client.post(url, registration_payload, format="json")
        assert first.status_code == status.HTTP_201_CREATED

        second = api_client.post(url, registration_payload, format="json")
        assert second.status_code == status.HTTP_400_BAD_REQUEST
        assert "email" in second.data
        assert str(GENERIC_REGISTRATION_ERROR) in str(second.data["email"][0])

    def test_registration_integrity_error_handled_cleanly(
        self, api_client, registration_payload
    ):
        url = reverse("rest_register")
        with patch(
            "dj_rest_auth.registration.serializers.RegisterSerializer.save",
            side_effect=IntegrityError("duplicate"),
        ):
            response = api_client.post(url, registration_payload, format="json")

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert str(GENERIC_REGISTRATION_ERROR) in str(response.data)

    def test_registration_password_mismatch(self, api_client, registration_payload):
        url = reverse("rest_register")
        payload = {**registration_payload, "password2": "Diversa2026!@#"}
        response = api_client.post(url, payload, format="json")
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    @pytest.mark.parametrize(
        "field,bad_value",
        [
            ("name", "mario"),
            ("surname", "Rossi123"),
            ("email", "Mario@example.com"),
            ("phone", "+441234567890"),
            ("password1", "debole"),
        ],
    )
    def test_registration_rejects_invalid_fields(
        self, api_client, registration_payload, field, bad_value
    ):
        url = reverse("rest_register")
        payload = {**registration_payload, field: bad_value}
        if field == "password1":
            payload["password2"] = bad_value
        response = api_client.post(url, payload, format="json")
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert field in response.data

    def test_login_success_and_token_access(self, api_client, registration_payload):
        api_client.post(reverse("rest_register"), registration_payload, format="json")

        login_response = api_client.post(
            reverse("rest_login"),
            {"email": "mario.rossi@example.com", "password": "Sicura2026!@#"},
            format="json",
        )
        assert login_response.status_code == status.HTTP_200_OK
        token_key = login_response.data["key"]

        api_client.credentials(HTTP_AUTHORIZATION=f"Token {token_key}")
        user_response = api_client.get(reverse("rest_user_details"))
        assert user_response.status_code == status.HTTP_200_OK
        assert user_response.data["name"] == "Mario"
        assert user_response.data["surname"] == "Rossi"
        assert user_response.data["email"] == "mario.rossi@example.com"
        assert user_response.data["phone"] == "3331234567"
        assert "password" not in user_response.data
        assert "username" not in user_response.data

    def test_login_anti_user_enumeration_same_error(
        self, api_client, registration_payload
    ):
        api_client.post(reverse("rest_register"), registration_payload, format="json")
        login_url = reverse("rest_login")

        wrong_pwd = api_client.post(
            login_url,
            {"email": "mario.rossi@example.com", "password": "Sbagliata2026!"},
            format="json",
        )
        nonexistent = api_client.post(
            login_url,
            {"email": "nessuno@example.com", "password": "Sbagliata2026!"},
            format="json",
        )

        user = UserModel.objects.get(email="mario.rossi@example.com")
        user.is_active = False
        user.save()
        inactive = api_client.post(
            login_url,
            {"email": "mario.rossi@example.com", "password": "Sicura2026!@#"},
            format="json",
        )

        assert wrong_pwd.status_code == status.HTTP_400_BAD_REQUEST
        assert nonexistent.status_code == status.HTTP_400_BAD_REQUEST
        assert inactive.status_code == status.HTTP_400_BAD_REQUEST
        assert wrong_pwd.data == nonexistent.data == inactive.data
        assert str(GENERIC_LOGIN_ERROR) in str(wrong_pwd.data)

    def test_login_invalid_email_format(self, api_client):
        response = api_client.post(
            reverse("rest_login"),
            {"email": "INVALID@EMAIL", "password": "Sicura2026!@#"},
            format="json",
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert "email" in response.data

    def test_user_details_requires_authentication(self, api_client):
        response = api_client.get(reverse("rest_user_details"))
        assert response.status_code in (
            status.HTTP_401_UNAUTHORIZED,
            status.HTTP_403_FORBIDDEN,
        )

    def test_user_details_update_and_validation(self, api_client, registration_payload):
        reg = api_client.post(
            reverse("rest_register"), registration_payload, format="json"
        )
        api_client.credentials(HTTP_AUTHORIZATION=f"Token {reg.data['key']}")
        user_url = reverse("rest_user_details")

        patch_ok = api_client.patch(
            user_url,
            {"name": "Luca", "surname": "D'Angelo", "phone": "0984123456"},
            format="json",
        )
        assert patch_ok.status_code == status.HTTP_200_OK
        assert patch_ok.data["name"] == "Luca"
        assert patch_ok.data["surname"] == "D'Angelo"
        assert patch_ok.data["phone"] == "0984123456"

        for field, bad_val in [
            ("name", "luca"),
            ("surname", "123"),
            ("phone", "invalid"),
        ]:
            patch_bad = api_client.patch(user_url, {field: bad_val}, format="json")
            assert patch_bad.status_code == status.HTTP_400_BAD_REQUEST
            assert field in patch_bad.data

    def test_user_details_without_profile_returns_none_phone(self, api_client):
        user = UserModel.objects.create_user(
            username="superuser_cli",
            email="super@example.com",
            password="Sicura2026!@#",
            first_name="Super",
            last_name="Admin",
        )
        token = Token.objects.create(user=user)
        api_client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")

        response = api_client.get(reverse("rest_user_details"))
        assert response.status_code == status.HTTP_200_OK
        assert response.data["phone"] is None

    def test_logout_invalidates_token(self, api_client, registration_payload):
        reg = api_client.post(
            reverse("rest_register"), registration_payload, format="json"
        )
        token_key = reg.data["key"]
        token_client = APIClient()
        token_client.credentials(HTTP_AUTHORIZATION=f"Token {token_key}")

        logout_res = token_client.post(reverse("rest_logout"))
        assert logout_res.status_code == status.HTTP_200_OK
        assert not Token.objects.filter(key=token_key).exists()

        after_logout = token_client.get(reverse("rest_user_details"))
        assert after_logout.status_code in (
            status.HTTP_401_UNAUTHORIZED,
            status.HTTP_403_FORBIDDEN,
        )
