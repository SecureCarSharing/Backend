from django.contrib.auth import get_user_model
from rest_framework import mixins, viewsets

from .permissions import CanManageUsers
from .serializers import AdminUserSerializer

UserModel = get_user_model()


class AdminUserViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    queryset = (
        UserModel.objects.select_related("profile")
        .prefetch_related("groups")
        .order_by("pk")
    )
    serializer_class = AdminUserSerializer
    permission_classes = [CanManageUsers]
    http_method_names = ["get", "patch", "head", "options"]
