"""Exportación a Excel: un libro con stock, lotes, entradas, salidas, pedidos y vencidos.

Las fechas se guardan como fechas reales de Excel (se pueden ordenar y filtrar).
"""
from io import BytesIO

from django.db.models import Min, Q, Sum
from django.db.models.functions import Coalesce
from django.utils import timezone
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from .models import Egreso, Ingreso, Insumo, Lote, Pedido, Vencido

FORMATO_FECHA = "DD/MM/YYYY"
FORMATO_FECHA_HORA = "DD/MM/YYYY HH:MM"
_ENCABEZADO = PatternFill("solid", fgColor="0F5257")


def _local(dt):
    """Excel no admite zona horaria: se exporta la hora local sin tz."""
    return timezone.localtime(dt).replace(tzinfo=None) if dt else None


def _usuario(u):
    if u is None:
        return "Importado"
    return u.get_full_name() or u.username


def _hoja(wb, titulo, columnas, filas):
    """columnas: [(título, ancho, formato_o_None)]"""
    ws = wb.create_sheet(titulo)
    ws.append([c[0] for c in columnas])
    for celda in ws[1]:
        celda.font = Font(bold=True, color="FFFFFF")
        celda.fill = _ENCABEZADO
        celda.alignment = Alignment(vertical="center")
    for fila in filas:
        ws.append(list(fila))
        # Un texto cargado por usuarios que empieza con "=" no debe ejecutarse
        # como fórmula al abrir el Excel: se guarda como texto tal cual.
        for celda in ws[ws.max_row]:
            if celda.data_type == "f":
                celda.data_type = "s"
    for i, (_, ancho, formato) in enumerate(columnas, start=1):
        letra = get_column_letter(i)
        ws.column_dimensions[letra].width = ancho
        if formato:
            for celda in ws[letra][1:]:
                celda.number_format = formato
    ws.freeze_panes = "A2"
    if ws.max_row > 1:
        ws.auto_filter.ref = ws.dimensions
    return ws


def exportar_excel():
    wb = Workbook()
    wb.remove(wb.active)
    F, FH = FORMATO_FECHA, FORMATO_FECHA_HORA

    insumos = (Insumo.objects.con_stock()
               .annotate(proximo=Min("lotes__fecha_vencimiento", filter=Q(lotes__cantidad__gt=0)))
               .order_by("nombre"))
    _hoja(wb, "Stock", [("Código", 12, None), ("Insumo", 40, None), ("Stock", 10, None),
                        ("Próximo vencimiento", 20, F), ("Activo", 8, None)],
          ((i.codigo, i.nombre, i.stock, i.proximo, "Sí" if i.activo else "No") for i in insumos))

    lotes = Lote.objects.filter(cantidad__gt=0).select_related("insumo").order_by("insumo__nombre", "fecha_vencimiento")
    _hoja(wb, "Stock por lote", [("Código", 12, None), ("Insumo", 40, None), ("Lote", 18, None),
                                 ("Marca", 22, None), ("Vencimiento", 14, F), ("Cantidad", 10, None),
                                 ("Recuperado", 11, None)],
          ((l.insumo.codigo, l.insumo.nombre, l.numero, l.marca, l.fecha_vencimiento, l.cantidad,
            "Sí" if l.recuperado else "") for l in lotes))

    ingresos = Ingreso.objects.select_related("insumo", "usuario", "pedido_item").order_by("fecha_hora")
    _hoja(wb, "Entradas", [("Fecha y hora", 18, FH), ("Código", 12, None), ("Insumo", 40, None),
                           ("Marca", 22, None), ("Lote", 18, None), ("Vencimiento", 14, F),
                           ("Recibido", 10, None), ("No conforme", 12, None), ("Ingresado", 10, None),
                           ("ANMAT", 12, None), ("Nota de pedido", 14, None), ("Usuario", 20, None),
                           ("Observaciones", 40, None)],
          ((_local(i.fecha_hora), i.insumo.codigo, i.insumo.nombre, i.marca, i.numero_lote, i.fecha_vencimiento,
            i.cantidad_recibida, i.cantidad_no_conforme, i.cantidad_ingresada, i.get_consulta_anmat_display(),
            i.pedido_item.pedido_id if i.pedido_item else "", _usuario(i.usuario), i.observaciones)
           for i in ingresos))

    egresos = (Egreso.objects.select_related("insumo", "usuario", "destino")
               .prefetch_related("detalles__lote").order_by("fecha_hora"))
    _hoja(wb, "Salidas", [("Fecha y hora", 18, FH), ("Código", 12, None), ("Insumo", 40, None),
                          ("Cantidad", 10, None), ("Destino", 18, None), ("Lotes", 40, None),
                          ("Usuario", 20, None), ("Observaciones", 40, None)],
          ((_local(e.fecha_hora), e.insumo.codigo, e.insumo.nombre, e.cantidad,
            str(e.destino) if e.destino else "Sin especificar",
            ", ".join(f"{d.lote.numero} ({d.cantidad})" for d in e.detalles.all()),
            _usuario(e.usuario), e.observaciones) for e in egresos))

    filas_pedidos = []
    for p in Pedido.objects.select_related("creado_por").prefetch_related("items__insumo").order_by("fecha"):
        for item in p.items.annotate(recibida=Coalesce(Sum("ingresos__cantidad_recibida"), 0)):
            filas_pedidos.append((p.pk, _local(p.fecha), p.proveedor, p.numero_comprobante, p.get_estado_display(),
                                  item.insumo.nombre, item.cantidad_pedida, item.recibida,
                                  "Sí" if item.cerrado_manual or item.recibida >= item.cantidad_pedida else "No",
                                  _usuario(p.creado_por)))
    _hoja(wb, "Pedidos", [("N°", 8, None), ("Fecha", 18, FH), ("Proveedor", 28, None), ("Comprobante", 16, None),
                          ("Estado", 16, None), ("Insumo", 40, None), ("Pedido", 10, None),
                          ("Recibido", 10, None), ("Completo", 10, None), ("Cargado por", 20, None)],
          filas_pedidos)

    vencidos = Vencido.objects.select_related("lote__insumo", "recuperado_por").order_by("detectado")
    _hoja(wb, "Vencidos", [("Detectado", 12, F), ("Código", 12, None), ("Insumo", 40, None),
                           ("Lote", 18, None), ("Marca", 22, None), ("Vencimiento", 14, F),
                           ("Cantidad", 10, None), ("Recuperado", 11, None), ("Motivo", 40, None)],
          ((v.detectado, v.lote.insumo.codigo, v.lote.insumo.nombre, v.lote.numero, v.lote.marca,
            v.lote.fecha_vencimiento, v.cantidad, "Sí" if v.recuperado else "No", v.motivo_recuperacion)
           for v in vencidos))

    salida = BytesIO()
    wb.save(salida)
    return salida.getvalue()
