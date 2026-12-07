from django.contrib.auth.models import Group
from rest_framework.permissions import BasePermission

ROLE_ADMIN = "ADMIN"
ROLE_FM = "FM"
ROLE_HR = "HR"
ALL_ROLES = (ROLE_ADMIN, ROLE_FM, ROLE_HR)

ADMIN_ROLES = frozenset({ROLE_ADMIN})
VEHICLE_MANAGEMENT_ROLES = frozenset({ROLE_ADMIN, ROLE_FM})
USER_MANAGEMENT_ROLES = frozenset({ROLE_ADMIN, ROLE_HR})


def ensure_role_groups(sender=None, **kwargs) -> None:
    for role in ALL_ROLES:
        Group.objects.get_or_create(name=role)


def get_user_roles(user) -> list[str]:
    if not user or not user.is_authenticated:
        return []
    roles = set(user.groups.filter(name__in=ALL_ROLES).values_list("name", flat=True))
    if user.is_superuser:
        roles.add(ROLE_ADMIN)
    return sorted(roles)


def has_any_role(user, allowed: frozenset[str]) -> bool:
    if not user or not user.is_authenticated:
        return False
    return bool(allowed & set(get_user_roles(user)))


class IsAdminGroup(BasePermission):
    def has_permission(self, request, view) -> bool:
        return has_any_role(request.user, ADMIN_ROLES)


class CanManageVehicles(BasePermission):
    def has_permission(self, request, view) -> bool:
        return has_any_role(request.user, VEHICLE_MANAGEMENT_ROLES)


class CanManageUsers(BasePermission):
    def has_permission(self, request, view) -> bool:
        return has_any_role(request.user, USER_MANAGEMENT_ROLES)
