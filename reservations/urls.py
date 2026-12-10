from rest_framework.routers import SimpleRouter

from reservations.views import ReservationViewSet

router = SimpleRouter()

router.register('', ReservationViewSet, basename='reservations')

urlpatterns = router.urls
