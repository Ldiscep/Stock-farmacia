"""Modelo de datos.

Stock: la cantidad disponible de un insumo es la suma de sus Lotes.
Cada Lote agrupa lo ingresado con el mismo número de lote, marca y vencimiento.
Las entradas (Ingreso) y salidas (Egreso) son el registro de lo que pasó,
con fecha, hora y usuario.
"""
from datetime import timedelta

from django.conf import settings
from django.db import models
from django.db.models import Q, Sum
from django.db.models.functions import Coalesce
from django.utils import timezone

from . import permisos as P

Usuario = settings.AUTH_USER_MODEL


class Perfil(models.Model):
    usuario = models.OneToOneField(Usuario, on_delete=models.CASCADE, related_name="perfil")
    rol = models.CharField(max_length=20, choices=P.ROLES_CHOICES, default="consulta")
    permisos = models.JSONField(default=list, blank=True)
    tutorial_visto = models.BooleanField(default=False)

    def __str__(self):
        return f"Perfil de {self.usuario}"


class InsumoQuerySet(models.QuerySet):
    def con_stock(self):
        return self.annotate(
            stock=Coalesce(Sum("lotes__cantidad"), 0),
        )


class Insumo(models.Model):
    codigo = models.CharField("código", max_length=30, unique=True)
    nombre = models.CharField(max_length=120, unique=True)
    activo = models.BooleanField(default=True)
    creado = models.DateTimeField(auto_now_add=True)

    objects = InsumoQuerySet.as_manager()

    class Meta:
        ordering = ["nombre"]

    def __str__(self):
        return self.nombre

    def save(self, *args, **kwargs):
        self.nombre = " ".join(self.nombre.split()).upper()
        self.codigo = self.codigo.strip().upper()
        super().save(*args, **kwargs)

    @property
    def stock_actual(self):
        if hasattr(self, "stock"):
            return self.stock
        return self.lotes.aggregate(t=Sum("cantidad"))["t"] or 0


class Destino(models.Model):
    """Lugar adonde va la mercadería que egresa (Sala A, Depósito PA, …)."""
    nombre = models.CharField(max_length=60, unique=True)
    activo = models.BooleanField(default=True)
    orden = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["orden", "nombre"]

    def __str__(self):
        return self.nombre


class Lote(models.Model):
    insumo = models.ForeignKey(Insumo, on_delete=models.PROTECT, related_name="lotes")
    numero = models.CharField("lote", max_length=60)
    marca = models.CharField(max_length=80)
    # Nulo solo en datos importados del programa anterior
    fecha_vencimiento = models.DateField("vencimiento", null=True, blank=True)
    cantidad = models.PositiveIntegerField(default=0)
    recuperado = models.BooleanField(default=False, help_text="Vencido devuelto al stock a mano: no se vuelve a vencer.")

    class Meta:
        ordering = ["fecha_vencimiento", "numero"]
        constraints = [
            models.UniqueConstraint(fields=["insumo", "numero", "marca", "fecha_vencimiento"], name="lote_unico"),
        ]

    def __str__(self):
        return f"{self.insumo} · lote {self.numero}"

    def dias_para_vencer(self, hoy=None):
        if not self.fecha_vencimiento:
            return None
        return (self.fecha_vencimiento - (hoy or timezone.localdate())).days


