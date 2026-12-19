"""Reglas de negocio del stock.

Ninguna función de este módulo toca la interfaz: reciben una conexión
(`db.conectar()`), validan, modifican la base y devuelven datos.
Los errores esperables se informan con `StockError` y la interfaz
los muestra al usuario. Esto permite testearlas (ver tests/) y
reutilizarlas desde nuevas pantallas, reportes, etc.
"""
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from . import config

# Valores especiales para elegir lote en un egreso
CUALQUIER_LOTE = None   # descontar de los que vencen primero
SIN_LOTE = ""           # descontar solo de lo cargado sin número de lote


class StockError(Exception):
    """Error de validación que se le muestra al usuario tal cual."""


@dataclass
class Droga:
    codigo: str
    nombre: str
    stock: int


@dataclass
class Lote:
    codigo: str
    nombre: str
    lote: str | None
    fecha_vencimiento: str | None
    cantidad: int
    recuperado: bool


@dataclass
class Vencido:
    id: int
    codigo: str
    nombre: str
    lote: str | None
    fecha_vencimiento: str | None
    cantidad: int
    fecha_detectado: str
    recuperado: bool


@dataclass
class Movimiento:
    fecha: str
    codigo: str | None
    nombre: str
    tipo: str
    cantidad: int
    lote: str | None


# ----------------------------------------------------------------------------
# Utilidades de fechas
# ----------------------------------------------------------------------------

def hoy():
    return date.today()


def fecha_ui_a_db(texto):
    """'31/12/2026' -> '2026-12-31'. Vacío -> None. Inválida -> StockError."""
    texto = (texto or "").strip()
    if not texto:
        return None
    try:
        return datetime.strptime(texto, config.FORMATO_FECHA_UI).strftime(config.FORMATO_FECHA_DB)
    except ValueError:
        raise StockError(f"Fecha inválida: '{texto}'. Usá el formato dd/mm/aaaa.") from None


def fecha_db_a_ui(texto):
    if not texto:
        return ""
    try:
        return datetime.strptime(texto, config.FORMATO_FECHA_DB).strftime(config.FORMATO_FECHA_UI)
    except ValueError:
        return texto


def estado_vencimiento(fecha_db, referencia=None):
    """'vencido', 'cercano' o 'normal'. Vence el día indicado: ese día todavía es válido."""
    if not fecha_db:
        return "normal"
    referencia = referencia or hoy()
    try:
        vto = datetime.strptime(fecha_db, config.FORMATO_FECHA_DB).date()
    except ValueError:
        return "normal"
    dias = (vto - referencia).days
    if dias < 0:
        return "vencido"
    if dias <= config.DIAS_AVISO_VENCIMIENTO:
        return "cercano"
    return "normal"


def _validar_cantidad(cantidad):
    try:
        cantidad = int(str(cantidad).strip())
    except (TypeError, ValueError):
        raise StockError("La cantidad debe ser un número entero.") from None
    if cantidad <= 0:
        raise StockError("La cantidad debe ser mayor a cero.")
    return cantidad


def _normalizar_lote(lote):
    lote = (lote or "").strip()
    return lote or None


def _registrar_movimiento(conn, codigo, tipo, cantidad, lote=None, fecha=None):
    nombre = conn.execute("SELECT nombre FROM drogas WHERE codigo = ?", (codigo,)).fetchone()[0]
    conn.execute(
        "INSERT INTO movimientos (codigo, nombre, tipo, cantidad, fecha, lote) VALUES (?, ?, ?, ?, ?, ?)",
        (codigo, nombre, tipo, cantidad, (fecha or hoy()).isoformat(), lote),
    )


# ----------------------------------------------------------------------------
# Insumos (drogas)
# ----------------------------------------------------------------------------

_SQL_DROGAS = """
    SELECT d.codigo, d.nombre, COALESCE(SUM(l.cantidad), 0) AS stock
    FROM drogas d LEFT JOIN lotes l ON l.codigo = d.codigo
"""


def listar_drogas(conn, filtro="", orden="nombre"):
    """Drogas con su stock. `filtro` busca en nombre o código."""
    sql = _SQL_DROGAS
    params = []
    if filtro.strip():
        sql += " WHERE d.nombre LIKE ? OR d.codigo LIKE ?"
        params = [f"%{filtro.strip()}%"] * 2
    sql += " GROUP BY d.codigo"
    sql += " ORDER BY stock DESC, d.nombre" if orden == "stock" else " ORDER BY d.nombre"
    return [Droga(*r) for r in conn.execute(sql, params)]


