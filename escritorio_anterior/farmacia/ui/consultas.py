"""Pantallas de consulta: stock, vencidos, historial y resumen de uso."""
from tkinter import messagebox

import ttkbootstrap as ttk

from .. import stock
from . import comunes

f = stock.fecha_db_a_ui


def pantalla_stock(app):
    comunes.titulo(app.ventana, "Stock total de drogas")
    _, entry = comunes.barra_busqueda(app.ventana, lambda texto: cargar(texto))
    tree = comunes.tabla(app.ventana, [
        ("codigo", "Código", 80), ("nombre", "Nombre", 260), ("stock", "Stock total", 90),
        ("lote", "Lote", 150), ("vto", "Vencimiento", 110), ("cantidad", "Cant. lote", 90),
    ])

    def cargar(filtro=""):
        def leer(conn):
            return stock.listar_drogas(conn, filtro), stock.listar_lotes(conn, filtro=filtro)

        drogas, lotes = app.consultar(leer, ([], []))
        lotes_por_codigo = {}
        for l in lotes:
            lotes_por_codigo.setdefault(l.codigo, []).append(l)

        comunes.vaciar(tree)
        for d in drogas:
            propios = lotes_por_codigo.get(d.codigo)
            if not propios:
                tree.insert("", "end", values=(d.codigo, d.nombre, d.stock, "—", "", ""))
                continue
            for l in propios:
                lote_txt = l.lote or "Sin lote"
                if l.recuperado:
                    lote_txt += " [RECUPERADO]"
                tree.insert("", "end",
                            values=(d.codigo, d.nombre, d.stock, lote_txt, f(l.fecha_vencimiento), l.cantidad),
                            tags=(stock.estado_vencimiento(l.fecha_vencimiento),))

    cargar()
    comunes.boton_volver(app)


def pantalla_vencidos(app):
    comunes.titulo(app.ventana, "Elementos vencidos")
    tree = comunes.tabla(app.ventana, [
        ("nombre", "Nombre", 240), ("lote", "Lote", 120), ("cantidad", "Cantidad", 80),
        ("vto", "Vencimiento", 100), ("detectado", "Detectado", 100), ("estado", "Estado", 140),
    ])

    def cargar():
        comunes.vaciar(tree)
        for v in app.consultar(stock.listar_vencidos, []):
            tree.insert("", "end", iid=str(v.id), values=(
                v.nombre, v.lote or "Sin lote", v.cantidad, f(v.fecha_vencimiento), f(v.fecha_detectado),
                "✅ Recuperado" if v.recuperado else "🛑 No recuperado",
            ))

    def recuperar():
        sel = tree.selection()
        if not sel:
            messagebox.showerror("Error", "Seleccioná un lote para recuperar.")
            return
        valores = tree.item(sel[0])["values"]
        if not messagebox.askyesno(
            "Recuperar lote",
            f"¿Volver a poner en stock {valores[2]} u. de {valores[0]} (lote {valores[1]})?\n\n"
            "Usalo solo si el producto en realidad no está vencido.",
        ):
            return
        ok, _ = app.ejecutar(lambda c: stock.recuperar_vencido(c, int(sel[0])))
        if ok:
            messagebox.showinfo("Recuperado", "El lote volvió al stock.")
            cargar()

    cargar()
    ttk.Button(app.ventana, text="Recuperar lote seleccionado", bootstyle="success",
               width=30, command=recuperar).pack(pady=(10, 0))
    comunes.boton_volver(app)


TIPOS_HISTORIAL = {"Todos": None, "Ingreso": "ingreso", "Egreso": "egreso",
                   "Vencido": "vencido", "Recuperado": "recuperado"}


def pantalla_historial(app):
    comunes.titulo(app.ventana, "Historial de movimientos")
    barra, entry = comunes.barra_busqueda(app.ventana, lambda texto: cargar(), "Buscar insumo:")
    ttk.Label(barra, text="Tipo:").pack(side="left", padx=(15, 5))
    combo_tipo = ttk.Combobox(barra, state="readonly", values=list(TIPOS_HISTORIAL), width=12)
    combo_tipo.current(0)
    combo_tipo.pack(side="left")
    combo_tipo.bind("<<ComboboxSelected>>", lambda e: cargar())

    tree = comunes.tabla(app.ventana, [
        ("fecha", "Fecha", 100), ("codigo", "Código", 80), ("nombre", "Nombre", 260),
        ("tipo", "Tipo", 100), ("cantidad", "Cantidad", 80), ("lote", "Lote", 140),
    ])

    def cargar():
        tipo = TIPOS_HISTORIAL[combo_tipo.get()]
        movimientos = app.consultar(lambda c: stock.historial(c, entry.get(), tipo), [])
        comunes.vaciar(tree)
        for m in movimientos:
            tree.insert("", "end", values=(f(m.fecha), m.codigo or "", m.nombre,
                                           m.tipo.capitalize(), m.cantidad, m.lote or "—"))

    cargar()
    comunes.boton_volver(app)


def pantalla_resumen_uso(app, dias=30):
    comunes.titulo(app.ventana, "Resumen de uso de insumos")
    _, entry = comunes.barra_busqueda(app.ventana, lambda texto: cargar(texto))
    tree = comunes.tabla(app.ventana, [
        ("codigo", "Código", 80), ("nombre", "Nombre", 280),
        ("total", "Total utilizado", 130), ("recientes", f"Últimos {dias} días", 150),
    ])

    def cargar(filtro=""):
        filas = app.consultar(lambda c: stock.resumen_uso(c, filtro, dias), [])
        comunes.vaciar(tree)
        for fila in filas:
            tree.insert("", "end", values=fila)

    cargar()
    comunes.boton_volver(app)
