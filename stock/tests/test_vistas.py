from datetime import timedelta
from io import BytesIO

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from openpyxl import load_workbook

from stock import permisos as P
from stock import servicios
from stock.models import Destino, Egreso, Ingreso, Insumo, Pedido

Usuario = get_user_model()


def crear_usuario(nombre, permisos=()):
    u = Usuario.objects.create_user(nombre, password="clave-segura-123", first_name=nombre.title())
    u.perfil.permisos = list(permisos)
    u.perfil.tutorial_visto = True
    u.perfil.save()
    return u


class PrimerUso(TestCase):
    def test_sin_usuarios_lleva_a_configuracion_inicial(self):
        r = self.client.get("/")
        self.assertRedirects(r, reverse("configuracion_inicial"))

    def test_crear_primer_administrador(self):
        r = self.client.post(reverse("configuracion_inicial"), {
            "first_name": "Lucía", "username": "admin", "password1": "farmacia-2026", "password2": "farmacia-2026"})
        self.assertRedirects(r, reverse("inicio"))
        u = Usuario.objects.get(username="admin")
        self.assertEqual(P.permisos_de(u), set(P.PERMISOS))
        # Ya no se puede volver a usar
        self.client.logout()
        self.assertRedirects(self.client.get(reverse("configuracion_inicial")), reverse("login"))


class Acceso(TestCase):
    def setUp(self):
        self.consulta = crear_usuario("consulta")

    def test_login_obligatorio(self):
        r = self.client.get(reverse("stock"))
        self.assertRedirects(r, f"{reverse('login')}?next=/stock/")

    def test_login(self):
        r = self.client.post(reverse("login"), {"username": "consulta", "password": "clave-segura-123"})
        self.assertRedirects(r, reverse("inicio"))

    def test_sin_permiso_no_registra(self):
        self.client.force_login(self.consulta)
        for nombre in ["ingreso_nuevo", "egreso_nuevo", "pedido_nuevo", "insumos", "destinos", "usuarios", "exportar"]:
            with self.subTest(nombre):
                r = self.client.get(reverse(nombre))
                self.assertRedirects(r, reverse("inicio"), fetch_redirect_response=False)
        insumo = Insumo.objects.first()
        r = self.client.post(reverse("ingreso_nuevo"), {"insumo": insumo.pk})
        self.assertFalse(Ingreso.objects.exists())

    def test_consulta_puede_ver_todo(self):
        self.client.force_login(self.consulta)
        for nombre in ["inicio", "stock", "ingresos", "egresos", "pedidos", "vencidos", "ayuda", "cuenta"]:
            with self.subTest(nombre):
                self.assertEqual(self.client.get(reverse(nombre)).status_code, 200)

    def test_menu_oculta_lo_que_no_puede(self):
        self.client.force_login(self.consulta)
        html = self.client.get(reverse("inicio")).content.decode()
        self.assertNotIn('id="rapido-ingreso"', html)
        self.assertNotIn(reverse("usuarios"), html)


