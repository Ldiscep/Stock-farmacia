"""Reglas de negocio. Las vistas solo llaman a estas funciones.

Toda operación que modifica stock corre dentro de una transacción: si algo
falla, no queda nada a medias. Los errores para el usuario se lanzan como
`StockError` con un mensaje listo para mostrar.
"""
from django.db import transaction
from django.db.models import F, Sum
from django.utils import timezone

from .models import (Destino, Egreso, EgresoDetalle, Ingreso, Insumo, Lote, Pedido,
                     PedidoItem, Vencido)


class StockError(Exception):
    pass


def _validar_cantidad(cantidad, campo="La cantidad", minimo=1):
    try:
        cantidad = int(cantidad)
    except (TypeError, ValueError):
        raise StockError(f"{campo} debe ser un número entero.") from None
    if cantidad < minimo:
        raise StockError(f"{campo} debe ser mayor a {minimo - 1}.")
    return cantidad


def _texto(valor):
    return " ".join(str(valor or "").split()).upper()


# ----------------------------------------------------------------------------
# Insumos
# ----------------------------------------------------------------------------

def generar_codigo():
    n = Insumo.objects.filter(codigo__startswith="AUTO-").count() + 1
    while Insumo.objects.filter(codigo=f"AUTO-{n:03d}").exists():
        n += 1
    return f"AUTO-{n:03d}"


def guardar_insumo(nombre, codigo="", insumo=None):
    """Crea (insumo=None) o modifica un insumo."""
    nombre, codigo = _texto(nombre), _texto(codigo)
    if not nombre:
        raise StockError("El nombre es obligatorio.")
    otros = Insumo.objects.exclude(pk=insumo.pk) if insumo else Insumo.objects.all()
    if otros.filter(nombre__iexact=nombre).exists():
        raise StockError(f"Ya existe un insumo llamado «{nombre}».")
    if not codigo:
        codigo = insumo.codigo if insumo else generar_codigo()
    if otros.filter(codigo__iexact=codigo).exists():
        raise StockError(f"El código «{codigo}» ya está en uso.")
    insumo = insumo or Insumo()
    insumo.nombre, insumo.codigo = nombre, codigo
    insumo.save()
    return insumo


# ----------------------------------------------------------------------------
# Ingresos
# ----------------------------------------------------------------------------

@transaction.atomic
def registrar_ingreso(usuario, insumo, numero_lote, marca, fecha_vencimiento,
                      cantidad_recibida, cantidad_no_conforme=0, consulta_anmat=Ingreso.ANMAT_OK,
                      observaciones="", pedido_item=None, hoy=None):
    """Registra la llegada de mercadería.

    Entra al stock lo recibido menos lo no conforme (rotura). Si la consulta
    ANMAT indica devolución, no entra nada al stock pero queda registrado.
    """
    hoy = hoy or timezone.localdate()
    numero_lote = _texto(numero_lote)
    marca = _texto(marca)
    if not insumo.activo:
        raise StockError(f"El insumo {insumo} está desactivado.")
    if not numero_lote:
        raise StockError("El número de lote es obligatorio.")
    if not marca:
        raise StockError("La marca es obligatoria.")
    if not fecha_vencimiento:
        raise StockError("La fecha de vencimiento es obligatoria.")
    if consulta_anmat not in dict(Ingreso.ANMAT_OPCIONES):
        raise StockError("Indicá el resultado de la consulta a ANMAT.")
    recibida = _validar_cantidad(cantidad_recibida, "La cantidad recibida")
    no_conforme = _validar_cantidad(cantidad_no_conforme or 0, "La cantidad no conforme", minimo=0)
    if no_conforme > recibida:
        raise StockError("La cantidad no conforme no puede superar la recibida.")
    devolucion = consulta_anmat == Ingreso.ANMAT_DEVOLUCION
    if fecha_vencimiento < hoy and not devolucion:
        raise StockError("El producto está vencido: no se puede ingresar al stock. "
                         "Si se devuelve, elegí «Devolución» en la consulta ANMAT.")
    if pedido_item is not None:
        if pedido_item.insumo_id != insumo.pk:
            raise StockError("El producto no coincide con el de la nota de pedido.")
        if pedido_item.pedido.estado == Pedido.CANCELADO:
            raise StockError("La nota de pedido está cancelada.")

    ingresada = 0 if devolucion else recibida - no_conforme
    lote = None
    if ingresada:
        lote, _ = Lote.objects.get_or_create(
            insumo=insumo, numero=numero_lote, marca=marca, fecha_vencimiento=fecha_vencimiento,
        )
        Lote.objects.filter(pk=lote.pk).update(cantidad=F("cantidad") + ingresada)
        lote.refresh_from_db()

    ingreso = Ingreso.objects.create(
        usuario=usuario, insumo=insumo, pedido_item=pedido_item, lote=lote,
        numero_lote=numero_lote, marca=marca, fecha_vencimiento=fecha_vencimiento,
        cantidad_recibida=recibida, cantidad_no_conforme=no_conforme, cantidad_ingresada=ingresada,
        consulta_anmat=consulta_anmat, observaciones=observaciones.strip(),
    )
    if pedido_item is not None:
        pedido_item.pedido.actualizar_estado()
    return ingreso


# ----------------------------------------------------------------------------
# Egresos
# ----------------------------------------------------------------------------

def stock_de(insumo):
    return Lote.objects.filter(insumo=insumo).aggregate(t=Sum("cantidad"))["t"] or 0


