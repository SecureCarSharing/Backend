from rest_framework.routers import SimpleRouter

from reservations.views import AdminReservationViewSet

router = SimpleRouter()

router.register('', AdminReservationViewSet, basename='admin-reservations')

urlpatterns = router.urls
