import valid8
from django.core.exceptions import ObjectDoesNotExist
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone
from django_filters.rest_framework import DjangoFilterBackend
from drf_spectacular.utils import extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import APIException
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from typeguard import TypeCheckError

from users.permissions import IsAdminGroup
from .value_objects import DEFAULT_TARIFF
from .filters import ReservationFilter
from .models import Reservation
from .serializers import (AdminChangeReservationSerializer, AdminReservationSerializer, ChangeVehicleSerializer,
                          EndReservationSerializer, ReservationSerializer)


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

    @extend_schema(request=ChangeVehicleSerializer, responses={201: ReservationSerializer})
    def create(self, request):
        serializer = ChangeVehicleSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        vehicle = serializer.validated_data['vehicle']
        now = timezone.now()
        try:
            with transaction.atomic():
                Reservation.objects.filter(Q(user=request.user) | Q(vehicle=vehicle)).expire(now)
                vehicle.refresh_from_db()
                reservation = Reservation.objects.create(
                    user=request.user, vehicle=vehicle, pickup_address=vehicle.address,
                    cents_per_minute=DEFAULT_TARIFF.per_minute.value_in_cents)
        except ObjectDoesNotExist:
            raise Conflict('Il veicolo scelto non è disponibile.')
        except IntegrityError:
            raise Conflict("Il veicolo o l'utente ha già una prenotazione aperta.")
        return Response(ReservationSerializer(reservation).data, status=status.HTTP_201_CREATED)

    @extend_schema(request=None, responses=ReservationSerializer)
    @action(detail=True, methods=['patch'])
    def start(self, request, pk=None):
        reservation = self.get_object()
        try:
            reservation.start(timezone.now())
        except (valid8.ValidationError, TypeCheckError):
            raise Conflict('La prenotazione non si può avviare: è già avviata, chiusa o scaduta.')
        return Response(ReservationSerializer(reservation).data)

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

    @extend_schema(request=EndReservationSerializer, responses=ReservationSerializer)
    @action(detail=True, methods=['patch'])
    def end(self, request, pk=None):
        reservation = self.get_object()
        serializer = EndReservationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            reservation.end(timezone.now(), serializer.validated_data['dropoff_address'])
        except (valid8.ValidationError, TypeCheckError):
            raise Conflict('La prenotazione non può essere terminata.')
        return Response(ReservationSerializer(reservation).data)


def _or_conflict(change, message):
    try:
        change()
    except (valid8.ValidationError, TypeCheckError):
        raise Conflict(message)


class AdminReservationViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    queryset = Reservation.objects.select_related('user', 'vehicle').order_by('-created_at', '-pk')
    serializer_class = AdminReservationSerializer
    permission_classes = [IsAdminGroup]
    filter_backends = [DjangoFilterBackend]
    filterset_class = ReservationFilter

    def list(self, request, *args, **kwargs):
        Reservation.objects.expire(timezone.now())
        return super().list(request, *args, **kwargs)

    def retrieve(self, request, *args, **kwargs):
        Reservation.objects.expire(timezone.now())
        return super().retrieve(request, *args, **kwargs)

    @extend_schema(request=AdminChangeReservationSerializer, responses=AdminReservationSerializer)
    def partial_update(self, request, pk=None):
        reservation = self.get_object()
        serializer = AdminChangeReservationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        changes = serializer.validated_data
        now = timezone.now()
        try:
            with transaction.atomic():
                if 'vehicle' in changes:
                    _or_conflict(lambda: reservation.change_vehicle(changes['vehicle'], now),
                                 'Il veicolo si può cambiare solo prima dell’avvio e della scadenza.')
                if 'cents_per_minute' in changes:
                    _or_conflict(lambda: reservation.change_tariff(changes['cents_per_minute'], now),
                                 'La tariffa non si può più cambiare: la prenotazione è chiusa.')
        except IntegrityError:
            raise Conflict('Il veicolo scelto non è disponibile.')
        return Response(AdminReservationSerializer(reservation).data)

    @extend_schema(request=None, responses=AdminReservationSerializer)
    @action(detail=True, methods=['patch'])
    def cancel(self, request, pk=None):
        reservation = self.get_object()
        _or_conflict(lambda: reservation.cancel_by_admin(timezone.now()),
                     'La prenotazione è già conclusa, annullata o scaduta.')
        return Response(AdminReservationSerializer(reservation).data)
