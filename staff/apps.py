from django.apps import AppConfig
from django.db.models.signals import post_migrate


class StaffConfig(AppConfig):
    name = 'staff'

    def ready(self):
        from .roles import ensure_roles
        post_migrate.connect(ensure_roles, sender=self)  # the role groups exist on every database
