"""Permisos por usuario y roles (plantillas de permisos).

Cada usuario tiene una lista de permisos (Perfil.permisos). El rol es solo
una plantilla: al elegirlo se tildan sus permisos, y después se pueden
agregar o quitar permisos sueltos a esa persona.

Ver información (stock, listados, tablero) no requiere permiso.
"""
from functools import wraps

from django.contrib import messages
from django.shortcuts import redirect

PEDIDOS_GESTIONAR = "pedidos_gestionar"
PEDIDOS_RECIBIR = "pedidos_recibir"
INGRESOS = "ingresos_registrar"
EGRESOS = "egresos_registrar"
VENCIDOS_RECUPERAR = "vencidos_recuperar"
INSUMOS_GESTIONAR = "insumos_gestionar"
USUARIOS_GESTIONAR = "usuarios_gestionar"
EXPORTAR = "exportar"

PERMISOS = {
    PEDIDOS_GESTIONAR: ("Gestionar notas de pedido", "Crear, editar y cancelar notas de pedido."),
    PEDIDOS_RECIBIR: ("Recibir pedidos", "Tildar productos recibidos de una nota de pedido y darlos de alta en el stock."),
    INGRESOS: ("Registrar ingresos", "Ingresar productos sin nota de pedido."),
    EGRESOS: ("Registrar egresos", "Sacar productos del stock hacia una sala o depósito."),
    VENCIDOS_RECUPERAR: ("Recuperar vencidos", "Volver a poner en stock un lote marcado como vencido."),
    INSUMOS_GESTIONAR: ("Gestionar insumos y destinos", "Crear, renombrar y desactivar insumos y destinos."),
    USUARIOS_GESTIONAR: ("Gestionar usuarios", "Crear usuarios, cambiar permisos y restablecer contraseñas."),
    EXPORTAR: ("Exportar a Excel", "Descargar el stock y los listados en Excel."),
}

ROLES = {
    "administrador": ("Administrador", list(PERMISOS)),
    "compras": ("Compras", [PEDIDOS_GESTIONAR, EXPORTAR]),
    "deposito": ("Depósito", [PEDIDOS_RECIBIR, INGRESOS, EGRESOS, VENCIDOS_RECUPERAR, EXPORTAR]),
    "consulta": ("Consulta", []),
}
ROL_PERSONALIZADO = "personalizado"
ROLES_CHOICES = [(k, v[0]) for k, v in ROLES.items()] + [(ROL_PERSONALIZADO, "Personalizado")]


def permisos_de(user):
    if not user.is_authenticated or not user.is_active:
        return set()
    if user.is_superuser:
        return set(PERMISOS)
    perfil = getattr(user, "perfil", None)
    return set(perfil.permisos) if perfil else set()


def tiene_permiso(user, permiso):
    return permiso in permisos_de(user)


def requiere_permiso(permiso):
    """Decorador de vistas: sin el permiso, vuelve al inicio con un aviso."""
    def decorador(vista):
        @wraps(vista)
        def envoltura(request, *args, **kwargs):
            if not tiene_permiso(request.user, permiso):
                messages.error(request, f"No tenés permiso para: {PERMISOS[permiso][0].lower()}.")
                return redirect("inicio")
            return vista(request, *args, **kwargs)
        return envoltura
    return decorador
