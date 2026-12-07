from datetime import timedelta

from django.apps import apps
from django.conf import settings
from django.db import models, transaction
from django.db.models import F, Q
from typeguard import check_type
from valid8 import validate

from core.fields import AddressField
from core.value_objects import Address
from .validators import validate_cents, validate_tariff
from .value_objects import Money, Tariff, billable_minutes, compute_price

OPEN_STATUSES = ('RESERVED', 'ACTIVE')
RESERVATION_TTL = timedelta(minutes=2)


class Reservation(models.Model):
    class Status(models.TextChoices):
        RESERVED = 'RESERVED'
        ACTIVE = 'ACTIVE'
        COMPLETED = 'COMPLETED'
        CANCELLED = 'CANCELLED'

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='reservations')
    vehicle = models.ForeignKey('vehicles.Vehicle', on_delete=models.CASCADE, related_name='reservations')
    status = models.CharField(max_length=9, choices=Status.choices, default=Status.RESERVED)
    starts_at = models.DateTimeField(null=True, blank=True)
    ends_at = models.DateTimeField(null=True, blank=True)
    pickup_address = AddressField()
    dropoff_address = AddressField(null=True, blank=True)
    cents_per_minute = models.PositiveIntegerField(validators=[validate_tariff])
    total_cents = models.PositiveIntegerField(null=True, blank=True, validators=[validate_cents])
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['vehicle'], condition=Q(status__in=OPEN_STATUSES),
                                    name='reservations_one_open_per_vehicle'),
            models.UniqueConstraint(fields=['user'], condition=Q(status__in=OPEN_STATUSES),
                                    name='reservations_one_open_per_user'),
            models.CheckConstraint(condition=Q(ends_at__isnull=True) | Q(ends_at__gt=F('starts_at')),
                                   name='reservations_ends_after_start'),
            models.CheckConstraint(condition=Q(cents_per_minute__gte=1, cents_per_minute__lte=99),
                                   name='reservations_tariff_range'),
            models.CheckConstraint(condition=Q(total_cents__isnull=True) | Q(total_cents__lte=1_000_000),
                                   name='reservations_total_range'),
            models.CheckConstraint(
                condition=Q(status='RESERVED', starts_at__isnull=True, ends_at__isnull=True,
                            dropoff_address__isnull=True, total_cents__isnull=True)
                | Q(status='ACTIVE', starts_at__isnull=False, ends_at__isnull=True,
                    dropoff_address__isnull=True, total_cents__isnull=True)
                | Q(status='COMPLETED', starts_at__isnull=False, ends_at__isnull=False,
                    dropoff_address__isnull=False, total_cents__isnull=False)
                | Q(status='CANCELLED', ends_at__isnull=False, total_cents__isnull=True),
                name='reservations_status_fields'),
        ]

    def __str__(self):
        return f'{self.vehicle} ({self.status})'

    @property
    def tariff(self):
        return Tariff(Money(self.cents_per_minute))

    def price(self, ends_at):
        validate('starts_at', self.starts_at)
        return compute_price(self.tariff, billable_minutes(self.starts_at, ends_at))

    def start(self, now):
        started = Reservation.objects.filter(
            pk=self.pk, status='RESERVED', created_at__lte=now, created_at__gt=now - RESERVATION_TTL,
        ).update(status='ACTIVE', starts_at=now, updated_at=now)
        validate('reservation', started, equals=1, help_msg='Reservation cannot be started')
        self.refresh_from_db()

    def end(self, now, dropoff_address):
        check_type(dropoff_address, Address)
        final_price = self.price(now)
        with transaction.atomic():
            completed = Reservation.objects.filter(
                pk=self.pk, status=self.Status.ACTIVE,
            ).update(
                status=self.Status.COMPLETED,
                ends_at=now,
                dropoff_address=dropoff_address,
                total_cents=final_price.value_in_cents,
                updated_at=now,
            )
            validate('reservation', completed, equals=1, help_msg='Reservation cannot be ended')
            vehicle_model = apps.get_model('vehicles', 'Vehicle')
            vehicle_model.objects.filter(pk=self.vehicle_id).update(address=dropoff_address)
        self.refresh_from_db()
