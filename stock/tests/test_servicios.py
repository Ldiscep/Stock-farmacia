from datetime import date, timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase

from stock import servicios
from stock.models import Destino, Ingreso, Insumo, Lote, Pedido, Vencido
from stock.servicios import StockError

HOY = date(2026, 12, 18)
AYER = HOY - timedelta(days=1)
MANANA = HOY + timedelta(days=1)
EN_UN_MES = HOY + timedelta(days=30)
EN_UN_ANIO = HOY + timedelta(days=365)


class Base(TestCase):
    def setUp(self):
        self.u = get_user_model().objects.create_user("ana", password="x")
        self.adre = Insumo.objects.get(codigo="M-A02")
        self.sala_a = Destino.objects.get(nombre="Sala A")

    def ingresar(self, cantidad, lote="L1", vto=EN_UN_ANIO, marca="BAXTER", rota=0, anmat=Ingreso.ANMAT_OK, **kw):
        return servicios.registrar_ingreso(self.u, kw.pop("insumo", self.adre), lote, marca, vto, cantidad, rota,
                                           anmat, hoy=HOY, **kw)

    def stock(self, insumo=None):
        return servicios.stock_de(insumo or self.adre)


class DatosIniciales(TestCase):
    def test_insumos_y_destinos_predefinidos(self):
        self.assertEqual(Insumo.objects.count(), 56)
        self.assertEqual(list(Destino.objects.values_list("nombre", flat=True)),
                         ["Sala A", "Sala B", "Sala C", "Sala D", "Depósito PA"])


class Ingresos(Base):
    def test_ingreso_suma_al_stock(self):
        i = self.ingresar(10)
        self.assertEqual(self.stock(), 10)
        self.assertEqual((i.cantidad_ingresada, i.usuario, i.marca), (10, self.u, "BAXTER"))

    def test_rotura_no_entra_al_stock(self):
        i = self.ingresar(10, rota=3)
        self.assertEqual((i.cantidad_recibida, i.cantidad_no_conforme, i.cantidad_ingresada), (10, 3, 7))
        self.assertEqual(self.stock(), 7)

    def test_devolucion_anmat_no_entra_nada(self):
        i = self.ingresar(10, anmat=Ingreso.ANMAT_DEVOLUCION)
        self.assertEqual(i.cantidad_ingresada, 0)
        self.assertIsNone(i.lote)
        self.assertEqual(self.stock(), 0)
        self.assertEqual(Ingreso.objects.count(), 1)  # queda registrado

    def test_campos_obligatorios(self):
        for kwargs in ({"lote": ""}, {"marca": " "}, {"vto": None}):
            with self.subTest(kwargs), self.assertRaises(StockError):
                self.ingresar(5, **kwargs)
        with self.assertRaises(StockError):
            servicios.registrar_ingreso(self.u, self.adre, "L", "M", EN_UN_ANIO, 5, 0, "", hoy=HOY)

    def test_rotura_mayor_a_lo_recibido(self):
        with self.assertRaises(StockError):
            self.ingresar(5, rota=6)

    def test_no_se_ingresa_vencido_salvo_devolucion(self):
        with self.assertRaises(StockError):
            self.ingresar(5, vto=AYER)
        self.ingresar(5, vto=AYER, anmat=Ingreso.ANMAT_DEVOLUCION)

    def test_mismo_lote_marca_y_vto_se_agrupan(self):
        self.ingresar(5, lote="l1")
        self.ingresar(3, lote="L1 ")
        self.ingresar(2, lote="L1", marca="OTRA")
        self.assertEqual(Lote.objects.filter(insumo=self.adre).count(), 2)
        self.assertEqual(Lote.objects.get(insumo=self.adre, marca="BAXTER").cantidad, 8)

    def test_insumo_desactivado(self):
        self.adre.activo = False
        self.adre.save()
        with self.assertRaises(StockError):
            self.ingresar(5)


