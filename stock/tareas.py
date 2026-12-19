"""Tareas automáticas que corren una vez por día (al primer uso del día)."""
import logging
import sqlite3
from datetime import datetime
from pathlib import Path

from django.conf import settings
from django.db import connection, transaction
from django.utils import timezone

from . import servicios
from .models import TareaDiaria

log = logging.getLogger(__name__)
_ultima_en_memoria = None


def respaldar_base(destino_dir=None):
    """Copia consistente de la base (funciona aunque haya usuarios conectados)."""
    origen_path = Path(str(connection.settings_dict["NAME"]))
    if not origen_path.is_file():  # base en memoria (tests): no hay nada que respaldar
        return None
    destino_dir = destino_dir or settings.RESPALDOS_DIR
    destino_dir.mkdir(parents=True, exist_ok=True)
    destino = destino_dir / f"farmacia_{datetime.now():%Y%m%d_%H%M%S}.sqlite3"
    # Conexión propia: no depende de la transacción de la petición en curso.
    origen = sqlite3.connect(origen_path, timeout=20)
    copia = sqlite3.connect(destino)
    try:
        origen.backup(copia)
    finally:
        copia.close()
        origen.close()
    respaldos = sorted(destino_dir.glob("farmacia_*.sqlite3"))
    for viejo in respaldos[:-settings.RESPALDOS_A_CONSERVAR]:
        viejo.unlink(missing_ok=True)
    return destino


def ejecutar_si_corresponde():
    global _ultima_en_memoria
    hoy = timezone.localdate()
    if _ultima_en_memoria == hoy:
        return
    with transaction.atomic():
        tarea, creada = TareaDiaria.objects.get_or_create(nombre="diaria", defaults={"ultima_ejecucion": hoy})
        if not creada and tarea.ultima_ejecucion >= hoy:
            _ultima_en_memoria = hoy
            return
        tarea.ultima_ejecucion = hoy
        tarea.save()
        vencidos = servicios.procesar_vencidos(hoy)
    if vencidos:
        log.info("Se retiraron %s lote(s) vencido(s)", len(vencidos))
    try:
        respaldar_base()
    except Exception:
        log.exception("No se pudo hacer el respaldo diario")
    _ultima_en_memoria = hoy
