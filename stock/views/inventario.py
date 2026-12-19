"""Stock, detalle de insumo y vencidos."""
from datetime import timedelta

from django.conf import settings
from django.contrib import messages
from django.db.models import Min, Prefetch, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from .. import permisos as P
from .. import servicios
from ..forms import RecuperarVencidoForm
from ..models import Insumo, Lote, Vencido
from .comun import filtro_fechas, filtro_texto, paginar


def stock(request):
    hoy = timezone.localdate()
    q = request.GET.get("q", "")
    estado = request.GET.get("estado", "")
    insumos = (Insumo.objects.filter(activo=True).con_stock()
               .annotate(proximo_vto=Min("lotes__fecha_vencimiento", filter=Q(lotes__cantidad__gt=0)))
               .prefetch_related(Prefetch("lotes", queryset=Lote.objects.filter(cantidad__gt=0),
                                          to_attr="lotes_disponibles")))
    if q.strip():
        # Subconsulta (no join) para no duplicar filas y alterar la suma del stock
        por_lote = Lote.objects.filter(Q(numero__icontains=q.strip()) | Q(marca__icontains=q.strip()))
        insumos = insumos.filter(Q(nombre__icontains=q.strip()) | Q(codigo__icontains=q.strip())
                                 | Q(pk__in=por_lote.values("insumo")))
    if estado == "sin_stock":
        insumos = insumos.filter(stock=0)
    elif estado == "con_stock":
        insumos = insumos.filter(stock__gt=0)
    elif estado == "vence_pronto":
        limite = hoy + timedelta(days=settings.DIAS_AVISO_VENCIMIENTO)
        insumos = insumos.filter(proximo_vto__lte=limite)
    orden = {"stock": "stock", "-stock": "-stock", "vto": "proximo_vto"}.get(request.GET.get("orden"), "nombre")
    insumos = insumos.order_by(orden, "nombre")
    pagina, params = paginar(request, insumos, 100)
    return render(request, "stock/stock.html", {"pagina": pagina, "params": params, "q": q,
                                                "estado": estado, "hoy": hoy})


def insumo(request, pk):
    insumo = get_object_or_404(Insumo.objects.con_stock(), pk=pk)
    return render(request, "stock/insumo.html", {
        "insumo": insumo,
        "lotes": insumo.lotes.filter(cantidad__gt=0).order_by("fecha_vencimiento"),
        "ingresos": insumo.ingresos.select_related("usuario", "pedido_item__pedido")[:20],
        "egresos": insumo.egresos.select_related("usuario", "destino").prefetch_related("detalles__lote")[:20],
        "hoy": timezone.localdate(),
    })


def vencidos(request):
    vencidos = Vencido.objects.select_related("lote__insumo", "recuperado_por")
    vencidos = filtro_texto(vencidos, request.GET.get("q"), "lote__insumo__nombre", "lote__insumo__codigo",
                            "lote__numero", "lote__marca")
    vencidos = filtro_fechas(request, vencidos, "detectado")
    if request.GET.get("estado") == "pendientes":
        vencidos = vencidos.filter(recuperado_en__isnull=True)
    pagina, params = paginar(request, vencidos)
    return render(request, "stock/vencidos.html", {"pagina": pagina, "params": params})


@P.requiere_permiso(P.VENCIDOS_RECUPERAR)
def vencido_recuperar(request, pk):
    vencido = get_object_or_404(Vencido.objects.select_related("lote__insumo"), pk=pk)
    form = RecuperarVencidoForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            servicios.recuperar_vencido(request.user, vencido, form.cleaned_data["motivo"])
        except servicios.StockError as e:
            form.add_error(None, str(e))
        else:
            messages.success(request, f"Se devolvieron {vencido.cantidad} u. de {vencido.lote.insumo} al stock.")
            return redirect("vencidos")
    return render(request, "stock/vencido_recuperar.html", {"vencido": vencido, "form": form})
