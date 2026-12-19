from django import template
from django.conf import settings
from django.utils import timezone
from django.utils.html import format_html
from django.utils.safestring import mark_safe

register = template.Library()


@register.filter
def estado_vto(fecha):
    """vencido / alerta (≤7 días) / aviso (≤30 días) / '' — para la franja de la fila."""
    if not fecha:
        return ""
    dias = (fecha - timezone.localdate()).days
    if dias < 0:
        return "vencido"
    if dias <= settings.DIAS_ALERTA_VENCIMIENTO:
        return "alerta"
    if dias <= settings.DIAS_AVISO_VENCIMIENTO:
        return "aviso"
    return ""


@register.filter
def dias_para(fecha):
    if not fecha:
        return ""
    dias = (fecha - timezone.localdate()).days
    if dias < 0:
        return f"vencido hace {-dias} día{'s' if dias != -1 else ''}"
    if dias == 0:
        return "vence hoy"
    if dias == 1:
        return "vence mañana"
    return f"vence en {dias} días"


@register.simple_tag
def impresion_lote(numero, fecha):
    """La 'impresión de lote' como en las cajas: LOT … VTO …"""
    estado = estado_vto(fecha)
    clase = {"vencido": "vto-vencido", "alerta": "vto-alerta"}.get(estado, "")
    vto = fecha.strftime("%d/%m/%Y") if fecha else "s/d"
    return format_html('<span class="impresion"><span><b>LOT</b>{}</span><span class="{}"><b>VTO</b>{}</span></span>',
                       numero or "s/d", clase, vto)


@register.simple_tag
def icono(nombre, clase=""):
    return format_html('<svg class="{}" aria-hidden="true"><use href="#i-{}"></use></svg>', clase, nombre)


@register.simple_tag(takes_context=True)
def actual(context, *prefijos):
    """aria-current="page" si la URL actual empieza con alguno de los prefijos."""
    ruta = context["request"].path
    for p in prefijos:
        if (p == "/" and ruta == "/") or (p != "/" and ruta.startswith(p)):
            return mark_safe('aria-current="page"')
    return ""


@register.filter
def nombre_usuario(u):
    if u is None:
        return "Importado"
    return u.get_full_name() or u.username


@register.filter
def porcentaje(parte, total):
    try:
        return int(round(100 * float(parte) / float(total))) if total else 0
    except (TypeError, ValueError):
        return 0
