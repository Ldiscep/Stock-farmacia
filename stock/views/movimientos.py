"""Entradas (ingresos) y salidas (egresos)."""
from django.contrib import messages
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone

from .. import permisos as P
from .. import servicios
from ..forms import EgresoForm, IngresoForm
from ..models import Destino, Egreso, Ingreso, Insumo, Lote, Pedido, PedidoItem
from .comun import filtro_fechas, filtro_texto, paginar


def ingresos(request):
    qs = Ingreso.objects.select_related("insumo", "usuario", "pedido_item__pedido")
    qs = filtro_texto(qs, request.GET.get("q"), "insumo__nombre", "insumo__codigo", "numero_lote", "marca")
    qs = filtro_fechas(request, qs, "fecha_hora")
    if request.GET.get("anmat") in dict(Ingreso.ANMAT_OPCIONES):
        qs = qs.filter(consulta_anmat=request.GET["anmat"])
    if request.GET.get("rotura") == "1":
        qs = qs.filter(cantidad_no_conforme__gt=0)
    pagina, params = paginar(request, qs)
    return render(request, "stock/ingresos.html", {
        "pagina": pagina, "params": params, "anmat_opciones": Ingreso.ANMAT_OPCIONES,
    })


def _marcas_conocidas():
    return Lote.objects.order_by("marca").values_list("marca", flat=True).distinct()[:300]


def ingreso_nuevo(request):
    """Ingreso directo o recepción de un producto de una nota de pedido (?item=ID)."""
    item = None
    if request.GET.get("item"):
        item = get_object_or_404(PedidoItem.objects.select_related("pedido", "insumo"), pk=request.GET["item"])
        if not P.tiene_permiso(request.user, P.PEDIDOS_RECIBIR):
            messages.error(request, "No tenés permiso para recibir pedidos.")
            return redirect("pedido", pk=item.pedido_id)
        if item.pedido.estado == Pedido.CANCELADO or item.completo:
            messages.error(request, "Ese producto no tiene nada pendiente de recibir.")
            return redirect("pedido", pk=item.pedido_id)
    elif not P.tiene_permiso(request.user, P.INGRESOS):
        messages.error(request, "No tenés permiso para registrar ingresos.")
        return redirect("inicio")

    inicial = {"insumo": item.insumo, "cantidad_recibida": item.pendiente} if item else {}
    if not item and request.GET.get("insumo"):
        inicial["insumo"] = Insumo.objects.filter(pk=request.GET["insumo"]).first()
    form = IngresoForm(request.POST or None, initial=inicial)
    if item:
        form.fields["insumo"].disabled = True

    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        try:
            ingreso = servicios.registrar_ingreso(
                request.user, item.insumo if item else d["insumo"], d["numero_lote"], d["marca"],
                d["fecha_vencimiento"], d["cantidad_recibida"], d["cantidad_no_conforme"],
                d["consulta_anmat"], d["observaciones"], pedido_item=item,
            )
        except servicios.StockError as e:
            form.add_error(None, str(e))
        else:
            if ingreso.consulta_anmat == Ingreso.ANMAT_DEVOLUCION:
                messages.warning(request, f"Registrado como DEVOLUCIÓN: {ingreso.cantidad_recibida} u. de "
                                          f"{ingreso.insumo} no ingresaron al stock.")
            else:
                texto = f"Ingresaron {ingreso.cantidad_ingresada} u. de {ingreso.insumo} (lote {ingreso.numero_lote})."
                if ingreso.cantidad_no_conforme:
                    texto += f" {ingreso.cantidad_no_conforme} u. no conformes quedaron registradas."
                messages.success(request, texto)
            if item:
                return redirect("pedido", pk=item.pedido_id)
            if "otro" in request.POST:
                return redirect("ingreso_nuevo")
            return redirect("ingresos")
    return render(request, "stock/ingreso_form.html", {
        "form": form, "item": item, "marcas": _marcas_conocidas(), "hoy": timezone.localdate(),
    })


def egresos(request):
    qs = Egreso.objects.select_related("insumo", "usuario", "destino").prefetch_related("detalles__lote")
    qs = filtro_texto(qs, request.GET.get("q"), "insumo__nombre", "insumo__codigo", "observaciones")
    qs = filtro_fechas(request, qs, "fecha_hora")
    destino = request.GET.get("destino")
    if destino and destino.isdigit():
        qs = qs.filter(destino_id=destino)
    pagina, params = paginar(request, qs)
    return render(request, "stock/egresos.html", {
        "pagina": pagina, "params": params, "destinos": Destino.objects.all(),
    })


@P.requiere_permiso(P.EGRESOS)
def egreso_nuevo(request):
    inicial = {}
    if request.GET.get("insumo"):
        inicial["insumo"] = Insumo.objects.filter(pk=request.GET["insumo"]).first()
    form = EgresoForm(request.POST or None, initial=inicial)
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        try:
            egreso = servicios.registrar_egreso(request.user, d["insumo"], d["cantidad"], d["destino"],
                                                d["lote"], d["observaciones"])
        except servicios.StockError as e:
            form.add_error(None, str(e))
        else:
            messages.success(request, f"Salieron {egreso.cantidad} u. de {egreso.insumo} hacia {egreso.destino}.")
            if "otro" in request.POST:
                return redirect(f"{reverse('egreso_nuevo')}")
            return redirect("egresos")
    return render(request, "stock/egreso_form.html", {"form": form})


def api_lotes(request, pk):
    """Lotes con stock de un insumo (para el formulario de egreso)."""
    hoy = timezone.localdate()
    lotes = Lote.objects.filter(insumo_id=pk, cantidad__gt=0).order_by("fecha_vencimiento", "numero")
    return JsonResponse({
        "stock": sum(l.cantidad for l in lotes),
        "lotes": [{
            "id": l.pk,
            "texto": f"{l.numero} · {l.marca} · vto {l.fecha_vencimiento:%d/%m/%Y} · {l.cantidad} u."
            if l.fecha_vencimiento else f"{l.numero} · {l.marca} · sin vto · {l.cantidad} u.",
            "cantidad": l.cantidad,
            "vencido": bool(l.fecha_vencimiento and l.fecha_vencimiento < hoy),
        } for l in lotes],
    })