class Egresos(Base):
    def test_egreso_fifo_por_vencimiento(self):
        self.ingresar(5, lote="TARDE", vto=EN_UN_ANIO)
        self.ingresar(5, lote="PRONTO", vto=EN_UN_MES)
        e = servicios.registrar_egreso(self.u, self.adre, 7, self.sala_a)
        detalle = {d.lote.numero: d.cantidad for d in e.detalles.all()}
        self.assertEqual(detalle, {"PRONTO": 5, "TARDE": 2})
        self.assertEqual(self.stock(), 3)
        self.assertEqual(e.destino, self.sala_a)

    def test_egreso_de_lote_especifico(self):
        self.ingresar(5, lote="A", vto=EN_UN_MES)
        b = self.ingresar(5, lote="B", vto=EN_UN_ANIO).lote
        servicios.registrar_egreso(self.u, self.adre, 4, self.sala_a, lote=b)
        self.assertEqual(Lote.objects.get(numero="A").cantidad, 5)
        self.assertEqual(Lote.objects.get(numero="B").cantidad, 1)
        with self.assertRaisesMessage(StockError, "lote B"):
            servicios.registrar_egreso(self.u, self.adre, 2, self.sala_a, lote=b)

    def test_stock_insuficiente_no_cambia_nada(self):
        self.ingresar(5)
        with self.assertRaises(StockError):
            servicios.registrar_egreso(self.u, self.adre, 6, self.sala_a)
        self.assertEqual(self.stock(), 5)
        self.assertFalse(self.adre.egresos.exists())

    def test_destino_obligatorio_y_activo(self):
        self.ingresar(5)
        with self.assertRaises(StockError):
            servicios.registrar_egreso(self.u, self.adre, 1, None)
        self.sala_a.activo = False
        self.sala_a.save()
        with self.assertRaises(StockError):
            servicios.registrar_egreso(self.u, self.adre, 1, self.sala_a)

    def test_lote_de_otro_insumo(self):
        otro = Insumo.objects.get(codigo="M-A05")
        lote = self.ingresar(5, insumo=otro).lote
        self.ingresar(5)
        with self.assertRaises(StockError):
            servicios.registrar_egreso(self.u, self.adre, 1, self.sala_a, lote=lote)


class Vencimientos(Base):
    def test_procesar_vencidos(self):
        lote =Lote.objects.create(insumo=self.adre, numero="VIEJO", marca="X", fecha_vencimiento=AYER, cantidad=5)
        self.ingresar(5, lote="NUEVO")
        vencidos = servicios.procesar_vencidos(HOY)
        self.assertEqual([(v.lote_id, v.cantidad) for v in vencidos], [(lote.pk, 5)])
        self.assertEqual(self.stock(), 5)
        self.assertEqual(servicios.procesar_vencidos(HOY), [])

    def test_vence_hoy_todavia_sirve(self):
        self.ingresar(5, vto=HOY)
        self.assertEqual(servicios.procesar_vencidos(HOY), [])

    def test_recuperar(self):
        Lote.objects.create(insumo=self.adre, numero="V", marca="X", fecha_vencimiento=AYER, cantidad=5)
        (vencido,) = servicios.procesar_vencidos(HOY)
        with self.assertRaises(StockError):
            servicios.recuperar_vencido(self.u, vencido, "")
        servicios.recuperar_vencido(self.u, vencido, "Fecha mal cargada")
        self.assertEqual(self.stock(), 5)
        self.assertEqual(servicios.procesar_vencidos(HOY), [])  # no vuelve a vencer
        with self.assertRaises(StockError):
            servicios.recuperar_vencido(self.u, Vencido.objects.get(), "otra vez")


