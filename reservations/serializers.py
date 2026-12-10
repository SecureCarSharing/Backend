from django.contrib.auth import get_user_model
from rest_framework import serializers

from core.serializers import AddressSerializerField
from vehicles.models import Vehicle
from vehicles.serializer import VehicleSerializer
from .models import Reservation
from .validators import validate_tariff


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


class EndReservationSerializer(serializers.Serializer):
    dropoff_address = AddressSerializerField(required=True)


VEHICLE_ERRORS = {
    'required': 'Indica il veicolo.',
    'null': 'Indica il veicolo.',
    'does_not_exist': 'Veicolo inesistente.',
    'incorrect_type': 'Veicolo non valido.',
}


class ChangeVehicleSerializer(serializers.Serializer):
    vehicle = serializers.PrimaryKeyRelatedField(queryset=Vehicle.objects.all(), error_messages=VEHICLE_ERRORS)


class ReservationUserSerializer(serializers.ModelSerializer):
    name = serializers.CharField(source='first_name', read_only=True)
    surname = serializers.CharField(source='last_name', read_only=True)

    class Meta:
        model = get_user_model()
        fields = ['id', 'email', 'name', 'surname']
        read_only_fields = fields


class AdminReservationSerializer(ReservationSerializer):
    user = ReservationUserSerializer(read_only=True)

    class Meta(ReservationSerializer.Meta):
        fields = ['id', 'user', *ReservationSerializer.Meta.fields[1:]]
        read_only_fields = fields


class AdminChangeReservationSerializer(serializers.Serializer):
    vehicle = serializers.PrimaryKeyRelatedField(
        queryset=Vehicle.objects.all(), required=False, error_messages=VEHICLE_ERRORS)
    cents_per_minute = serializers.IntegerField(
        required=False, validators=[validate_tariff],
        error_messages={'invalid': 'Tariffa non valida.', 'null': 'Indica la tariffa.',
                        'max_string_length': 'Tariffa non valida.'},
    )

    def validate(self, attrs):
        if not attrs:
            raise serializers.ValidationError('Indica il veicolo o la tariffa da modificare.')
        return attrs
