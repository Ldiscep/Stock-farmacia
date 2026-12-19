import logging

from django.contrib.auth import get_user_model
from django.shortcuts import redirect
from django.urls import reverse

from . import tareas

log = logging.getLogger(__name__)

RUTAS_PUBLICAS = ("/static/", "/ingresar/", "/configuracion-inicial/", "/admin/")


class TareasDiariasMiddleware:
    """Procesa vencidos y hace el respaldo la primera vez que se usa la app cada día."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if not request.path.startswith("/static/"):
            try:
                tareas.ejecutar_si_corresponde()
            except Exception:
                log.exception("Falló la tarea diaria")
        return self.get_response(request)


class LoginObligatorioMiddleware:
    """Toda la app requiere iniciar sesión. Si todavía no hay usuarios,
    lleva a la configuración inicial para crear el primero."""

    def __init__(self, get_response):
        self.get_response = get_response
        self._hay_usuarios = False

    def __call__(self, request):
        if request.path.startswith("/static/"):
            return self.get_response(request)
        if not self._hay_usuarios:
            self._hay_usuarios = get_user_model().objects.exists()
            if not self._hay_usuarios and request.path != reverse("configuracion_inicial"):
                return redirect("configuracion_inicial")
        if not request.user.is_authenticated and not request.path.startswith(RUTAS_PUBLICAS):
            return redirect(f"{reverse('login')}?next={request.path}")
        return self.get_response(request)
