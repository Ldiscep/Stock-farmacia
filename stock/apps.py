from django.apps import AppConfig


class StockConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "stock"
    verbose_name = "Stock de farmacia"

    def ready(self):
        from django.contrib.auth import get_user_model
        from django.db.models.signals import post_save

        from .models import Perfil

        def crear_perfil(sender, instance, created, **kwargs):
            if created:
                Perfil.objects.get_or_create(usuario=instance)

        # weak=False: la función es local y si no se borraría al salir de ready()
        post_save.connect(crear_perfil, sender=get_user_model(), weak=False, dispatch_uid="crear_perfil")