@transaction.atomic
def registrar_egreso(usuario, insumo, cantidad, destino, lote=None, observaciones=""):
    """Saca mercadería. Sin lote elegido, consume primero lo que vence antes."""
    cantidad = _validar_cantidad(cantidad)
    if destino is None or not destino.activo:
        raise StockError("Elegí un destino válido.")
    lotes = Lote.objects.filter(insumo=insumo, cantidad__gt=0)
    if lote is not None:
        if lote.insumo_id != insumo.pk:
            raise StockError("El lote no corresponde al insumo.")
        lotes = lotes.filter(pk=lote.pk)
    lotes = list(lotes.order_by(F("fecha_vencimiento").asc(nulls_last=True), "id"))

    disponible = sum(l.cantidad for l in lotes)
    if cantidad > disponible:
        donde = f"en el lote {lote.numero}" if lote else f"de {insumo}"
        raise StockError(f"Stock insuficiente {donde}. Disponible: {disponible}.")

    egreso = Egreso.objects.create(usuario=usuario, insumo=insumo, destino=destino,
                                   cantidad=cantidad, observaciones=observaciones.strip())
    restante = cantidad
    for l in lotes:
        tomar = min(l.cantidad, restante)
        Lote.objects.filter(pk=l.pk).update(cantidad=F("cantidad") - tomar)
        EgresoDetalle.objects.create(egreso=egreso, lote=l, cantidad=tomar)
        restante -= tomar
        if not restante:
            break
    return egreso


# ----------------------------------------------------------------------------
# Vencimientos
# ----------------------------------------------------------------------------

@transaction.atomic
def procesar_vencidos(hoy=None):
    """Saca del stock los lotes vencidos (vencimiento anterior a hoy).
    Los lotes recuperados a mano no se vuelven a procesar."""
    hoy = hoy or timezone.localdate()
    vencidos = []
    lotes = Lote.objects.filter(cantidad__gt=0, recuperado=False, fecha_vencimiento__lt=hoy)
    for lote in lotes.select_related("insumo"):
        vencidos.append(Vencido.objects.create(lote=lote, cantidad=lote.cantidad, detectado=hoy))
        lote.cantidad = 0
        lote.save(update_fields=["cantidad"])
    return vencidos


@transaction.atomic
def recuperar_vencido(usuario, vencido, motivo):
    motivo = (motivo or "").strip()
    if not motivo:
        raise StockError("Indicá el motivo de la recuperación.")
    vencido = Vencido.objects.select_related("lote").get(pk=vencido.pk)
    if vencido.recuperado:
        raise StockError("Este lote ya fue recuperado.")
    lote = vencido.lote
    lote.cantidad = F("cantidad") + vencido.cantidad
    lote.recuperado = True
    lote.save(update_fields=["cantidad", "recuperado"])
    vencido.recuperado_por = usuario
    vencido.recuperado_en = timezone.now()
    vencido.motivo_recuperacion = motivo
    vencido.save()
    return vencido


# ----------------------------------------------------------------------------
# Notas de pedido
# ----------------------------------------------------------------------------

def _validar_items(items):
    """items: [(insumo, cantidad)]. Une repetidos."""
    unidos = {}
    for insumo, cantidad in items:
        if insumo is None:
            continue
        cantidad = _validar_cantidad(cantidad, f"La cantidad de {insumo}")
        unidos[insumo] = unidos.get(insumo, 0) + cantidad
    if not unidos:
        raise StockError("La nota de pedido tiene que tener al menos un producto.")
    return unidos


@transaction.atomic
def guardar_pedido(usuario, proveedor, items, numero_comprobante="", observaciones="", pedido=None):
    """Crea o edita una nota de pedido. Solo se edita mientras no se recibió nada."""
    proveedor = " ".join((proveedor or "").split())
    if not proveedor:
        raise StockError("Indicá el proveedor.")
    unidos = _validar_items(items)
    if pedido is None:
        pedido = Pedido(creado_por=usuario)
    elif not pedido.editable:
        raise StockError("Esta nota de pedido ya tiene productos recibidos o está cerrada: no se puede editar.")
    pedido.proveedor = proveedor
    pedido.numero_comprobante = numero_comprobante.strip()
    pedido.observaciones = observaciones.strip()
    pedido.save()
    pedido.items.all().delete()
    PedidoItem.objects.bulk_create(
        PedidoItem(pedido=pedido, insumo=i, cantidad_pedida=c) for i, c in unidos.items()
    )
    return pedido


@transaction.atomic
def cancelar_pedido(usuario, pedido):
    if pedido.estado in (Pedido.COMPLETO, Pedido.CANCELADO):
        raise StockError("La nota de pedido ya está cerrada.")
    pedido.estado = Pedido.CANCELADO
    pedido.cancelado_por = usuario
    pedido.cancelado_en = timezone.now()
    pedido.save()


@transaction.atomic
def cerrar_item(usuario, item):
    """Da un producto del pedido por completo aunque haya llegado menos."""
    if item.pedido.estado == Pedido.CANCELADO:
        raise StockError("La nota de pedido está cancelada.")
    if item.completo:
        raise StockError("Ese producto ya está completo.")
    item.cerrado_manual = True
    item.cerrado_por = usuario
    item.save()
    item.pedido.actualizar_estado()


# ----------------------------------------------------------------------------
# Destinos
# ----------------------------------------------------------------------------

def guardar_destino(nombre, destino=None):
    nombre = " ".join((nombre or "").split())
    if not nombre:
        raise StockError("El nombre del destino es obligatorio.")
    otros = Destino.objects.exclude(pk=destino.pk) if destino else Destino.objects.all()
    if otros.filter(nombre__iexact=nombre).exists():
        raise StockError(f"Ya existe el destino «{nombre}».")
    destino = destino or Destino(orden=(Destino.objects.count() + 1) * 10)
    destino.nombre = nombre
    destino.save()
    return destino
