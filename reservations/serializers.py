from rest_framework import serializers

from core.serializers import AddressSerializerField
from .models import Reservation


class ReservationSerializer(serializers.ModelSerializer):
    pickup_address = AddressSerializerField(read_only=True)
    dropoff_address = AddressSerializerField(read_only=True, allow_null=True)

    class Meta:
        model = Reservation
        fields = (
            "id",
            "vehicle",
            "status",
            "starts_at",
            "ends_at",
            "pickup_address",
            "dropoff_address",
            "cents_per_minute",
            "total_cents",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields


class EndReservationSerializer(serializers.Serializer):
    dropoff_address = AddressSerializerField(required=True)
