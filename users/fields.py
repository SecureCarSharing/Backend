from django.core.exceptions import ValidationError
from django.db import models

from .value_objects import PhoneNumber


class PhoneNumberField(models.Field):
    def __init__(self, *args, **kwargs):
        kwargs["max_length"] = 14
        super().__init__(*args, **kwargs)

    def get_internal_type(self) -> str:
        return "CharField"

    def from_db_value(self, value, expression, connection):
        return None if value is None else PhoneNumber(value)

    def to_python(self, value):
        if value is None or isinstance(value, PhoneNumber):
            return value
        try:
            return PhoneNumber(value)
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc

    def get_prep_value(self, value):
        obj = self.to_python(value)
        return None if obj is None else obj.number
