from django.apps import AppConfig
from django.db.models.signals import post_migrate


class UsersConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'users'

    def ready(self) -> None:
        from .permissions import ensure_role_groups

        post_migrate.connect(ensure_role_groups, sender=self)
