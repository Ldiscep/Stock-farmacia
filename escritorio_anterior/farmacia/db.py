"""Acceso a la base de datos: conexión, esquema y migraciones.

Esquema (versión 1):

    drogas       codigo (PK), nombre (único)
    lotes        existencias reales: una fila por ingreso (droga, lote, vto, cantidad)
    vencidos     lotes que vencieron y salieron del stock
    movimientos  historial de ingresos / egresos / vencidos / recuperados

El stock de una droga NO se guarda: es la suma de `lotes.cantidad`.
Así no puede desincronizarse.

Para cambiar el esquema en el futuro: agregar una función `_migracion_N`
al final de MIGRACIONES. Se ejecuta una sola vez por base, en orden,
y la versión queda guardada en `PRAGMA user_version`.
"""
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime

from . import config

DROGAS_PREDEFINIDAS = [
    ("M-A01", "ACIDO TRANEXAMICO"), ("M-A02", "ADRENALINA"), ("M-A03", "AMINOFILINA"),
    ("M-A04", "ATRACURIO"), ("M-A05", "ATROPINA"), ("M-B06", "BETAMETASONA"),
    ("M-B07", "BETAMETASONA CRONO"), ("M-B08", "BETAMETASONA CRONO KIT"),
    ("M-B09", "BICARBONATO 100ML"), ("M-B10", "BUPIVACAINA HIPERBARICA"),
    ("M-B11", "BUPIVACAINA ISOBARICA"), ("M-C12", "CARTICAINA"), ("M-C13", "CEFAZOLINA"),
    ("M-C14", "CIPROFLOXACINA"), ("M-C15", "CLINDAMICINA"), ("M-C16", "CLONIDINA"),
    ("M-C17", "CLORURADA HIPERTONICA"), ("M-C18", "CLORURO DE CALCIO"), ("M-D19", "DEXAMETASONA"),
    ("M-D20", "DICLOFENAC"), ("M-D21", "DIFENHIDRAMINA"), ("M-D22", "DIPIRONA"),
    ("M-D23", "DOBUTAMINA"), ("M-D24", "DOPAMINA"), ("M-E25", "ETILEFRINA"),
    ("M-F26", "FENILEFRINA"), ("M-F27", "FENTANILO"), ("M-F28", "FLUMAZENIL"),
    ("M-G29", "GENTAMICINA"), ("M-G30", "GLUCONATO DE CALCIO"), ("M-G31", "GLUCOSADA HIPERTONICA"),
    ("M-H32", "HEPARINA"), ("M-H33", "HIDROCORTISONA"), ("M-K34", "KETOROLAC"),
    ("M-L35", "LIDOCAINA 20ML"), ("M-L36", "LIDOCAINA 5ML"), ("M-L37", "LIDOCAINA C/EPINEFRINA"),
    ("M-L38", "LIDOCAINA JALEA"), ("M-M39", "METOCLOPRAMIDA"), ("M-M40", "METRONIDAZOL"),
    ("M-M41", "MIDAZOLAM"), ("M-N42", "NORADRENALINA"), ("M-N43", "NTG"),
    ("M-O44", "ONDASENTRON"), ("M-P45", "PROPOFOL"), ("M-R46", "RANITIDINA"),
    ("M-R47", "REMIFENTANILO"), ("M-R48", "RINGER LACTATO"), ("M-S49", "SEVOFLURANO/ SEVORANE"),
    ("M-S50", "SOL. DEXTROSA EN AGUA"), ("M-S51", "SUCCINICOLINA"), ("M-T52", "TRAMADOL"),
    ("M-V53", "VANCOMICINA"), ("M-A54", "AMIODARONA"), ("M-G55", "GELATINA MODIFICADA"),
    ("M-N56", "NALOXONA"),
]

TIPOS_MOVIMIENTO = ("ingreso", "egreso", "vencido", "recuperado")

