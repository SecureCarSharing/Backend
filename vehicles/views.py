from django.utils import timezone
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import viewsets
from rest_framework.permissions import IsAuthenticated

from users.permissions import CanManageVehicles
from .models import Vehicle
from .serializer import VehicleSerializer
from vehicles.filters import VehicleFilter


class VehicleViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Vehicle.objects.all()
    serializer_class = VehicleSerializer
    permission_classes = [IsAuthenticated]
    filter_backends = [DjangoFilterBackend]
    filterset_class = VehicleFilter

    def get_queryset(self):
        return Vehicle.objects.available(timezone.now()).order_by('pk')


class AdminVehicleViewSet(viewsets.ModelViewSet):
    queryset = Vehicle.objects.order_by('pk')
    serializer_class = VehicleSerializer
    permission_classes = [CanManageVehicles]
    filter_backends = [DjangoFilterBackend]
    filterset_class = VehicleFilter
