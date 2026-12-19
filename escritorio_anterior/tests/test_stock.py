import sqlite3
from datetime import date, timedelta

import pytest

from farmacia import db, stock
from farmacia.stock import StockError

HOY = date(2026, 12, 18)
AYER = (HOY - timedelta(days=1)).isoformat()
MANANA = (HOY + timedelta(days=1)).isoformat()
EN_UN_MES = (HOY + timedelta(days=30)).isoformat()


@pytest.fixture
def db_path(tmp_path, monkeypatch):
    monkeypatch.setattr(stock, "hoy", lambda: HOY)
    ruta = str(tmp_path / "test.db")
    db.inicializar_db(ruta)
    return ruta


@pytest.fixture
def conn(db_path):
    with db.conectar(db_path) as c:
        yield c


def stock_de(conn, codigo):
    return stock.obtener_droga(conn, codigo).stock


# --- inicialización ---------------------------------------------------------

def test_base_nueva_trae_drogas_predefinidas(conn):
    assert len(stock.listar_drogas(conn)) == len(db.DROGAS_PREDEFINIDAS)
    assert all(d.stock == 0 for d in stock.listar_drogas(conn))


def test_insumo_eliminado_no_reaparece_al_reiniciar_app(db_path):
    with db.conectar(db_path) as c:
        stock.eliminar_insumo(c, "M-A01")
    db.inicializar_db(db_path)  # simula volver a abrir el programa
    with db.conectar(db_path) as c:
        with pytest.raises(StockError):
            stock.obtener_droga(c, "M-A01")


# --- ingresos / egresos -----------------------------------------------------

def test_ingreso_suma_stock_y_registra_movimiento(conn):
    assert stock.registrar_ingreso(conn, "M-A02", 10, "L1", EN_UN_MES) == 10
    movs = stock.historial(conn)
    assert [(m.tipo, m.cantidad, m.lote) for m in movs] == [("ingreso", 10, "L1")]


@pytest.mark.parametrize("cantidad", ["0", "-3", "abc", "", "2.5"])
def test_cantidad_invalida(conn, cantidad):
    with pytest.raises(StockError):
        stock.registrar_ingreso(conn, "M-A02", cantidad)


def test_egreso_sin_stock_no_modifica_nada(conn):
    stock.registrar_ingreso(conn, "M-A02", 5, "L1")
    with pytest.raises(StockError):
        stock.registrar_egreso(conn, "M-A02", 6)
    assert stock_de(conn, "M-A02") == 5
    assert len(stock.historial(conn, tipo="egreso")) == 0


def test_egreso_sin_lote_descuenta_de_los_lotes_fifo(conn):
    stock.registrar_ingreso(conn, "M-A02", 5, "TARDE", EN_UN_MES)
    stock.registrar_ingreso(conn, "M-A02", 5, "PRONTO", MANANA)
    stock.registrar_egreso(conn, "M-A02", 7)
    lotes = {l.lote: l.cantidad for l in stock.listar_lotes(conn, "M-A02")}
    assert lotes == {"TARDE": 3}  # primero se consumió el que vence antes
    assert stock_de(conn, "M-A02") == 3


def test_egreso_de_lote_con_varios_ingresos_del_mismo_lote(conn):
    # Bug viejo: el UPDATE descontaba la cantidad de CADA fila del lote
    stock.registrar_ingreso(conn, "M-A02", 5, "L1", EN_UN_MES)
    stock.registrar_ingreso(conn, "M-A02", 5, "L1", EN_UN_MES)
    stock.registrar_egreso(conn, "M-A02", 7, "L1")
    assert stock_de(conn, "M-A02") == 3


def test_egreso_de_lote_usa_el_total_del_lote(conn):
    # Bug viejo: validaba contra la primera fila del lote, no contra la suma
    stock.registrar_ingreso(conn, "M-A02", 2, "L1")
    stock.registrar_ingreso(conn, "M-A02", 8, "L1")
    stock.registrar_egreso(conn, "M-A02", 9, "L1")
    assert stock_de(conn, "M-A02") == 1


def test_egreso_de_lote_especifico_insuficiente(conn):
    stock.registrar_ingreso(conn, "M-A02", 2, "L1")
    stock.registrar_ingreso(conn, "M-A02", 10, "L2")
    with pytest.raises(StockError, match="lote L1"):
        stock.registrar_egreso(conn, "M-A02", 3, "L1")


def test_egreso_solo_sin_lote(conn):
    stock.registrar_ingreso(conn, "M-A02", 4)  # sin lote
    stock.registrar_ingreso(conn, "M-A02", 4, "L1", MANANA)
    stock.registrar_egreso(conn, "M-A02", 4, stock.SIN_LOTE)
    assert [(l.lote, l.cantidad) for l in stock.listar_lotes(conn, "M-A02")] == [("L1", 4)]


