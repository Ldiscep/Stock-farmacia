"""Configuración general de la aplicación.

Todo valor "mágico" (rutas, formatos, umbrales) vive acá para poder
cambiarlo en un solo lugar.
"""
import os
import sys


def obtener_ruta_base():
    """Carpeta donde viven la base de datos, el logo y los exportados."""
    if getattr(sys, "frozen", False):
        # Ejecutándose como .exe (PyInstaller)
        return os.path.dirname(sys.executable)
    # Ejecutándose como script: la carpeta que contiene el paquete `farmacia`
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


RUTA_BASE = obtener_ruta_base()
DB_PATH = os.path.join(RUTA_BASE, "farmacia.db")
LOGO_PATH = os.path.join(RUTA_BASE, "logo.png")
CARPETA_RESPALDOS = os.path.join(RUTA_BASE, "respaldos")

# Formatos de fecha: en la base siempre ISO (ordenable como texto),
# en pantalla y Excel formato argentino.
FORMATO_FECHA_DB = "%Y-%m-%d"
FORMATO_FECHA_UI = "%d/%m/%Y"

# Un producto se marca "cercano a vencer" si vence dentro de estos días.
DIAS_AVISO_VENCIMIENTO = 7

TITULO_APP = "Farmacia - Control de Stock"
TEMA = "cosmo"