def obtener_droga(conn, codigo):
    fila = conn.execute(_SQL_DROGAS + " WHERE d.codigo = ? GROUP BY d.codigo", (codigo,)).fetchone()
    if not fila:
        raise StockError(f"No existe el insumo con código '{codigo}'.")
    return Droga(*fila)


def _nombre_en_uso(conn, nombre, excepto_codigo=None):
    fila = conn.execute("SELECT codigo FROM drogas WHERE nombre = ? COLLATE NOCASE", (nombre,)).fetchone()
    return fila is not None and fila[0] != excepto_codigo


def _generar_codigo(conn):
    n = conn.execute("SELECT COUNT(*) FROM drogas WHERE codigo LIKE 'AUTO-%'").fetchone()[0] + 1
    while conn.execute("SELECT 1 FROM drogas WHERE codigo = ?", (f"AUTO-{n:03d}",)).fetchone():
        n += 1
    return f"AUTO-{n:03d}"


def agregar_insumo(conn, nombre, codigo=""):
    """Da de alta un insumo y devuelve su código."""
    nombre = (nombre or "").strip().upper()
    codigo = (codigo or "").strip().upper()
    if not nombre:
        raise StockError("Debe ingresar un nombre de insumo.")
    if _nombre_en_uso(conn, nombre):
        raise StockError(f"Ya existe un insumo llamado '{nombre}'.")
    if codigo:
        if conn.execute("SELECT 1 FROM drogas WHERE codigo = ?", (codigo,)).fetchone():
            raise StockError(f"El código '{codigo}' ya existe.")
    else:
        codigo = _generar_codigo(conn)
    conn.execute("INSERT INTO drogas (codigo, nombre) VALUES (?, ?)", (codigo, nombre))
    return codigo


def renombrar_insumo(conn, codigo, nuevo_nombre):
    nuevo_nombre = (nuevo_nombre or "").strip().upper()
    if not nuevo_nombre:
        raise StockError("Ingresá un nuevo nombre.")
    obtener_droga(conn, codigo)
    if _nombre_en_uso(conn, nuevo_nombre, excepto_codigo=codigo):
        raise StockError(f"Ya existe un insumo llamado '{nuevo_nombre}'.")
    # Lotes y vencidos se vinculan por código: no hay nada más que actualizar.
    # El historial conserva el nombre que tenía en cada movimiento.
    conn.execute("UPDATE drogas SET nombre = ? WHERE codigo = ?", (nuevo_nombre, codigo))


def eliminar_insumo(conn, codigo):
    """Borra el insumo con sus lotes y vencidos. El historial se conserva."""
    obtener_droga(conn, codigo)
    conn.execute("DELETE FROM drogas WHERE codigo = ?", (codigo,))  # ON DELETE CASCADE


# ----------------------------------------------------------------------------
# Lotes / existencias
# ----------------------------------------------------------------------------

_ORDEN_FIFO = "ORDER BY l.fecha_vencimiento IS NULL, l.fecha_vencimiento, l.id"


def listar_lotes(conn, codigo=None, filtro=""):
    """Existencias agrupadas por droga + lote + vencimiento, primero lo que vence antes."""
    sql = """
        SELECT d.codigo, d.nombre, l.lote, l.fecha_vencimiento, SUM(l.cantidad), MAX(l.recuperado)
        FROM lotes l JOIN drogas d ON d.codigo = l.codigo
        WHERE 1 = 1
    """
    params = []
    if codigo is not None:
        sql += " AND d.codigo = ?"
        params.append(codigo)
    if filtro.strip():
        sql += " AND (d.nombre LIKE ? OR d.codigo LIKE ?)"
        params += [f"%{filtro.strip()}%"] * 2
    sql += " GROUP BY d.codigo, l.lote, l.fecha_vencimiento"
    sql += " ORDER BY d.nombre, l.fecha_vencimiento IS NULL, l.fecha_vencimiento, l.lote"
    return [Lote(c, n, lt, f, q, bool(r)) for c, n, lt, f, q, r in conn.execute(sql, params)]


