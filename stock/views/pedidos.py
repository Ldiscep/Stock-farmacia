"""Notas de pedido: compras las carga, depósito las va recibiendo."""
from django.contrib import messages
from django.db.models import Count, Sum
from django.db.models.functions import Coalesce
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .. import permisos as P
from .. import servicios
from ..forms import PedidoForm, PedidoItemFormSet
from ..models import Ingreso, Pedido, PedidoItem
from .comun import filtro_fechas, filtro_texto, paginar


def pedidos(request):
    qs = Pedido.objects.select_related("creado_por").annotate(
        cant_items=Count("items", distinct=True),
    )
    qs = filtro_texto(qs, request.GET.get("q"), "proveedor", "numero_comprobante", "items__insumo__nombre").distinct()
    qs = filtro_fechas(request, qs, "fecha")
    estado = request.GET.get("estado", "abiertos")
    if estado == "abiertos":
        qs = qs.filter(estado__in=[Pedido.PENDIENTE, Pedido.PARCIAL])
    elif estado in dict(Pedido.ESTADOS):
        qs = qs.filter(estado=estado)
    pagina, params = paginar(request, qs)
    for pedido in pagina:
        items = _items_con_recibido(pedido)
        pedido.items_listos = sum(1 for i in items if i.completo)
    return render(request, "stock/pedidos.html", {
        "pagina": pagina, "params": params, "estado": estado, "estados": Pedido.ESTADOS,
    })


def _items_con_recibido(pedido):
    items = list(pedido.items.select_related("insumo", "cerrado_por")
                 .annotate(recibida=Coalesce(Sum("ingresos__cantidad_recibida"), 0)))
    for item in items:
        item._recibida = item.recibida
    return items


def pedido(request, pk):
    pedido = get_object_or_404(Pedido.objects.select_related("creado_por", "cancelado_por"), pk=pk)
    items = _items_con_recibido(pedido)
    recepciones = Ingreso.objects.filter(pedido_item__pedido=pedido).select_related("insumo", "usuario")
    return render(request, "stock/pedido.html", {
        "pedido": pedido, "items": items, "recepciones": recepciones,
        "listos": sum(1 for i in items if i.completo),
    })


def _formulario_pedido(request, pedido=None):
    if pedido is None:
        inicial, items_iniciales = {}, [{}]
    else:
        inicial = {"proveedor": pedido.proveedor, "numero_comprobante": pedido.numero_comprobante,
                   "observaciones": pedido.observaciones}
        items_iniciales = [{"insumo": i.insumo, "cantidad": i.cantidad_pedida} for i in pedido.items.all()]
    form = PedidoForm(request.POST or None, initial=inicial)
    formset = PedidoItemFormSet(request.POST or None, initial=items_iniciales, prefix="items")
    if request.method == "POST" and form.is_valid() and formset.is_valid():
        items = [(f.cleaned_data.get("insumo"), f.cleaned_data.get("cantidad"))
                 for f in formset if f.cleaned_data]
        try:
            pedido = servicios.guardar_pedido(request.user, form.cleaned_data["proveedor"], items,
                                              form.cleaned_data["numero_comprobante"],
                                              form.cleaned_data["observaciones"], pedido)
        except servicios.StockError as e:
            form.add_error(None, str(e))
        else:
            messages.success(request, f"Nota de pedido N° {pedido.pk} guardada.")
            return redirect("pedido", pk=pedido.pk)
    proveedores = Pedido.objects.order_by("proveedor").values_list("proveedor", flat=True).distinct()
    return render(request, "stock/pedido_form.html", {
        "form": form, "formset": formset, "pedido": pedido, "proveedores": proveedores,
    })


@P.requiere_permiso(P.PEDIDOS_GESTIONAR)
def pedido_nuevo(request):
    return _formulario_pedido(request)


@P.requiere_permiso(P.PEDIDOS_GESTIONAR)
def pedido_editar(request, pk):
    pedido = get_object_or_404(Pedido, pk=pk)
    if not pedido.editable:
        messages.error(request, "Esta nota de pedido ya tiene productos recibidos o está cerrada: no se puede editar.")
        return redirect("pedido", pk=pk)
    return _formulario_pedido(request, pedido)


@require_POST
@P.requiere_permiso(P.PEDIDOS_GESTIONAR)
def pedido_cancelar(request, pk):
    pedido = get_object_or_404(Pedido, pk=pk)
    try:
        servicios.cancelar_pedido(request.user, pedido)
        messages.success(request, f"Nota de pedido N° {pedido.pk} cancelada.")
    except servicios.StockError as e:
        messages.error(request, str(e))
    return redirect("pedido", pk=pk)


@require_POST
@P.requiere_permiso(P.PEDIDOS_RECIBIR)
def pedido_item_cerrar(request, pk):
    item = get_object_or_404(PedidoItem.objects.select_related("pedido", "insumo"), pk=pk)
    try:
        servicios.cerrar_item(request.user, item)
        messages.success(request, f"{item.insumo} marcado como completo.")
    except servicios.StockError as e:
        messages.error(request, str(e))
    return redirect("pedido", pk=item.pedido_id)
