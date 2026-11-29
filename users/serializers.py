from allauth.account.adapter import get_adapter
from allauth.account.models import EmailAddress
from dj_rest_auth.registration.serializers import RegisterSerializer
from dj_rest_auth.serializers import LoginSerializer
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.utils.translation import gettext_lazy as _
from rest_framework import exceptions, serializers

from .models import UserProfile
from .value_objects import Email, PersonName, PhoneNumber

UserModel = get_user_model()

GENERIC_LOGIN_ERROR = _("Unable to log in with provided credentials.")
GENERIC_REGISTRATION_ERROR = _("Unable to complete registration with the provided data.")


class CustomRegisterSerializer(RegisterSerializer):
    username = None
    name = serializers.CharField(required=True, min_length=2, max_length=50)
    surname = serializers.CharField(required=True, min_length=2, max_length=50)
    email = serializers.CharField(required=True, min_length=6, max_length=100, trim_whitespace=False)
    phone = serializers.CharField(required=True, min_length=8, max_length=14, trim_whitespace=False)
    password1 = serializers.CharField(
        write_only=True,
        min_length=12,
        max_length=64,
        trim_whitespace=False,
        style={"input_type": "password"},
    )
    password2 = serializers.CharField(
        write_only=True,
        min_length=12,
        max_length=64,
        trim_whitespace=False,
        style={"input_type": "password"},
    )

    def validate_name(self, value: str) -> str:
        try:
            return str(PersonName(value))
        except ValueError as exc:
            raise serializers.ValidationError(str(exc)) from exc

    def validate_surname(self, value: str) -> str:
        try:
            return str(PersonName(value))
        except ValueError as exc:
            raise serializers.ValidationError(str(exc)) from exc

    def validate_phone(self, value: str) -> str:
        try:
            return str(PhoneNumber(value))
        except ValueError as exc:
            raise serializers.ValidationError(str(exc)) from exc

    def validate_email(self, value: str) -> str:
        try:
            validated_email = str(Email(value))
        except ValueError as exc:
            raise serializers.ValidationError(str(exc)) from exc

        cleaned = get_adapter().clean_email(validated_email)
        if (
            UserModel.objects.filter(email__iexact=cleaned).exists()
            or EmailAddress.objects.filter(email__iexact=cleaned).exists()
        ):
            raise serializers.ValidationError(GENERIC_REGISTRATION_ERROR)
        return cleaned

    def get_cleaned_data(self) -> dict:
        return {
            "email": self.validated_data.get("email", ""),
            "password1": self.validated_data.get("password1", ""),
            "first_name": self.validated_data.get("name", ""),
            "last_name": self.validated_data.get("surname", ""),
        }

    def custom_signup(self, request, user) -> None:
        UserProfile.objects.create(
            user=user,
            phone=PhoneNumber(self.validated_data["phone"]),
        )

    def save(self, request):
        try:
            with transaction.atomic():
                return super().save(request)
        except IntegrityError as exc:
            raise serializers.ValidationError(
                {"non_field_errors": [GENERIC_REGISTRATION_ERROR]}
            ) from exc


class CustomLoginSerializer(LoginSerializer):
    username = None
    email = serializers.CharField(required=True, min_length=6, max_length=100, trim_whitespace=False)
    password = serializers.CharField(
        write_only=True,
        max_length=64,
        trim_whitespace=False,
        style={"input_type": "password"},
    )

    def validate_email(self, value: str) -> str:
        try:
            return str(Email(value))
        except ValueError as exc:
            raise serializers.ValidationError(str(exc)) from exc

    @staticmethod
    def validate_auth_user_status(user) -> None:
        if not user.is_active:
            raise exceptions.ValidationError(GENERIC_LOGIN_ERROR)


class CustomUserDetailsSerializer(serializers.ModelSerializer):
    name = serializers.CharField(source="first_name", min_length=2, max_length=50)
    surname = serializers.CharField(source="last_name", min_length=2, max_length=50)
    phone = serializers.CharField(required=False, min_length=8, max_length=14, trim_whitespace=False)

    class Meta:
        model = UserModel
        fields = ("pk", "name", "surname", "email", "phone")
        read_only_fields = ("pk", "email")

    def validate_name(self, value: str) -> str:
        try:
            return str(PersonName(value))
        except ValueError as exc:
            raise serializers.ValidationError(str(exc)) from exc

    def validate_surname(self, value: str) -> str:
        try:
            return str(PersonName(value))
        except ValueError as exc:
            raise serializers.ValidationError(str(exc)) from exc

    def validate_phone(self, value: str) -> str:
        try:
            return str(PhoneNumber(value))
        except ValueError as exc:
            raise serializers.ValidationError(str(exc)) from exc

    def to_representation(self, instance):
        data = super().to_representation(instance)
        profile = getattr(instance, "profile", None)
        data["phone"] = str(profile.phone) if profile and profile.phone else None
        return data

    def update(self, instance, validated_data):
        phone = validated_data.pop("phone", None)
        with transaction.atomic():
            instance = super().update(instance, validated_data)
            if phone is not None:
                UserProfile.objects.update_or_create(
                    user=instance,
                    defaults={"phone": PhoneNumber(phone)},
                )
        return instance
