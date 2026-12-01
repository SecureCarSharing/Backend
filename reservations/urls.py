from django.urls import path

from reservations.views import ReservationCreate, ReservationStart

urlpatterns = [
    path('', ReservationCreate.as_view(), name='reservations-list'),
    path('<int:pk>/start/', ReservationStart.as_view(), name='reservations-start'),
]
