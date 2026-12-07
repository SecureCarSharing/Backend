import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from users.permissions import ALL_ROLES, ROLE_ADMIN, ROLE_FM, ROLE_HR, get_user_roles

pytestmark = pytest.mark.django_db
UserModel = get_user_model()


def _create_user(email: str, roles: tuple[str, ...] = (), is_superuser: bool = False):
    user = UserModel.objects.create_user(
        username=email,
        email=email,
        first_name="Mario",
        last_name="Rossi",
        password="Sicura2026!@#",
        is_superuser=is_superuser,
    )
    for role in roles:
        group, _ = Group.objects.get_or_create(name=role)
        user.groups.add(group)
    token, _ = Token.objects.get_or_create(user=user)
    return user, token.key


def _auth_client(token_key: str) -> APIClient:
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Token {token_key}")
    return client


def test_role_groups_exist_after_migrate():
    existing = set(Group.objects.filter(name__in=ALL_ROLES).values_list("name", flat=True))
    assert existing == set(ALL_ROLES)


def test_get_user_roles_and_profile_exposes_roles():
    assert get_user_roles(None) == []
    user, token = _create_user("fm@example.com", roles=(ROLE_FM,))
    assert get_user_roles(user) == [ROLE_FM]

    client = _auth_client(token)
    resp = client.get("/api/v1/auth/user/")
    assert resp.status_code == 200
    assert resp.data["roles"] == [ROLE_FM]
    assert "pk" not in resp.data

    # Roles field is read-only on /auth/user/
    patch_resp = client.patch("/api/v1/auth/user/", {"roles": [ROLE_ADMIN]}, format="json")
    assert patch_resp.status_code == 200
    assert get_user_roles(user) == [ROLE_FM]


def test_vehicle_admin_permissions_matrix():
    _, customer_tok = _create_user("cust@example.com")
    _, fm_tok = _create_user("fm@example.com", roles=(ROLE_FM,))
    _, hr_tok = _create_user("hr@example.com", roles=(ROLE_HR,))
    _, admin_tok = _create_user("admin@example.com", roles=(ROLE_ADMIN,))

    assert APIClient().get("/api/v1/admin/vehicles/").status_code == 401
    assert _auth_client(customer_tok).get("/api/v1/admin/vehicles/").status_code == 403
    assert _auth_client(hr_tok).get("/api/v1/admin/vehicles/").status_code == 403
    assert _auth_client(fm_tok).get("/api/v1/admin/vehicles/").status_code == 200
    assert _auth_client(admin_tok).get("/api/v1/admin/vehicles/").status_code == 200


def test_user_admin_permissions_matrix():
    target, _ = _create_user("target@example.com")
    _, customer_tok = _create_user("cust@example.com")
    _, fm_tok = _create_user("fm@example.com", roles=(ROLE_FM,))
    _, hr_tok = _create_user("hr@example.com", roles=(ROLE_HR,))
    admin_user, admin_tok = _create_user("admin@example.com", roles=(ROLE_ADMIN,))

    assert APIClient().get("/api/v1/admin/users/").status_code == 401
    assert _auth_client(customer_tok).get("/api/v1/admin/users/").status_code == 403
    assert _auth_client(fm_tok).get("/api/v1/admin/users/").status_code == 403
    assert _auth_client(hr_tok).get("/api/v1/admin/users/").status_code == 200
    assert _auth_client(admin_tok).get("/api/v1/admin/users/").status_code == 200

    # HR can assign FM to regular user
    hr_client = _auth_client(hr_tok)
    resp = hr_client.patch(f"/api/v1/admin/users/{target.pk}/", {"roles": [ROLE_FM]}, format="json")
    assert resp.status_code == 200
    assert resp.data["roles"] == [ROLE_FM]

    # HR cannot assign ADMIN (privilege escalation blocked)
    resp = hr_client.patch(f"/api/v1/admin/users/{target.pk}/", {"roles": [ROLE_ADMIN]}, format="json")
    assert resp.status_code == 403

    # HR cannot modify an ADMIN user
    resp = hr_client.patch(f"/api/v1/admin/users/{admin_user.pk}/", {"is_active": False}, format="json")
    assert resp.status_code == 403

    # Admin can assign ADMIN to another user
    admin_client = _auth_client(admin_tok)
    resp = admin_client.patch(f"/api/v1/admin/users/{target.pk}/", {"roles": [ROLE_ADMIN]}, format="json")
    assert resp.status_code == 200
    assert resp.data["roles"] == [ROLE_ADMIN]

    # Admin cannot revoke own ADMIN role or deactivate self
    resp = admin_client.patch(f"/api/v1/admin/users/{admin_user.pk}/", {"roles": []}, format="json")
    assert resp.status_code == 400
    resp = admin_client.patch(f"/api/v1/admin/users/{admin_user.pk}/", {"is_active": False}, format="json")
    assert resp.status_code == 400

    # Unknown role rejected
    resp = admin_client.patch(f"/api/v1/admin/users/{target.pk}/", {"roles": ["SUPERHACKER"]}, format="json")
    assert resp.status_code == 400