def test_egreso_registra_un_movimiento_por_lote(conn):
    stock.registrar_ingreso(conn, "M-A02", 3, "A", MANANA)
    stock.registrar_ingreso(conn, "M-A02", 3, "B", EN_UN_MES)
    stock.registrar_egreso(conn, "M-A02", 5)
    egresos = sorted((m.lote, m.cantidad) for m in stock.historial(conn, tipo="egreso"))
    assert egresos == [("A", 3), ("B", 2)]


def test_lote_vacio_se_guarda_como_sin_lote(conn):
    stock.registrar_ingreso(conn, "M-A02", 3, "   ")
    assert stock.listar_lotes(conn, "M-A02")[0].lote is None


# --- vencimientos -----------------------------------------------------------

def test_estado_vencimiento():
    assert stock.estado_vencimiento(AYER, HOY) == "vencido"
    assert stock.estado_vencimiento(HOY.isoformat(), HOY) == "cercano"  # vence hoy: todavía sirve
    assert stock.estado_vencimiento(EN_UN_MES, HOY) == "normal"
    assert stock.estado_vencimiento(None, HOY) == "normal"


def test_procesar_vencidos_saca_del_stock(conn):
    stock.registrar_ingreso(conn, "M-A02", 5, "VIEJO", AYER)
    stock.registrar_ingreso(conn, "M-A02", 5, "NUEVO", EN_UN_MES)
    nuevos = stock.procesar_vencidos(conn)
    assert [(v.lote, v.cantidad) for v in nuevos] == [("VIEJO", 5)]
    assert stock_de(conn, "M-A02") == 5
    assert stock.procesar_vencidos(conn) == []  # no se duplica


def test_vence_hoy_no_se_procesa(conn):
    stock.registrar_ingreso(conn, "M-A02", 5, "L", HOY.isoformat())
    assert stock.procesar_vencidos(conn) == []


def test_recuperar_vencido_vuelve_al_stock_y_no_vence_de_nuevo(conn):
    stock.registrar_ingreso(conn, "M-A02", 5, "VIEJO", AYER)
    (vencido,) = stock.procesar_vencidos(conn)
    stock.recuperar_vencido(conn, vencido.id)
    assert stock_de(conn, "M-A02") == 5
    assert stock.procesar_vencidos(conn) == []
    with pytest.raises(StockError):
        stock.recuperar_vencido(conn, vencido.id)
    tipos = {m.tipo for m in stock.historial(conn)}
    assert tipos == {"ingreso", "vencido", "recuperado"}


def test_vencido_sin_lote_no_queda_atascado(conn):
    # Bug viejo: dos ingresos sin lote con la misma fecha -> el segundo nunca vencía
    stock.registrar_ingreso(conn, "M-A02", 2, None, AYER)
    stock.registrar_ingreso(conn, "M-A02", 3, None, AYER)
    assert len(stock.procesar_vencidos(conn)) == 2
    assert stock_de(conn, "M-A02") == 0


def test_fecha_ui():
    assert stock.fecha_ui_a_db("31/12/2026") == "2026-12-31"
    assert stock.fecha_ui_a_db("  ") is None
    with pytest.raises(StockError):
        stock.fecha_ui_a_db("31/02/2026")


# --- insumos ----------------------------------------------------------------

def test_agregar_insumo_codigo_automatico_y_nombre_unico(conn):
    c1 = stock.agregar_insumo(conn, "gasas")
    c2 = stock.agregar_insumo(conn, "jeringas")
    assert c1 != c2 and c1.startswith("AUTO-")
    with pytest.raises(StockError):
        stock.agregar_insumo(conn, "Gasas")  # mismo nombre, distinta mayúscula
    with pytest.raises(StockError):
        stock.agregar_insumo(conn, "otra", "M-A01")  # código repetido


def test_renombrar_conserva_lotes_y_vencidos(conn):
    # Bug viejo: al renombrar, los lotes quedaban "huérfanos" (se vinculaban por nombre)
    stock.registrar_ingreso(conn, "M-A02", 5, "L1", EN_UN_MES)
    stock.renombrar_insumo(conn, "M-A02", "epinefrina")
    d = stock.obtener_droga(conn, "M-A02")
    assert (d.nombre, d.stock) == ("EPINEFRINA", 5)
    with pytest.raises(StockError):
        stock.renombrar_insumo(conn, "M-A02", "atropina")  # ya existe