class FlujoCompleto(TestCase):
    """Compras carga una nota, depósito la recibe y saca mercadería."""

    def setUp(self):
        self.compras = crear_usuario("compras", P.ROLES["compras"][1])
        self.deposito = crear_usuario("deposito", P.ROLES["deposito"][1])
        self.admin = crear_usuario("admin", P.ROLES["administrador"][1])
        self.adre = Insumo.objects.get(codigo="M-A02")
        self.vto = (timezone.localdate() + timedelta(days=400)).isoformat()

    def test_pedido_recepcion_y_egreso(self):
        self.client.force_login(self.compras)
        r = self.client.post(reverse("pedido_nuevo"), {
            "proveedor": "Droguería Sur", "numero_comprobante": "OC-77", "observaciones": "",
            "items-TOTAL_FORMS": "2", "items-INITIAL_FORMS": "0", "items-MIN_NUM_FORMS": "1", "items-MAX_NUM_FORMS": "1000",
            "items-0-insumo": self.adre.pk, "items-0-cantidad": "20",
            "items-1-insumo": "", "items-1-cantidad": "",
        })
        pedido = Pedido.objects.get()
        self.assertRedirects(r, reverse("pedido", args=[pedido.pk]))
        item = pedido.items.get()

        # Compras no puede recibir
        self.assertRedirects(self.client.get(f"{reverse('ingreso_nuevo')}?item={item.pk}"),
                             reverse("pedido", args=[pedido.pk]), fetch_redirect_response=False)

        self.client.force_login(self.deposito)
        r = self.client.get(f"{reverse('ingreso_nuevo')}?item={item.pk}")
        self.assertContains(r, "Recibir ADRENALINA")
        r = self.client.post(f"{reverse('ingreso_nuevo')}?item={item.pk}", {
            "marca": "Baxter", "numero_lote": "ab12", "fecha_vencimiento": self.vto,
            "cantidad_recibida": "20", "cantidad_no_conforme": "2", "consulta_anmat": "ok", "observaciones": "",
        })
        self.assertRedirects(r, reverse("pedido", args=[pedido.pk]))
        ingreso = Ingreso.objects.get()
        self.assertEqual((ingreso.usuario, ingreso.cantidad_ingresada, ingreso.numero_lote), (self.deposito, 18, "AB12"))
        pedido.refresh_from_db()
        self.assertEqual(pedido.estado, Pedido.COMPLETO)

        sala_b = Destino.objects.get(nombre="Sala B")
        r = self.client.post(reverse("egreso_nuevo"), {
            "insumo": self.adre.pk, "cantidad": "5", "destino": sala_b.pk, "lote": "", "observaciones": ""})
        self.assertRedirects(r, reverse("egresos"))
        self.assertEqual(servicios.stock_de(self.adre), 13)

        # Listados con filtros
        r = self.client.get(reverse("egresos"), {"destino": sala_b.pk})
        self.assertContains(r, "Sala B")
        r = self.client.get(reverse("ingresos"), {"rotura": "1"})
        self.assertContains(r, "AB12")
        r = self.client.get(reverse("stock"), {"q": "ab12"})
        self.assertContains(r, "ADRENALINA")
        self.assertEqual(r.context["pagina"].object_list[0].stock, 13)

    def test_ingreso_con_errores_muestra_mensajes(self):
        self.client.force_login(self.deposito)
        r = self.client.post(reverse("ingreso_nuevo"), {"insumo": self.adre.pk, "cantidad_recibida": "5"})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Revisá los campos marcados")
        r = self.client.post(reverse("ingreso_nuevo"), {
            "insumo": self.adre.pk, "marca": "X", "numero_lote": "L", "fecha_vencimiento": "2020-01-01",
            "cantidad_recibida": "5", "consulta_anmat": "ok"})
        self.assertContains(r, "está vencido")
        self.assertFalse(Ingreso.objects.exists())

    def test_egreso_sin_stock(self):
        self.client.force_login(self.deposito)
        r = self.client.post(reverse("egreso_nuevo"), {
            "insumo": self.adre.pk, "cantidad": "1", "destino": Destino.objects.first().pk})
        self.assertContains(r, "Stock insuficiente")
        self.assertFalse(Egreso.objects.exists())

    def test_api_lotes(self):
        servicios.registrar_ingreso(self.deposito, self.adre, "L1", "M", timezone.localdate() + timedelta(days=9), 4)
        self.client.force_login(self.deposito)
        datos = self.client.get(reverse("api_lotes", args=[self.adre.pk])).json()
        self.assertEqual(datos["stock"], 4)
        self.assertIn("L1", datos["lotes"][0]["texto"])

    def test_exportar_excel(self):
        servicios.registrar_ingreso(self.deposito, self.adre, "L1", "M", timezone.localdate() + timedelta(days=9), 4)
        servicios.registrar_egreso(self.deposito, self.adre, 1, Destino.objects.first())
        self.client.force_login(self.admin)
        r = self.client.get(reverse("exportar"))
        self.assertEqual(r.status_code, 200)
        wb = load_workbook(BytesIO(r.content))
        self.assertEqual(wb.sheetnames, ["Stock", "Stock por lote", "Entradas", "Salidas", "Pedidos", "Vencidos"])
        entrada = [c.value for c in wb["Entradas"][2]]
        self.assertEqual(entrada[2], "ADRENALINA")
        self.assertIsNotNone(entrada[0].hour)  # fecha y hora real, no texto
        self.assertEqual(wb["Salidas"]["E2"].value, "Sala A")

    def test_excel_no_ejecuta_formulas_cargadas_por_usuarios(self):
        servicios.registrar_ingreso(self.deposito, self.adre, "L1", "=HYPERLINK(\"x\")",
                                    timezone.localdate() + timedelta(days=9), 4, observaciones="=1+1")
        self.client.force_login(self.admin)
        ws = load_workbook(BytesIO(self.client.get(reverse("exportar")).content))["Entradas"]
        celdas = [c for c in ws[2] if isinstance(c.value, str) and c.value.startswith("=")]
        self.assertTrue(celdas)
        self.assertTrue(all(c.data_type == "s" for c in celdas))

    def test_todas_las_pantallas_cargan_con_datos(self):
        servicios.registrar_ingreso(self.deposito, self.adre, "L1", "M", timezone.localdate() + timedelta(days=3), 4)
        p = servicios.guardar_pedido(self.compras, "Prov", [(self.adre, 2)])
        self.client.force_login(self.admin)
        urls = [reverse(n) for n in ["inicio", "stock", "ingresos", "egresos", "pedidos", "vencidos", "insumos",
                                     "destinos", "usuarios", "usuario_nuevo", "ayuda", "cuenta", "pedido_nuevo",
                                     "ingreso_nuevo", "egreso_nuevo"]]
        urls += [reverse("insumo", args=[self.adre.pk]), reverse("pedido", args=[p.pk]),
                 reverse("pedido_editar", args=[p.pk]), reverse("insumo_editar", args=[self.adre.pk]),
                 reverse("usuario_editar", args=[self.deposito.pk])]
        for url in urls:
            with self.subTest(url):
                self.assertEqual(self.client.get(url).status_code, 200)


