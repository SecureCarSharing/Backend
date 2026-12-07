from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from typeguard import TypeCheckError
from valid8 import ValidationError as Valid8Error

from .models import Reservation
from .serializers import EndReservationSerializer, ReservationSerializer


class MyReservationListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        queryset = Reservation.objects.filter(user=request.user).order_by("-created_at")
        serializer = ReservationSerializer(queryset, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)


class EndReservationView(APIView):
    permission_classes = [IsAuthenticated]

    def patch(self, request, pk: int):
        reservation = get_object_or_404(
            Reservation.objects.filter(user=request.user),
            pk=pk,
        )
        input_serializer = EndReservationSerializer(data=request.data)
        input_serializer.is_valid(raise_exception=True)

        dropoff_address = input_serializer.validated_data["dropoff_address"]
        try:
            reservation.end(timezone.now(), dropoff_address)
        except (Valid8Error, TypeCheckError):
            return Response(
                {"detail": "Reservation cannot be ended."},
                status=status.HTTP_409_CONFLICT,
            )

        return Response(
            ReservationSerializer(reservation).data,
            status=status.HTTP_200_OK,
        )