def stock_por_numero_de_lote(conn, codigo):
    """[(lote, cantidad)] para elegir en un egreso. lote None = 'sin lote'."""
    return conn.execute(
        """SELECT lote, SUM(cantidad) FROM lotes WHERE codigo = ?
           GROUP BY lote ORDER BY MIN(COALESCE(fecha_vencimiento, '9999')), lote""",
        (codigo,),
    ).fetchall()


def proximo_vencimiento(conn, codigo):
    """(fecha_db, cantidad) del vencimiento más cercano, o (None, 0)."""
    fila = conn.execute(
        """SELECT fecha_vencimiento, SUM(cantidad) FROM lotes
           WHERE codigo = ? AND fecha_vencimiento IS NOT NULL
           GROUP BY fecha_vencimiento ORDER BY fecha_vencimiento LIMIT 1""",
        (codigo,),
    ).fetchone()
    return fila if fila else (None, 0)


# ----------------------------------------------------------------------------
# Operaciones
# ----------------------------------------------------------------------------

def registrar_ingreso(conn, codigo, cantidad, lote=None, fecha_vencimiento=None):
    """Suma existencias. `fecha_vencimiento` en formato de base (YYYY-MM-DD) o None.
    Devuelve el stock resultante."""
    obtener_droga(conn, codigo)
    cantidad = _validar_cantidad(cantidad)
    lote = _normalizar_lote(lote)
    conn.execute(
        "INSERT INTO lotes (codigo, lote, fecha_vencimiento, cantidad) VALUES (?, ?, ?, ?)",
        (codigo, lote, fecha_vencimiento, cantidad),
    )
    _registrar_movimiento(conn, codigo, "ingreso", cantidad, lote)
    return obtener_droga(conn, codigo).stock


def registrar_egreso(conn, codigo, cantidad, lote=CUALQUIER_LOTE):
    """Descuenta existencias, consumiendo primero lo que vence antes (FIFO).

    lote = CUALQUIER_LOTE  -> de cualquier lote
    lote = SIN_LOTE        -> solo de lo cargado sin número de lote
    lote = "ABC123"        -> solo de ese lote
    Devuelve el stock resultante.
    """
    droga = obtener_droga(conn, codigo)
    cantidad = _validar_cantidad(cantidad)

    sql = f"SELECT l.id, l.cantidad, l.lote FROM lotes l WHERE l.codigo = ?"
    params = [codigo]
    if lote == SIN_LOTE:
        sql += " AND l.lote IS NULL"
    elif lote is not CUALQUIER_LOTE:
        sql += " AND l.lote = ?"
        params.append(lote)
    filas = conn.execute(f"{sql} {_ORDEN_FIFO}", params).fetchall()

    disponible = sum(f[1] for f in filas)
    if cantidad > disponible:
        if lote is CUALQUIER_LOTE:
            raise StockError(f"Stock insuficiente de {droga.nombre}. Disponible: {disponible}.")
        etiqueta = "sin lote" if lote == SIN_LOTE else f"del lote {lote}"
        raise StockError(f"Stock insuficiente {etiqueta}. Disponible: {disponible}.")

    restante = cantidad
    consumido_por_lote = {}
    for id_, cant, lote_fila in filas:
        tomar = min(cant, restante)
        if tomar == cant:
            conn.execute("DELETE FROM lotes WHERE id = ?", (id_,))
        else:
            conn.execute("UPDATE lotes SET cantidad = cantidad - ? WHERE id = ?", (tomar, id_))
        consumido_por_lote[lote_fila] = consumido_por_lote.get(lote_fila, 0) + tomar
        restante -= tomar
        if restante == 0:
            break

    # Un movimiento por cada lote afectado, para que el historial sea trazable
    for lote_fila, cant in consumido_por_lote.items():
        _registrar_movimiento(conn, codigo, "egreso", cant, lote_fila)
    return droga.stock - cantidad


