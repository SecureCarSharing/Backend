from rest_framework import serializers

from core.serializers import AddressSerializerField
from vehicles.models import Vehicle
from vehicles.serializer import VehicleSerializer
from .models import Reservation


class ReservationSerializer(serializers.ModelSerializer):
    vehicle = VehicleSerializer(read_only=True)
    pickup_address = AddressSerializerField(read_only=True)
    dropoff_address = AddressSerializerField(read_only=True)
    expires_at = serializers.DateTimeField(read_only=True)

    class Meta:
        model = Reservation
        fields = ['id', 'vehicle', 'status', 'pickup_address', 'dropoff_address', 'starts_at', 'ends_at',
                  'expires_at', 'cents_per_minute', 'total_cents', 'created_at', 'updated_at']
        read_only_fields = fields


class ChangeVehicleSerializer(serializers.Serializer):
    vehicle = serializers.PrimaryKeyRelatedField(
        queryset=Vehicle.objects.all(),
        error_messages={
            'required': 'Indica il veicolo.',
            'null': 'Indica il veicolo.',
            'does_not_exist': 'Veicolo inesistente.',
            'incorrect_type': 'Veicolo non valido.',
        },
    )
