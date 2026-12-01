from django.db import models
from django.db.models import Q

from core.fields import AddressField
from reservations.models import RESERVATION_TTL, Reservation
from .fields import PlateField, BrandField, ModelNameField


class VehicleQuerySet(models.QuerySet):
    def available(self, now):
        """Vehicles with no ACTIVE reservation and no RESERVED one still within its TTL."""
        busy = Reservation.objects.filter(
            Q(status=Reservation.Status.ACTIVE)
            | Q(status=Reservation.Status.RESERVED, created_at__gt=now - RESERVATION_TTL)
        ).values('vehicle')
        return self.exclude(pk__in=busy)


class Vehicle(models.Model):
    brand = BrandField()
    model = ModelNameField()
    plate = PlateField(unique=True)
    address = AddressField()

    objects = VehicleQuerySet.as_manager()

    def __str__(self):
        return f"{self.brand} {self.model} - {self.plate}"