def procesar_vencidos(conn, referencia=None):
    """Saca del stock los lotes vencidos y los pasa a la tabla `vencidos`.
    Los lotes recuperados a mano no se vuelven a procesar.
    Devuelve la lista de Vencido detectados ahora."""
    referencia = referencia or hoy()
    filas = conn.execute(
        """SELECT id, codigo, lote, fecha_vencimiento, cantidad FROM lotes
           WHERE fecha_vencimiento IS NOT NULL AND fecha_vencimiento < ? AND recuperado = 0""",
        (referencia.isoformat(),),
    ).fetchall()
    nuevos = []
    for id_, codigo, lote, vto, cantidad in filas:
        cur = conn.execute(
            """INSERT INTO vencidos (codigo, lote, fecha_vencimiento, cantidad, fecha_detectado)
               VALUES (?, ?, ?, ?, ?)""",
            (codigo, lote, vto, cantidad, referencia.isoformat()),
        )
        conn.execute("DELETE FROM lotes WHERE id = ?", (id_,))
        _registrar_movimiento(conn, codigo, "vencido", cantidad, lote, fecha=referencia)
        nombre = conn.execute("SELECT nombre FROM drogas WHERE codigo = ?", (codigo,)).fetchone()[0]
        nuevos.append(Vencido(cur.lastrowid, codigo, nombre, lote, vto, cantidad, referencia.isoformat(), False))
    return nuevos


def listar_vencidos(conn):
    filas = conn.execute(
        """SELECT v.id, v.codigo, d.nombre, v.lote, v.fecha_vencimiento, v.cantidad,
                  v.fecha_detectado, v.recuperado
           FROM vencidos v JOIN drogas d ON d.codigo = v.codigo
           ORDER BY v.fecha_detectado DESC, v.id DESC"""
    ).fetchall()
    return [Vencido(*f[:7], bool(f[7])) for f in filas]


def recuperar_vencido(conn, id_vencido):
    """Vuelve a poner en stock un lote vencido (p. ej. si se cargó mal la fecha)."""
    fila = conn.execute(
        "SELECT codigo, lote, fecha_vencimiento, cantidad, recuperado FROM vencidos WHERE id = ?",
        (id_vencido,),
    ).fetchone()
    if not fila:
        raise StockError("El registro de vencido no existe.")
    codigo, lote, vto, cantidad, recuperado = fila
    if recuperado:
        raise StockError("Este lote ya fue recuperado.")
    conn.execute(
        "INSERT INTO lotes (codigo, lote, fecha_vencimiento, cantidad, recuperado) VALUES (?, ?, ?, ?, 1)",
        (codigo, lote, vto, cantidad),
    )
    conn.execute("UPDATE vencidos SET recuperado = 1 WHERE id = ?", (id_vencido,))
    _registrar_movimiento(conn, codigo, "recuperado", cantidad, lote)


# ----------------------------------------------------------------------------
# Consultas / reportes
# ----------------------------------------------------------------------------

def historial(conn, filtro="", tipo=None, desde=None, hasta=None):
    sql = "SELECT fecha, codigo, nombre, tipo, cantidad, lote FROM movimientos WHERE 1 = 1"
    params = []
    if filtro.strip():
        sql += " AND (nombre LIKE ? OR codigo LIKE ?)"
        params += [f"%{filtro.strip()}%"] * 2
    if tipo:
        sql += " AND tipo = ?"
        params.append(tipo)
    if desde:
        sql += " AND fecha >= ?"
        params.append(desde)
    if hasta:
        sql += " AND fecha <= ?"
        params.append(hasta)
    sql += " ORDER BY fecha DESC, id DESC"
    return [Movimiento(*f) for f in conn.execute(sql, params)]


def resumen_uso(conn, filtro="", dias=30, referencia=None):
    """[(codigo, nombre, total_egresado, egresado_ultimos_N_dias)] de las drogas actuales."""
    referencia = referencia or hoy()
    limite = (referencia - timedelta(days=dias)).isoformat()
    sql = """
        SELECT d.codigo, d.nombre,
               COALESCE(SUM(CASE WHEN m.tipo = 'egreso' THEN m.cantidad END), 0),
               COALESCE(SUM(CASE WHEN m.tipo = 'egreso' AND m.fecha >= ? THEN m.cantidad END), 0)
        FROM drogas d LEFT JOIN movimientos m ON m.codigo = d.codigo
    """
    params = [limite]
    if filtro.strip():
        sql += " WHERE d.nombre LIKE ? OR d.codigo LIKE ?"
        params += [f"%{filtro.strip()}%"] * 2
    sql += " GROUP BY d.codigo ORDER BY d.nombre"
    return conn.execute(sql, params).fetchall()