class Pedidos(Base):
    def crear(self):
        atropina = Insumo.objects.get(codigo="M-A05")
        return servicios.guardar_pedido(self.u, "Droguería Sur", [(self.adre, 10), (atropina, 4), (self.adre, 5)])

    def test_crear_une_repetidos(self):
        p = self.crear()
        self.assertEqual({(i.insumo.codigo, i.cantidad_pedida) for i in p.items.all()},
                         {("M-A02", 15), ("M-A05", 4)})
        self.assertEqual(p.estado, Pedido.PENDIENTE)

    def test_validaciones(self):
        with self.assertRaises(StockError):
            servicios.guardar_pedido(self.u, "", [(self.adre, 1)])
        with self.assertRaises(StockError):
            servicios.guardar_pedido(self.u, "X", [])
        with self.assertRaises(StockError):
            servicios.guardar_pedido(self.u, "X", [(self.adre, 0)])

    def test_recepcion_parcial_y_completa(self):
        p = self.crear()
        item_adre = p.items.get(insumo=self.adre)
        item_atro = p.items.exclude(pk=item_adre.pk).get()
        self.ingresar(10, pedido_item=item_adre)
        p.refresh_from_db()
        self.assertEqual(p.estado, Pedido.PARCIAL)
        self.assertEqual(item_adre.pendiente, 5)
        # La rotura cuenta como recibida (llegó), aunque no entre al stock
        self.ingresar(5, rota=5, pedido_item=item_adre)
        self.assertTrue(item_adre.completo)
        self.assertFalse(p.editable)
        with self.assertRaises(StockError):
            servicios.guardar_pedido(self.u, "X", [(self.adre, 1)], pedido=p)
        servicios.registrar_ingreso(self.u, item_atro.insumo, "Z", "M", EN_UN_ANIO, 4, 0, "ok",
                                    pedido_item=item_atro, hoy=HOY)
        p.refresh_from_db()
        self.assertEqual(p.estado, Pedido.COMPLETO)
        self.assertEqual(self.stock(), 10)

    def test_dar_por_completo(self):
        p = self.crear()
        item = p.items.get(insumo=self.adre)
        self.ingresar(3, pedido_item=item)
        servicios.cerrar_item(self.u, item)
        self.assertTrue(item.completo)
        servicios.cerrar_item(self.u, p.items.exclude(pk=item.pk).get())
        p.refresh_from_db()
        self.assertEqual(p.estado, Pedido.COMPLETO)

    def test_insumo_distinto_al_del_pedido(self):
        p = self.crear()
        item = p.items.get(insumo=self.adre)
        with self.assertRaises(StockError):
            self.ingresar(1, insumo=Insumo.objects.get(codigo="M-A05"), pedido_item=item)

    def test_cancelado_no_recibe(self):
        p = self.crear()
        servicios.cancelar_pedido(self.u, p)
        with self.assertRaises(StockError):
            self.ingresar(1, pedido_item=p.items.get(insumo=self.adre))
        with self.assertRaises(StockError):
            servicios.cancelar_pedido(self.u, p)


class Catalogo(Base):
    def test_insumo_nombre_y_codigo_unicos(self):
        i = servicios.guardar_insumo("gasas  estériles")
        self.assertEqual((i.nombre, i.codigo), ("GASAS ESTÉRILES", "AUTO-001"))
        self.assertEqual(servicios.guardar_insumo("jeringas").codigo, "AUTO-002")
        with self.assertRaises(StockError):
            servicios.guardar_insumo("Gasas Estériles")
        with self.assertRaises(StockError):
            servicios.guardar_insumo("otra", "m-a01")

    def test_renombrar_conserva_stock(self):
        self.ingresar(5)
        servicios.guardar_insumo("Epinefrina", "", self.adre)
        self.adre.refresh_from_db()
        self.assertEqual((self.adre.nombre, self.adre.codigo, self.stock()), ("EPINEFRINA", "M-A02", 5))

    def test_destinos(self):
        servicios.guardar_destino("Guardia")
        with self.assertRaises(StockError):
            servicios.guardar_destino("sala a")