def test_eliminar_borra_lotes_pero_conserva_historial(conn):
    stock.registrar_ingreso(conn, "M-A02", 5, "L1")
    stock.eliminar_insumo(conn, "M-A02")
    assert stock.listar_lotes(conn, "M-A02") == []
    assert len(stock.historial(conn, "ADRENALINA")) == 1


def test_resumen_uso(conn):
    stock.registrar_ingreso(conn, "M-A02", 10)
    stock.registrar_egreso(conn, "M-A02", 4)
    conn.execute("INSERT INTO movimientos (codigo, nombre, tipo, cantidad, fecha) "
                 "VALUES ('M-A02', 'ADRENALINA', 'egreso', 3, '2020-01-01')")
    fila = [r for r in stock.resumen_uso(conn, "adrenalina")][0]
    assert fila == ("M-A02", "ADRENALINA", 7, 4)


# --- transacciones ----------------------------------------------------------

def test_error_hace_rollback(db_path):
    with pytest.raises(RuntimeError):
        with db.conectar(db_path) as c:
            stock.registrar_ingreso(c, "M-A02", 5)
            raise RuntimeError("falla a mitad de operación")
    with db.conectar(db_path) as c:
        assert stock_de(c, "M-A02") == 0


def test_reiniciar_db_hace_respaldo_y_borra_historial(db_path, tmp_path):
    with db.conectar(db_path) as c:
        stock.registrar_ingreso(c, "M-A02", 5)
    respaldo = db.reiniciar_db(db_path, str(tmp_path / "resp"))
    with db.conectar(db_path) as c:
        assert stock_de(c, "M-A02") == 0
        assert stock.historial(c) == []
    with db.conectar(respaldo) as c:
        assert stock_de(c, "M-A02") == 5


# --- migración desde el programa viejo ---------------------------------------

def test_migra_base_del_programa_viejo(tmp_path):
    ruta = str(tmp_path / "vieja.db")
    c = sqlite3.connect(ruta)
    c.executescript("""
        CREATE TABLE drogas (codigo TEXT PRIMARY KEY, nombre TEXT, stock INTEGER DEFAULT 0);
        CREATE TABLE ingresos (id INTEGER PRIMARY KEY AUTOINCREMENT, nombre TEXT, cantidad INTEGER,
                               fecha_vencimiento TEXT, lote TEXT);
        CREATE TABLE vencidos (id INTEGER PRIMARY KEY AUTOINCREMENT, nombre TEXT, cantidad INTEGER,
                               fecha_vencimiento TEXT, fecha_detectado TEXT, lote TEXT,
                               recuperado INTEGER DEFAULT 0);
        CREATE TABLE movimientos (id INTEGER PRIMARY KEY AUTOINCREMENT, nombre TEXT, tipo TEXT,
                                  cantidad INTEGER, fecha TEXT, lote TEXT);
        INSERT INTO drogas VALUES ('M-A02', 'ADRENALINA', 12), ('X1', 'GASAS', 0), ('X2', 'GASAS', 0);
        INSERT INTO ingresos (nombre, cantidad, fecha_vencimiento, lote) VALUES
            ('ADRENALINA', 5, '2030-01-01', 'L1'),
            ('ADRENALINA', 3, '2020-01-01', 'N/A'),
            ('NOMBRE VIEJO', 4, NULL, 'Z');
        INSERT INTO vencidos (nombre, cantidad, fecha_vencimiento, fecha_detectado, lote, recuperado) VALUES
            ('ADRENALINA', 3, '2020-01-01', '2020-01-02', 'N/A', 1);
        INSERT INTO movimientos (nombre, tipo, cantidad, fecha, lote) VALUES
            ('ADRENALINA', 'ingreso', 12, '2024-05-01', NULL);
    """)
    c.close()

    db.inicializar_db(ruta)

    with db.conectar(ruta) as conn:
        # stock 12 = 5 (L1) + 3 (recuperado) + 4 que estaban sin lote asociado
        assert stock_de(conn, "M-A02") == 12
        lotes = {(l.lote, l.cantidad, l.recuperado) for l in stock.listar_lotes(conn, "M-A02")}
        assert lotes == {("L1", 5, False), (None, 3, True), (None, 4, False)}
        # nombres duplicados se desambiguan, nada se pierde
        nombres = {d.nombre for d in stock.listar_drogas(conn, "GASAS")}
        assert nombres == {"GASAS", "GASAS (X2)"}
        # ingresos de un insumo renombrado quedan bajo un insumo recuperado
        assert stock.listar_drogas(conn, "NOMBRE VIEJO")[0].stock == 4
        assert len(stock.listar_vencidos(conn)) == 1
        assert stock.historial(conn)[0].codigo == "M-A02"
        # el recuperado no vuelve a vencer
        assert stock.procesar_vencidos(conn) == []
