"""Importa los datos de la versión de escritorio (farmacia.db).

Acepta tanto el formato original como el revisado: primero se normaliza una
COPIA con el código de la versión anterior (escritorio_anterior/) y después
se cargan los datos acá. El archivo original no se modifica.
"""
import shutil
import sqlite3
import sys
import tempfile
from datetime import datetime, time
from pathlib import Path

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from .models import Egreso, Ingreso, Insumo, Lote, Vencido

MARCA_DESCONOCIDA = "SIN DATO"
LOTE_DESCONOCIDO = "S/L"


def _normalizar_copia(origen):
    carpeta = Path(tempfile.mkdtemp(prefix="farmacia_import_"))
    copia = carpeta / "farmacia.db"
    shutil.copy2(origen, copia)
    anterior = str(Path(settings.BASE_DIR) / "escritorio_anterior")
    if anterior not in sys.path:
        sys.path.insert(0, anterior)
    from farmacia import db as db_anterior  # noqa: E402  (código de la versión de escritorio)
    db_anterior.inicializar_db(str(copia))
    return copia


def _fecha(texto):
    try:
        return datetime.strptime(texto, "%Y-%m-%d").date() if texto else None
    except ValueError:
        return None


def _momento(texto):
    fecha = _fecha(texto) or timezone.localdate()
    return timezone.make_aware(datetime.combine(fecha, time(0, 0)))


@transaction.atomic
def importar(origen, forzar=False):
    if not forzar and (Ingreso.objects.exists() or Egreso.objects.exists()):
        raise ValueError("La base nueva ya tiene movimientos. Usá --forzar si igual querés importar.")
    copia = _normalizar_copia(origen)
    conn = sqlite3.connect(copia)
    resumen = {"insumos": 0, "lotes": 0, "entradas": 0, "salidas": 0, "vencidos": 0}
    try:
        insumos = {}
        for codigo, nombre in conn.execute("SELECT codigo, nombre FROM drogas"):
            insumo = Insumo.objects.filter(codigo__iexact=codigo).first()
            if insumo is None:
                if Insumo.objects.filter(nombre__iexact=nombre).exists():
                    nombre = f"{nombre} ({codigo})"
                insumo = Insumo.objects.create(codigo=codigo, nombre=nombre)
                resumen["insumos"] += 1
            insumos[codigo] = insumo

        def lote_de(codigo, numero, vto, recuperado=False):
            lote, _ = Lote.objects.get_or_create(
                insumo=insumos[codigo], numero=(numero or LOTE_DESCONOCIDO).upper(),
                marca=MARCA_DESCONOCIDA, fecha_vencimiento=_fecha(vto),
                defaults={"recuperado": recuperado},
            )
            return lote

        for codigo, numero, vto, cantidad, recuperado in conn.execute(
                "SELECT codigo, lote, fecha_vencimiento, cantidad, recuperado FROM lotes"):
            lote = lote_de(codigo, numero, vto, bool(recuperado))
            lote.cantidad += cantidad
            lote.recuperado = lote.recuperado or bool(recuperado)
            lote.save()
            resumen["lotes"] += 1

        for codigo, numero, vto, cantidad, detectado, recuperado in conn.execute(
                "SELECT codigo, lote, fecha_vencimiento, cantidad, fecha_detectado, recuperado FROM vencidos"):
            Vencido.objects.create(
                lote=lote_de(codigo, numero, vto), cantidad=cantidad, detectado=_fecha(detectado) or timezone.localdate(),
                recuperado_en=_momento(detectado) if recuperado else None,
                motivo_recuperacion="Recuperado en la versión anterior" if recuperado else "",
            )
            resumen["vencidos"] += 1

        for codigo, tipo, cantidad, fecha, numero in conn.execute(
                "SELECT codigo, tipo, cantidad, fecha, lote FROM movimientos WHERE codigo IS NOT NULL ORDER BY id"):
            if codigo not in insumos:
                continue
            if tipo == "ingreso":
                Ingreso.objects.create(
                    fecha_hora=_momento(fecha), insumo=insumos[codigo], importado=True,
                    numero_lote=(numero or LOTE_DESCONOCIDO).upper(), marca=MARCA_DESCONOCIDA,
                    cantidad_recibida=cantidad, cantidad_ingresada=cantidad, consulta_anmat=Ingreso.ANMAT_OK,
                    observaciones="Importado de la versión anterior (sin hora, marca ni consulta ANMAT).",
                )
                resumen["entradas"] += 1
            elif tipo == "egreso":
                Egreso.objects.create(
                    fecha_hora=_momento(fecha), insumo=insumos[codigo], cantidad=cantidad, importado=True,
                    observaciones=f"Importado de la versión anterior (sin destino){f'; lote {numero}' if numero else ''}.",
                )
                resumen["salidas"] += 1
    finally:
        conn.close()
        shutil.rmtree(copia.parent, ignore_errors=True)
    return resumen
