"""Exportación de datos a Excel."""
import os
from datetime import datetime

import openpyxl
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter

from . import config, stock


def _hoja(wb, titulo, encabezados, filas, primera=False):
    ws = wb.active if primera else wb.create_sheet()
    ws.title = titulo
    ws.append(encabezados)
    for celda in ws[1]:
        celda.font = Font(bold=True)
    for fila in filas:
        ws.append(list(fila))
    # Ancho de columnas aproximado al contenido
    for i, _ in enumerate(encabezados, start=1):
        letra = get_column_letter(i)
        largo = max((len(str(c.value)) for c in ws[letra] if c.value is not None), default=8)
        ws.column_dimensions[letra].width = min(largo + 2, 60)
    ws.freeze_panes = "A2"
    return ws


def exportar_a_excel(conn, carpeta=None):
    """Genera el .xlsx y devuelve su ruta."""
    f = stock.fecha_db_a_ui
    wb = openpyxl.Workbook()

    _hoja(wb, "Stock total", ["Código", "Nombre", "Stock"],
          ((d.codigo, d.nombre, d.stock) for d in stock.listar_drogas(conn)), primera=True)

    _hoja(wb, "Stock por lote", ["Código", "Nombre", "Lote", "Cantidad", "Vencimiento", "Recuperado"],
          ((l.codigo, l.nombre, l.lote or "Sin lote", l.cantidad, f(l.fecha_vencimiento),
            "Sí" if l.recuperado else "") for l in stock.listar_lotes(conn)))

    _hoja(wb, "Vencidos", ["Código", "Nombre", "Lote", "Cantidad", "Vencimiento", "Detectado", "Recuperado"],
          ((v.codigo, v.nombre, v.lote or "Sin lote", v.cantidad, f(v.fecha_vencimiento),
            f(v.fecha_detectado), "Sí" if v.recuperado else "No") for v in stock.listar_vencidos(conn)))

    _hoja(wb, "Movimientos", ["Fecha", "Código", "Nombre", "Tipo", "Cantidad", "Lote"],
          ((f(m.fecha), m.codigo or "", m.nombre, m.tipo.capitalize(), m.cantidad, m.lote or "")
           for m in stock.historial(conn)))

    carpeta = carpeta or config.RUTA_BASE
    archivo = os.path.join(carpeta, f"stock_farmacia_{datetime.now():%Y%m%d_%H%M%S}.xlsx")
    wb.save(archivo)
    return archivo
