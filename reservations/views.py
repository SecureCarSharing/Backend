from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework import generics, status
from rest_framework.exceptions import APIException
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from typeguard import TypeCheckError
from valid8 import ValidationError

from .models import RESERVATION_TTL, Reservation
from .serializers import ReservationCreateSerializer, ReservationSerializer
from .value_objects import DEFAULT_TARIFF


class Conflict(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_detail = 'Conflict with the current state of the reservation.'
    default_code = 'conflict'


class ReservationCreate(generics.CreateAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = ReservationCreateSerializer

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        vehicle = serializer.validated_data['vehicle']
        now = timezone.now()
        try:
            with transaction.atomic():
                Reservation.objects.filter(
                    Q(user=request.user) | Q(vehicle=vehicle),
                    status='RESERVED', created_at__lte=now - RESERVATION_TTL,
                ).update(status='CANCELLED', ends_at=now, updated_at=now)
                reservation = serializer.save(user=request.user, pickup_address=vehicle.address,
                                              cents_per_minute=DEFAULT_TARIFF.per_minute.value_in_cents)
        except IntegrityError:
            raise Conflict('Vehicle or user already has an open reservation.')
        return Response(ReservationSerializer(reservation).data, status=status.HTTP_201_CREATED)


class ReservationStart(generics.UpdateAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = ReservationSerializer

    def get_queryset(self):
        return Reservation.objects.filter(user=self.request.user)

    def perform_update(self, serializer):
        try:
            serializer.instance.start(timezone.now())
        except (ValidationError, TypeCheckError):
            raise Conflict('Reservation cannot be started.')
