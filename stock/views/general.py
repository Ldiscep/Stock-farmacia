from datetime import timedelta
from itertools import chain
from urllib.parse import urlencode

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model, login, update_session_auth_hash
from django.contrib.auth.forms import PasswordChangeForm
from django.db.models import Q
from django.http import HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from .. import permisos as P
from ..exportar import exportar_excel
from ..forms import PrimerUsuarioForm
from ..models import Egreso, Ingreso, Insumo, Pedido, Vencido, vencen_pronto


def configuracion_inicial(request):
    """Primera vez: se crea el usuario administrador."""
    Usuario = get_user_model()
    if Usuario.objects.exists():
        return redirect("login")
    form = PrimerUsuarioForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        usuario = Usuario.objects.create_user(username=d["username"], first_name=d["first_name"],
                                              password=d["password1"])
        usuario.perfil.rol = "administrador"
        usuario.perfil.permisos = list(P.PERMISOS)
        usuario.perfil.save()
        login(request, usuario)
        messages.success(request, "¡Listo! Ya podés usar el sistema. Empezá por el tutorial con el botón «?».")
        return redirect("inicio")
    return render(request, "stock/configuracion_inicial.html", {"form": form})


def inicio(request):
    hoy = timezone.localdate()
    insumos = Insumo.objects.filter(activo=True).con_stock()
    proximos = vencen_pronto(settings.DIAS_AVISO_VENCIMIENTO, hoy).order_by("fecha_vencimiento")
    abiertos = Pedido.objects.filter(estado__in=[Pedido.PENDIENTE, Pedido.PARCIAL]).select_related("creado_por")
    vencidos_mes = Vencido.objects.filter(detectado__gte=hoy - timedelta(days=30), recuperado_en__isnull=True)

    ultimos_ingresos = Ingreso.objects.select_related("insumo", "usuario")[:8]
    ultimos_egresos = Egreso.objects.select_related("insumo", "usuario", "destino")[:8]
    actividad = sorted(chain(
        ({"tipo": "ingreso", "obj": i, "fecha_hora": i.fecha_hora} for i in ultimos_ingresos),
        ({"tipo": "egreso", "obj": e, "fecha_hora": e.fecha_hora} for e in ultimos_egresos),
    ), key=lambda x: x["fecha_hora"], reverse=True)[:8]

    # Regla de vencimientos: cada lote ubicado en su día, alto según cantidad.
    dias_regla = settings.DIAS_AVISO_VENCIMIENTO
    lotes_regla = list(proximos[:60])
    mayor = max((l.cantidad for l in lotes_regla), default=1)
    regla = [{
        "lote": l,
        "pos": round(100 * (max(l.dias_para_vencer(hoy), 0) + 0.5) / (dias_regla + 1), 2),
        "alto": 12 + round(58 * (l.cantidad / mayor) ** 0.5),
        "alerta": l.dias_para_vencer(hoy) <= settings.DIAS_ALERTA_VENCIMIENTO,
    } for l in lotes_regla]
    marcas = [{"pos": round(100 * (d + 0.5) / (dias_regla + 1), 2), "semana": d % 7 == 0,
               "fecha": hoy + timedelta(days=d)} for d in range(dias_regla + 1)]

    return render(request, "stock/inicio.html", {
        "regla": regla, "marcas": marcas, "dias_regla": dias_regla,
        "zona_alerta": round(100 * (settings.DIAS_ALERTA_VENCIMIENTO + 1) / (dias_regla + 1), 2),
        "kpi_con_stock": insumos.filter(stock__gt=0).count(),
        "kpi_sin_stock": insumos.filter(stock=0).count(),
        "kpi_vencen": proximos.count(),
        "kpi_pedidos": abiertos.count(),
        "kpi_vencidos": vencidos_mes.count(),
        "proximos": proximos[:8],
        "pedidos": abiertos[:5],
        "actividad": actividad,
        "hoy": hoy,
    })


def ayuda(request):
    return render(request, "stock/ayuda.html", {"permisos": P.PERMISOS, "roles": P.ROLES})


@require_POST
def tutorial_visto(request):
    perfil = request.user.perfil
    perfil.tutorial_visto = True
    perfil.save(update_fields=["tutorial_visto"])
    return JsonResponse({"ok": True})


def cuenta(request):
    form = PasswordChangeForm(request.user, request.POST or None)
    if request.method == "POST" and form.is_valid():
        usuario = form.save()
        update_session_auth_hash(request, usuario)
        messages.success(request, "Contraseña actualizada.")
        return redirect("cuenta")
    return render(request, "stock/cuenta.html", {"form": form, "permisos_usuario": [
        P.PERMISOS[p][0] for p in P.PERMISOS if p in P.permisos_de(request.user)
    ]})


@P.requiere_permiso(P.EXPORTAR)
def exportar(request):
    contenido = exportar_excel()
    nombre = f"stock_farmacia_{timezone.localtime():%Y%m%d_%H%M}.xlsx"
    respuesta = HttpResponse(contenido,
                             content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    respuesta["Content-Disposition"] = f'attachment; filename="{nombre}"'
    return respuesta


def buscar(request):
    """Búsqueda global (barra superior): va directo al insumo si hay uno solo."""
    q = request.GET.get("q", "").strip()
    if not q:
        return redirect("stock")
    resultados = Insumo.objects.filter(Q(nombre__icontains=q) | Q(codigo__icontains=q))
    if resultados.count() == 1:
        return redirect("insumo", pk=resultados.first().pk)
    return redirect(f"{reverse('stock')}?{urlencode({'q': q})}")
