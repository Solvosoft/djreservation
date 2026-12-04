from django.apps import AppConfig


class DjreservationConfig(AppConfig):
    name = 'djreservation'
    default_auto_field = 'django.db.models.BigAutoField'

    def ready(self):
        # Connects the signals that send the emails.
        import djreservation.signals  # noqa: F401
        AppConfig.ready(self)