class GestionUsuarios(TestCase):
    def setUp(self):
        self.admin = crear_usuario("admin", P.ROLES["administrador"][1])
        self.client.force_login(self.admin)

    def test_crear_con_permisos_sueltos(self):
        r = self.client.post(reverse("usuario_nuevo"), {
            "username": "maria", "first_name": "María", "last_name": "", "is_active": "on",
            "password1": "deposito-2026", "password2": "deposito-2026",
            "rol": "personalizado", "permisos": [P.EGRESOS, P.EXPORTAR]})
        self.assertRedirects(r, reverse("usuarios"))
        maria = Usuario.objects.get(username="maria")
        self.assertEqual(P.permisos_de(maria), {P.EGRESOS, P.EXPORTAR})
        self.assertTrue(maria.check_password("deposito-2026"))

    def test_no_puede_desactivarse_ni_quitarse_usuarios(self):
        r = self.client.post(reverse("usuario_editar", args=[self.admin.pk]), {
            "username": "admin", "first_name": "Admin", "rol": "consulta", "permisos": []})
        self.assertEqual(r.status_code, 200)
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.is_active)
        self.assertIn(P.USUARIOS_GESTIONAR, P.permisos_de(self.admin))

    def test_contrasena_sin_requisitos(self):
        self.client.force_login(self.admin)
        self.client.post(reverse("usuario_nuevo"), {
            "username": "corto", "first_name": "C", "is_active": "on", "rol": "consulta", "permisos": [],
            "password1": "1", "password2": "1"})
        self.assertTrue(Usuario.objects.get(username="corto").check_password("1"))

    def test_no_puede_editar_superusuario(self):
        root = Usuario.objects.create_superuser("root", password="otra-clave-999")
        r = self.client.post(reverse("usuario_editar", args=[root.pk]), {
            "username": "root", "first_name": "R", "is_active": "on", "rol": "consulta", "permisos": [],
            "password1": "tomada-12345", "password2": "tomada-12345"})
        self.assertRedirects(r, reverse("usuarios"), fetch_redirect_response=False)
        root.refresh_from_db()
        self.assertTrue(root.check_password("otra-clave-999"))

    def test_usuario_inactivo_no_entra(self):
        u = crear_usuario("viejo")
        u.is_active = False
        u.save()
        self.client.logout()
        r = self.client.post(reverse("login"), {"username": "viejo", "password": "clave-segura-123"})
        self.assertEqual(r.status_code, 200)
