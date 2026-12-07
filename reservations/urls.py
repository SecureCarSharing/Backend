from django.urls import path

from .views import EndReservationView, MyReservationListView

urlpatterns = [
    path("", MyReservationListView.as_view(), name="reservation-list"),
    path("<int:pk>/end/", EndReservationView.as_view(), name="reservation-end"),
]
