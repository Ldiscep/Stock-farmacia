from django.conf import settings

from . import permisos as P


class _Permisos:
    """En plantillas: {% if puede.egresos_registrar %}"""

    def __init__(self, user):
        self._permisos = P.permisos_de(user)

    def __getattr__(self, nombre):
        return nombre in self._permisos


def globales(request):
    datos = {
        "puede": _Permisos(request.user),
        "DIAS_ALERTA": settings.DIAS_ALERTA_VENCIMIENTO,
        "DIAS_AVISO": settings.DIAS_AVISO_VENCIMIENTO,
    }
    if request.user.is_authenticated:
        from .models import Pedido
        datos["pedidos_abiertos"] = Pedido.objects.filter(estado__in=[Pedido.PENDIENTE, Pedido.PARCIAL]).count()
        perfil = getattr(request.user, "perfil", None)
        datos["mostrar_bienvenida"] = perfil is not None and not perfil.tutorial_visto
    return datos
