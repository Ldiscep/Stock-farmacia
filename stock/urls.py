from django.contrib.auth import views as auth_views
from django.urls import path

from .views import gestion, general, inventario, movimientos, pedidos

urlpatterns = [
    path("ingresar/", auth_views.LoginView.as_view(template_name="stock/login.html",
                                                   redirect_authenticated_user=True), name="login"),
    path("salir/", auth_views.LogoutView.as_view(), name="logout"),
    path("configuracion-inicial/", general.configuracion_inicial, name="configuracion_inicial"),

    path("", general.inicio, name="inicio"),
    path("buscar/", general.buscar, name="buscar"),
    path("ayuda/", general.ayuda, name="ayuda"),
    path("ayuda/tutorial-visto/", general.tutorial_visto, name="tutorial_visto"),
    path("mi-cuenta/", general.cuenta, name="cuenta"),
    path("exportar/", general.exportar, name="exportar"),

    path("stock/", inventario.stock, name="stock"),
    path("stock/<int:pk>/", inventario.insumo, name="insumo"),
    path("vencidos/", inventario.vencidos, name="vencidos"),
    path("vencidos/<int:pk>/recuperar/", inventario.vencido_recuperar, name="vencido_recuperar"),

    path("entradas/", movimientos.ingresos, name="ingresos"),
    path("entradas/nueva/", movimientos.ingreso_nuevo, name="ingreso_nuevo"),
    path("salidas/", movimientos.egresos, name="egresos"),
    path("salidas/nueva/", movimientos.egreso_nuevo, name="egreso_nuevo"),
    path("api/insumos/<int:pk>/lotes/", movimientos.api_lotes, name="api_lotes"),

    path("pedidos/", pedidos.pedidos, name="pedidos"),
    path("pedidos/nuevo/", pedidos.pedido_nuevo, name="pedido_nuevo"),
    path("pedidos/<int:pk>/", pedidos.pedido, name="pedido"),
    path("pedidos/<int:pk>/editar/", pedidos.pedido_editar, name="pedido_editar"),
    path("pedidos/<int:pk>/cancelar/", pedidos.pedido_cancelar, name="pedido_cancelar"),
    path("pedidos/items/<int:pk>/cerrar/", pedidos.pedido_item_cerrar, name="pedido_item_cerrar"),

    path("gestion/insumos/", gestion.insumos, name="insumos"),
    path("gestion/insumos/<int:pk>/", gestion.insumo_editar, name="insumo_editar"),
    path("gestion/insumos/<int:pk>/activar/", gestion.insumo_activar, name="insumo_activar"),
    path("gestion/destinos/", gestion.destinos, name="destinos"),
    path("gestion/destinos/<int:pk>/", gestion.destino_editar, name="destino_editar"),
    path("gestion/usuarios/", gestion.usuarios, name="usuarios"),
    path("gestion/usuarios/nuevo/", gestion.usuario_nuevo, name="usuario_nuevo"),
    path("gestion/usuarios/<int:pk>/", gestion.usuario_editar, name="usuario_editar"),
]
