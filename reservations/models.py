from django.conf import settings
from django.db import models
from django.db.models import F, Q

from core.fields import AddressField
from .validators import validate_cents, validate_tariff
from .value_objects import Money, Tariff, billable_minutes, compute_price


class Reservation(models.Model):
    class Status(models.TextChoices):
        ACTIVE = 'ACTIVE'
        COMPLETED = 'COMPLETED'
        CANCELLED = 'CANCELLED'

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='reservations')
    vehicle = models.ForeignKey('vehicles.Vehicle', on_delete=models.CASCADE, related_name='reservations')
    status = models.CharField(max_length=9, choices=Status.choices, default=Status.ACTIVE)
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField(null=True, blank=True)
    pickup_address = AddressField()
    dropoff_address = AddressField(null=True, blank=True)
    cents_per_minute = models.PositiveIntegerField(validators=[validate_tariff])
    total_cents = models.PositiveIntegerField(null=True, blank=True, validators=[validate_cents])
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['vehicle'], condition=Q(status='ACTIVE'),
                                    name='reservations_one_active_per_vehicle'),
            models.UniqueConstraint(fields=['user'], condition=Q(status='ACTIVE'),
                                    name='reservations_one_active_per_user'),
            models.CheckConstraint(condition=Q(ends_at__isnull=True) | Q(ends_at__gt=F('starts_at')),
                                   name='reservations_ends_after_start'),
            models.CheckConstraint(condition=Q(cents_per_minute__gte=1, cents_per_minute__lte=99),
                                   name='reservations_tariff_range'),
            models.CheckConstraint(condition=Q(total_cents__isnull=True) | Q(total_cents__lte=1_000_000),
                                   name='reservations_total_range'),
            models.CheckConstraint(
                condition=Q(status='ACTIVE', ends_at__isnull=True, dropoff_address__isnull=True,
                            total_cents__isnull=True)
                | Q(status='COMPLETED', ends_at__isnull=False, dropoff_address__isnull=False,
                    total_cents__isnull=False)
                | Q(status='CANCELLED', ends_at__isnull=False, total_cents__isnull=True),
                name='reservations_status_fields'),
        ]

    def __str__(self):
        return f'{self.vehicle} ({self.status})'

    @property
    def tariff(self):
        return Tariff(Money(self.cents_per_minute))

    def price(self, ends_at):
        return compute_price(self.tariff, billable_minutes(self.starts_at, ends_at))
