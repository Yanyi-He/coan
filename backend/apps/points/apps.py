from django.apps import AppConfig


class PointsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.points"
    label = "points"

    def ready(self) -> None:
        from . import receivers  # noqa: F401 — connects the points ledger to domain events
