from rest_framework import serializers

from core.serializers import AddressSerializerField
from .models import Reservation


class ReservationCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = Reservation
        fields = ['vehicle']
        extra_kwargs = {'vehicle': {'error_messages': {
            'does_not_exist': 'Invalid vehicle.',
            'incorrect_type': 'Invalid vehicle.',
        }}}


class ReservationSerializer(serializers.ModelSerializer):
    pickup_address = AddressSerializerField(read_only=True)
    dropoff_address = AddressSerializerField(read_only=True)

    class Meta:
        model = Reservation
        fields = ['id', 'vehicle', 'status', 'starts_at', 'ends_at', 'pickup_address', 'dropoff_address',
                  'cents_per_minute', 'total_cents', 'created_at']
        read_only_fields = fields
