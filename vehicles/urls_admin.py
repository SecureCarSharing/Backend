from rest_framework.routers import SimpleRouter
from vehicles.views import AdminVehicleViewSet

router = SimpleRouter()

router.register('', AdminVehicleViewSet, basename='admin-vehicles')

urlpatterns = router.urls
