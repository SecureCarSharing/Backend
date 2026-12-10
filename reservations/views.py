import valid8
from django.db import IntegrityError, transaction
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import APIException
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from typeguard import TypeCheckError

from .models import Reservation
from .serializers import ChangeVehicleSerializer, ReservationSerializer


class Conflict(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_detail = 'Operazione non consentita nello stato attuale della prenotazione.'
    default_code = 'conflict'


class ReservationViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    serializer_class = ReservationSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return Reservation.objects.none()
        return (Reservation.objects.filter(user=self.request.user)
                .select_related('vehicle').order_by('-created_at', '-pk'))

    def _expire_own(self):
        Reservation.objects.filter(user=self.request.user).expire(timezone.now())

    def list(self, request, *args, **kwargs):
        self._expire_own()
        return super().list(request, *args, **kwargs)

    def retrieve(self, request, *args, **kwargs):
        self._expire_own()
        return super().retrieve(request, *args, **kwargs)

    @extend_schema(request=ChangeVehicleSerializer, responses=ReservationSerializer)
    def partial_update(self, request, pk=None):
        reservation = self.get_object()
        serializer = ChangeVehicleSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            with transaction.atomic():
                reservation.change_vehicle(serializer.validated_data['vehicle'], timezone.now())
        except IntegrityError:
            raise Conflict('Il veicolo scelto non è disponibile.')
        except (valid8.ValidationError, TypeCheckError):
            raise Conflict('La prenotazione non può più essere modificata.')
        return Response(ReservationSerializer(reservation).data)

    @extend_schema(request=None, responses=ReservationSerializer)
    @action(detail=True, methods=['patch'])
    def cancel(self, request, pk=None):
        reservation = self.get_object()
        try:
            reservation.cancel(timezone.now())
        except (valid8.ValidationError, TypeCheckError):
            raise Conflict('Si può annullare solo una prenotazione non ancora avviata.')
        return Response(ReservationSerializer(reservation).data)