class Pedido(models.Model):
    """Nota de pedido: lo que se compró y se espera recibir."""
    PENDIENTE, PARCIAL, COMPLETO, CANCELADO = "pendiente", "parcial", "completo", "cancelado"
    ESTADOS = [(PENDIENTE, "Pendiente"), (PARCIAL, "Recibido parcial"),
               (COMPLETO, "Completo"), (CANCELADO, "Cancelado")]

    fecha = models.DateTimeField(default=timezone.now)
    proveedor = models.CharField(max_length=120)
    numero_comprobante = models.CharField("N° de comprobante / orden", max_length=60, blank=True)
    observaciones = models.TextField(blank=True)
    creado_por = models.ForeignKey(Usuario, on_delete=models.PROTECT, related_name="pedidos_creados")
    estado = models.CharField(max_length=12, choices=ESTADOS, default=PENDIENTE)
    cancelado_por = models.ForeignKey(Usuario, on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    cancelado_en = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-fecha"]

    def __str__(self):
        return f"Pedido N° {self.pk}"

    def actualizar_estado(self):
        if self.estado == self.CANCELADO:
            return
        items = list(self.items.all())
        if items and all(i.completo for i in items):
            self.estado = self.COMPLETO
        elif any(i.cantidad_recibida for i in items):
            self.estado = self.PARCIAL
        else:
            self.estado = self.PENDIENTE
        self.save(update_fields=["estado"])

    @property
    def editable(self):
        return self.estado == self.PENDIENTE


class PedidoItem(models.Model):
    pedido = models.ForeignKey(Pedido, on_delete=models.CASCADE, related_name="items")
    insumo = models.ForeignKey(Insumo, on_delete=models.PROTECT, related_name="items_pedido")
    cantidad_pedida = models.PositiveIntegerField()
    cerrado_manual = models.BooleanField(default=False, help_text="Se dio por completo aunque llegó menos.")
    cerrado_por = models.ForeignKey(Usuario, on_delete=models.PROTECT, null=True, blank=True, related_name="+")

    class Meta:
        ordering = ["insumo__nombre"]

    @property
    def cantidad_recibida(self):
        if hasattr(self, "_recibida"):
            return self._recibida
        return self.ingresos.aggregate(t=Sum("cantidad_recibida"))["t"] or 0

    @property
    def pendiente(self):
        return max(self.cantidad_pedida - self.cantidad_recibida, 0)

    @property
    def completo(self):
        return self.cerrado_manual or self.cantidad_recibida >= self.cantidad_pedida


class Ingreso(models.Model):
    """Entrada de mercadería (con o sin nota de pedido)."""
    ANMAT_OK, ANMAT_DEVOLUCION = "ok", "devolucion"
    ANMAT_OPCIONES = [(ANMAT_OK, "Producto OK"), (ANMAT_DEVOLUCION, "Devolución")]

    fecha_hora = models.DateTimeField(default=timezone.now)
    usuario = models.ForeignKey(Usuario, on_delete=models.PROTECT, null=True, related_name="ingresos")
    insumo = models.ForeignKey(Insumo, on_delete=models.PROTECT, related_name="ingresos")
    pedido_item = models.ForeignKey(PedidoItem, on_delete=models.PROTECT, null=True, blank=True, related_name="ingresos")
    lote = models.ForeignKey(Lote, on_delete=models.PROTECT, null=True, blank=True, related_name="ingresos")
    numero_lote = models.CharField("lote", max_length=60)
    marca = models.CharField(max_length=80)
    fecha_vencimiento = models.DateField("vencimiento", null=True)
    cantidad_recibida = models.PositiveIntegerField()
    cantidad_no_conforme = models.PositiveIntegerField("no conforme (rotura)", default=0)
    cantidad_ingresada = models.PositiveIntegerField(help_text="Lo que efectivamente entró al stock.")
    consulta_anmat = models.CharField("consulta ANMAT", max_length=12, choices=ANMAT_OPCIONES)
    observaciones = models.TextField(blank=True)
    importado = models.BooleanField(default=False)

    class Meta:
        ordering = ["-fecha_hora", "-id"]


class Egreso(models.Model):
    """Salida de mercadería hacia un destino."""
    fecha_hora = models.DateTimeField(default=timezone.now)
    usuario = models.ForeignKey(Usuario, on_delete=models.PROTECT, null=True, related_name="egresos")
    insumo = models.ForeignKey(Insumo, on_delete=models.PROTECT, related_name="egresos")
    destino = models.ForeignKey(Destino, on_delete=models.PROTECT, null=True, related_name="egresos")
    cantidad = models.PositiveIntegerField()
    observaciones = models.TextField(blank=True)
    importado = models.BooleanField(default=False)

    class Meta:
        ordering = ["-fecha_hora", "-id"]


class EgresoDetalle(models.Model):
    """De qué lote salió cada parte de un egreso."""
    egreso = models.ForeignKey(Egreso, on_delete=models.CASCADE, related_name="detalles")
    lote = models.ForeignKey(Lote, on_delete=models.PROTECT, related_name="egresos")
    cantidad = models.PositiveIntegerField()


class Vencido(models.Model):
    lote = models.ForeignKey(Lote, on_delete=models.PROTECT, related_name="vencimientos")
    cantidad = models.PositiveIntegerField()
    detectado = models.DateField(default=timezone.localdate)
    recuperado_por = models.ForeignKey(Usuario, on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    recuperado_en = models.DateTimeField(null=True, blank=True)
    motivo_recuperacion = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["-detectado", "-id"]

    @property
    def recuperado(self):
        return self.recuperado_en is not None


class TareaDiaria(models.Model):
    """Registra la última vez que corrieron las tareas automáticas (vencidos, respaldo)."""
    nombre = models.CharField(max_length=40, unique=True)
    ultima_ejecucion = models.DateField()


def lotes_disponibles(insumo):
    return Lote.objects.filter(insumo=insumo, cantidad__gt=0)


def vencen_pronto(dias, hoy=None):
    hoy = hoy or timezone.localdate()
    return Lote.objects.filter(
        cantidad__gt=0, fecha_vencimiento__isnull=False,
        fecha_vencimiento__lte=hoy + timedelta(days=dias),
    ).filter(Q(fecha_vencimiento__gte=hoy) | Q(recuperado=True)).select_related("insumo")