ESQUEMA_V1 = f"""
CREATE TABLE drogas (
    codigo TEXT PRIMARY KEY,
    nombre TEXT NOT NULL UNIQUE COLLATE NOCASE
);

CREATE TABLE lotes (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    codigo            TEXT NOT NULL REFERENCES drogas(codigo)
                          ON UPDATE CASCADE ON DELETE CASCADE,
    lote              TEXT,                 -- NULL = sin número de lote
    fecha_vencimiento TEXT,                 -- YYYY-MM-DD o NULL
    cantidad          INTEGER NOT NULL CHECK (cantidad > 0),
    recuperado        INTEGER NOT NULL DEFAULT 0  -- 1 = vencido recuperado a mano
);
CREATE INDEX idx_lotes_codigo ON lotes(codigo);
CREATE INDEX idx_lotes_vto ON lotes(fecha_vencimiento);

CREATE TABLE vencidos (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    codigo            TEXT NOT NULL REFERENCES drogas(codigo)
                          ON UPDATE CASCADE ON DELETE CASCADE,
    lote              TEXT,
    fecha_vencimiento TEXT,
    cantidad          INTEGER NOT NULL,
    fecha_detectado   TEXT NOT NULL,
    recuperado        INTEGER NOT NULL DEFAULT 0
);

-- Sin FK: el historial se conserva aunque se elimine el insumo.
-- `nombre` es una copia del nombre al momento del movimiento.
CREATE TABLE movimientos (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    codigo   TEXT,
    nombre   TEXT NOT NULL,
    tipo     TEXT NOT NULL CHECK (tipo IN {TIPOS_MOVIMIENTO!r}),
    cantidad INTEGER NOT NULL,
    fecha    TEXT NOT NULL,                 -- YYYY-MM-DD
    lote     TEXT
);
CREATE INDEX idx_mov_codigo ON movimientos(codigo);
CREATE INDEX idx_mov_fecha ON movimientos(fecha);
"""


# ----------------------------------------------------------------------------
# Conexión
# ----------------------------------------------------------------------------

