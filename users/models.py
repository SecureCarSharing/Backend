from django.conf import settings
from django.db import models

from .fields import PhoneNumberField


class UserProfile(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="profile",
    )
    phone = PhoneNumberField()

    def __str__(self) -> str:
        return f"UserProfile(user_id={self.user_id})"
