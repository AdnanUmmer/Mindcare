from django.apps import AppConfig


class ClientsConfig(AppConfig):
    name = "apps.clients"
    label = "clients"

    def ready(self) -> None:
        from apps.doctors.signals import doctor_approved

        from .receivers import match_language_alerts

        doctor_approved.connect(match_language_alerts, dispatch_uid="clients.match_language_alerts")