def _abrir(db_path):
    conn = sqlite3.connect(db_path or config.DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


@contextmanager
def conectar(db_path=None):
    """Abre una conexión y la cierra siempre.

    Si el bloque termina bien hace commit; si lanza una excepción hace
    rollback, así una operación nunca queda a medias.
    """
    conn = _abrir(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# ----------------------------------------------------------------------------
# Migraciones
# ----------------------------------------------------------------------------

def _tablas(conn):
    return {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}


def _columnas(conn, tabla):
    return {r[1] for r in conn.execute(f"PRAGMA table_info({tabla})")}


def _migracion_1(conn):
    """Crea el esquema v1. Si encuentra una base del programa viejo
    (tablas drogas/ingresos/vencidos/movimientos indexadas por nombre),
    convierte sus datos."""
    viejas = _tablas(conn) & {"drogas", "ingresos", "vencidos", "movimientos"}
    for t in viejas:
        conn.execute(f"ALTER TABLE {t} RENAME TO viejo_{t}")

    # (no se usa executescript porque hace COMMIT y rompería la transacción)
    for sentencia in ESQUEMA_V1.split(";"):
        if sentencia.strip():
            conn.execute(sentencia)

    if "drogas" not in viejas:
        conn.executemany("INSERT INTO drogas (codigo, nombre) VALUES (?, ?)", DROGAS_PREDEFINIDAS)
    else:
        _convertir_base_vieja(conn, viejas)

    for t in viejas:
        conn.execute(f"DROP TABLE viejo_{t}")


def _convertir_base_vieja(conn, viejas):
    codigo_por_nombre = {}
    huerfanos = 0

    def codigo_de(nombre):
        nonlocal huerfanos
        nombre = (nombre or "SIN NOMBRE").strip().upper()
        clave = nombre.casefold()
        if clave not in codigo_por_nombre:
            # Registros cuyo insumo fue renombrado/eliminado en la versión vieja
            huerfanos += 1
            codigo = f"RECUP-{huerfanos:03d}"
            conn.execute("INSERT INTO drogas (codigo, nombre) VALUES (?, ?)", (codigo, nombre))
            codigo_por_nombre[clave] = codigo
        return codigo_por_nombre[clave]

    # Drogas (el programa viejo permitía nombres repetidos: se desambiguan)
    stock_viejo = {}
    for codigo, nombre, stock in conn.execute("SELECT codigo, nombre, stock FROM viejo_drogas").fetchall():
        nombre = (nombre or codigo).strip().upper()
        if nombre.casefold() in codigo_por_nombre:
            nombre = f"{nombre} ({codigo})"
        conn.execute("INSERT INTO drogas (codigo, nombre) VALUES (?, ?)", (codigo, nombre))
        codigo_por_nombre[nombre.casefold()] = codigo
        stock_viejo[codigo] = stock or 0

    # Vencidos (antes de lotes, para saber qué ingresos eran recuperados)
    recuperados = set()
    if "vencidos" in viejas:
        cols = _columnas(conn, "viejo_vencidos")
        sel_lote = "lote" if "lote" in cols else "NULL"
        sel_rec = "recuperado" if "recuperado" in cols else "0"
        filas = conn.execute(
            f"SELECT nombre, cantidad, fecha_vencimiento, fecha_detectado, {sel_lote}, {sel_rec} "
            "FROM viejo_vencidos"
        ).fetchall()
        for nombre, cant, vto, detectado, lote, rec in filas:
            codigo = codigo_de(nombre)
            lote = None if lote in (None, "", "N/A") else lote
            conn.execute(
                "INSERT INTO vencidos (codigo, lote, fecha_vencimiento, cantidad, fecha_detectado, recuperado) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (codigo, lote, vto, cant or 0, detectado or "", 1 if rec else 0),
            )
            if rec:
                recuperados.add((codigo, lote, vto))

    # Lotes
    if "ingresos" in viejas:
        cols = _columnas(conn, "viejo_ingresos")
        sel_lote = "lote" if "lote" in cols else "NULL"
        filas = conn.execute(
            f"SELECT nombre, cantidad, fecha_vencimiento, {sel_lote} FROM viejo_ingresos"
        ).fetchall()
        for nombre, cant, vto, lote in filas:
            if not cant or cant <= 0:
                continue
            codigo = codigo_de(nombre)
            lote = None if lote in (None, "", "N/A") else lote
            rec = 1 if (codigo, lote, vto) in recuperados else 0
            conn.execute(
                "INSERT INTO lotes (codigo, lote, fecha_vencimiento, cantidad, recuperado) VALUES (?, ?, ?, ?, ?)",
                (codigo, lote, vto, cant, rec),
            )

    # El programa viejo podía tener stock sin lote asociado (egresos/ingresos
    # que no tocaban `ingresos`). Esa diferencia se conserva como "sin lote".
    for codigo, stock in stock_viejo.items():
        en_lotes = conn.execute(
            "SELECT COALESCE(SUM(cantidad), 0) FROM lotes WHERE codigo = ?", (codigo,)
        ).fetchone()[0]
        if stock > en_lotes:
            conn.execute(
                "INSERT INTO lotes (codigo, lote, fecha_vencimiento, cantidad) VALUES (?, NULL, NULL, ?)",
                (codigo, stock - en_lotes),
            )

    # Historial
    if "movimientos" in viejas:
        filas = conn.execute(
            "SELECT nombre, tipo, cantidad, fecha, lote FROM viejo_movimientos ORDER BY id"
        ).fetchall()
        for nombre, tipo, cant, fecha, lote in filas:
            if tipo not in TIPOS_MOVIMIENTO:
                continue
            codigo = codigo_por_nombre.get((nombre or "").strip().upper().casefold())
            conn.execute(
                "INSERT INTO movimientos (codigo, nombre, tipo, cantidad, fecha, lote) VALUES (?, ?, ?, ?, ?, ?)",
                (codigo, nombre or "", tipo, cant or 0, fecha or "", lote),
            )


MIGRACIONES = [
    _migracion_1,
    # _migracion_2, ...  ← agregar acá los cambios futuros de esquema
]


def inicializar_db(db_path=None):
    """Crea la base si no existe y aplica las migraciones pendientes."""
    conn = _abrir(db_path)
    try:
        # Durante las migraciones se renombran/borran tablas: las FK se
        # desactivan y se verifican al final.
        conn.execute("PRAGMA foreign_keys = OFF")
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        for numero in range(version + 1, len(MIGRACIONES) + 1):
            conn.execute("BEGIN")
            try:
                MIGRACIONES[numero - 1](conn)
                conn.execute(f"PRAGMA user_version = {numero}")
                conn.commit()
            except Exception:
                conn.rollback()
                raise
        errores = conn.execute("PRAGMA foreign_key_check").fetchall()
        if errores:
            raise RuntimeError(f"La base tiene referencias rotas: {errores[:5]}")
    finally:
        conn.close()


# ----------------------------------------------------------------------------
# Respaldo / reinicio
# ----------------------------------------------------------------------------

def respaldar(db_path=None, carpeta=None):
    """Copia la base a la carpeta de respaldos y devuelve la ruta de la copia."""
    db_path = db_path or config.DB_PATH
    carpeta = carpeta or config.CARPETA_RESPALDOS
    os.makedirs(carpeta, exist_ok=True)
    destino = os.path.join(carpeta, f"farmacia_{datetime.now():%Y%m%d_%H%M%S}.db")
    origen = sqlite3.connect(db_path)
    copia = sqlite3.connect(destino)
    try:
        origen.backup(copia)
    finally:
        copia.close()
        origen.close()
    return destino


def reiniciar_db(db_path=None, carpeta_respaldo=None):
    """Hace un respaldo, borra TODO (incluido el historial) y vuelve a crear la base."""
    db_path = db_path or config.DB_PATH
    respaldo = respaldar(db_path, carpeta_respaldo)
    conn = _abrir(db_path)
    try:
        conn.execute("PRAGMA foreign_keys = OFF")
        for tabla in _tablas(conn) - {"sqlite_sequence"}:
            conn.execute(f"DROP TABLE IF EXISTS {tabla}")
        if "sqlite_sequence" in _tablas(conn):
            conn.execute("DELETE FROM sqlite_sequence")
        conn.execute("PRAGMA user_version = 0")
        conn.commit()
    finally:
        conn.close()
    inicializar_db(db_path)
    return respaldo
