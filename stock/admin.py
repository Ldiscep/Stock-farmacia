"""Panel de administración avanzada (/admin/), solo para superusuarios.
El uso diario se hace desde la app; esto queda para correcciones puntuales."""
from django.contrib import admin

from .models import Destino, Egreso, Ingreso, Insumo, Lote, Pedido, PedidoItem, Perfil, Vencido


@admin.register(Insumo)
class InsumoAdmin(admin.ModelAdmin):
    list_display = ("codigo", "nombre", "activo")
    search_fields = ("codigo", "nombre")


@admin.register(Lote)
class LoteAdmin(admin.ModelAdmin):
    list_display = ("insumo", "numero", "marca", "fecha_vencimiento", "cantidad", "recuperado")
    search_fields = ("insumo__nombre", "numero", "marca")


@admin.register(Ingreso)
class IngresoAdmin(admin.ModelAdmin):
    list_display = ("fecha_hora", "insumo", "numero_lote", "cantidad_recibida", "cantidad_ingresada", "usuario")
    list_filter = ("consulta_anmat",)


@admin.register(Egreso)
class EgresoAdmin(admin.ModelAdmin):
    list_display = ("fecha_hora", "insumo", "cantidad", "destino", "usuario")


class PedidoItemInline(admin.TabularInline):
    model = PedidoItem
    extra = 0


@admin.register(Pedido)
class PedidoAdmin(admin.ModelAdmin):
    list_display = ("id", "fecha", "proveedor", "estado", "creado_por")
    inlines = [PedidoItemInline]


admin.site.register([Destino, Vencido, Perfil])
