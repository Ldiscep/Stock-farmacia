import sqlite3
import tempfile
from pathlib import Path

from django.test import TestCase

from stock import servicios
from stock.importacion import importar
from stock.models import Egreso, Ingreso, Insumo, Vencido


class ImportarBaseAnterior(TestCase):
    def test_importa_base_del_programa_original(self):
        carpeta = Path(tempfile.mkdtemp())
        ruta = carpeta / "farmacia.db"
        c = sqlite3.connect(ruta)
        c.executescript("""
            CREATE TABLE drogas (codigo TEXT PRIMARY KEY, nombre TEXT, stock INTEGER DEFAULT 0);
            CREATE TABLE ingresos (id INTEGER PRIMARY KEY AUTOINCREMENT, nombre TEXT, cantidad INTEGER,
                                   fecha_vencimiento TEXT, lote TEXT);
            CREATE TABLE vencidos (id INTEGER PRIMARY KEY AUTOINCREMENT, nombre TEXT, cantidad INTEGER,
                                   fecha_vencimiento TEXT, fecha_detectado TEXT, lote TEXT, recuperado INTEGER DEFAULT 0);
            CREATE TABLE movimientos (id INTEGER PRIMARY KEY AUTOINCREMENT, nombre TEXT, tipo TEXT,
                                      cantidad INTEGER, fecha TEXT, lote TEXT);
            INSERT INTO drogas VALUES ('M-A02', 'ADRENALINA', 9), ('X-1', 'GASAS', 0);
            INSERT INTO ingresos (nombre, cantidad, fecha_vencimiento, lote) VALUES ('ADRENALINA', 6, '2030-01-01', 'L1');
            INSERT INTO vencidos (nombre, cantidad, fecha_vencimiento, fecha_detectado, lote) VALUES
                ('ADRENALINA', 2, '2020-01-01', '2020-01-02', 'L0');
            INSERT INTO movimientos (nombre, tipo, cantidad, fecha, lote) VALUES
                ('ADRENALINA', 'ingreso', 9, '2024-05-01', 'L1'), ('ADRENALINA', 'egreso', 1, '2024-05-02', NULL);
        """)
        c.close()

        resumen = importar(ruta)

        adre = Insumo.objects.get(codigo="M-A02")
        self.assertEqual(servicios.stock_de(adre), 9)  # 6 en L1 + 3 sin lote asociado
        self.assertTrue(Insumo.objects.filter(codigo="X-1", nombre="GASAS").exists())
        self.assertEqual((Ingreso.objects.count(), Egreso.objects.count(), Vencido.objects.count()), (1, 1, 1))
        self.assertTrue(Ingreso.objects.get().importado)
        self.assertEqual(resumen["insumos"], 1)
        # El archivo original queda intacto
        c = sqlite3.connect(ruta)
        self.assertEqual(c.execute("PRAGMA user_version").fetchone()[0], 0)
        c.close()
        with self.assertRaises(ValueError):
            importar(ruta)
