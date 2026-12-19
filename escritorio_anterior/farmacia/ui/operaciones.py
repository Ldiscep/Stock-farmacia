"""Pantalla de ingreso / egreso de productos."""
from tkinter import Listbox, messagebox

import ttkbootstrap as ttk

from .. import stock
from . import comunes

OPCION_CUALQUIERA = "Cualquiera (el que vence primero)"


def pantalla_operacion(app, tipo):
    es_ingreso = tipo == "ingreso"
    v = app.ventana
    comunes.titulo(v, "Ingreso de producto" if es_ingreso else "Egreso de producto")

    # Estado de la pantalla: se guarda el CÓDIGO elegido, no la posición en la
    # lista (la lista se reordena al buscar o al cambiar el stock).
    estado = {"codigo": None, "codigos_lista": [], "opciones_lote": []}

    _, entry_busqueda = comunes.barra_busqueda(v, lambda texto: cargar_lista(), "Buscar droga:")

    # exportselection=False: si no, al seleccionar texto en otro campo se
    # pierde la selección de la lista.
    lista = Listbox(v, width=90, height=12, exportselection=False, font=("Segoe UI", 10))
    lista.pack(padx=20, pady=5)

    label_sel = ttk.Label(v, text="Seleccionado: —", font=("Segoe UI", 11, "bold"))
    label_sel.pack(pady=(5, 0))

    form = ttk.Frame(v)
    form.pack(pady=10)
    ttk.Label(form, text="Cantidad:").grid(row=0, column=0, sticky="e", padx=5, pady=4)
    entry_cantidad = ttk.Entry(form, width=22)
    entry_cantidad.grid(row=0, column=1, sticky="w", padx=5, pady=4)

    if es_ingreso:
        ttk.Label(form, text="N° de lote (opcional):").grid(row=1, column=0, sticky="e", padx=5, pady=4)
        entry_lote = ttk.Entry(form, width=22)
        entry_lote.grid(row=1, column=1, sticky="w", padx=5, pady=4)
        ttk.Label(form, text="Vencimiento (opcional):").grid(row=2, column=0, sticky="e", padx=5, pady=4)
        entry_fecha = comunes.campo_fecha(form)
        entry_fecha.grid(row=2, column=1, sticky="w", padx=5, pady=4)
    else:
        ttk.Label(form, text="Lote:").grid(row=1, column=0, sticky="e", padx=5, pady=4)
        combo_lote = ttk.Combobox(form, state="readonly", width=40)
        combo_lote.grid(row=1, column=1, sticky="w", padx=5, pady=4)

    # --- lógica de la pantalla ---------------------------------------------
    def cargar_lista():
        filtro = entry_busqueda.get()

        def leer(conn):
            filas = []
            for d in stock.listar_drogas(conn, filtro, orden="stock"):
                vto, cant_vto = stock.proximo_vencimiento(conn, d.codigo)
                filas.append((d, vto, cant_vto))
            return filas

        filas = app.consultar(leer, [])
        lista.delete(0, "end")
        estado["codigos_lista"] = []
        for i, (d, vto, cant_vto) in enumerate(filas):
            texto = f"{d.nombre}   [{d.codigo}]   Stock: {d.stock}"
            if vto:
                texto += f"   |   Vto más próximo: {stock.fecha_db_a_ui(vto)} ({cant_vto})"
            lista.insert("end", texto)
            color = comunes.COLORES_ESTADO[stock.estado_vencimiento(vto)]
            if color:
                lista.itemconfig(i, foreground=color)
            estado["codigos_lista"].append(d.codigo)
            if d.codigo == estado["codigo"]:
                lista.selection_set(i)
                lista.see(i)

    def al_seleccionar(event=None):
        sel = lista.curselection()
        if not sel:
            return
        estado["codigo"] = estado["codigos_lista"][sel[0]]
        actualizar_seleccion()

    def actualizar_seleccion():
        codigo = estado["codigo"]
        if codigo is None:
            label_sel.config(text="Seleccionado: —")
            return
        droga = app.consultar(lambda c: stock.obtener_droga(c, codigo))
        if droga is None:
            estado["codigo"] = None
            label_sel.config(text="Seleccionado: —")
            return
        label_sel.config(text=f"Seleccionado: {droga.nombre}  (stock {droga.stock})")
        if not es_ingreso:
            cargar_lotes(codigo)

    def cargar_lotes(codigo):
        lotes = app.consultar(lambda c: stock.stock_por_numero_de_lote(c, codigo), [])
        opciones = [(OPCION_CUALQUIERA, stock.CUALQUIER_LOTE)]
        for lote, cant in lotes:
            if lote is None:
                opciones.append((f"Sin lote  (stock: {cant})", stock.SIN_LOTE))
            else:
                opciones.append((f"{lote}  (stock: {cant})", lote))
        estado["opciones_lote"] = opciones
        combo_lote["values"] = [o[0] for o in opciones]
        combo_lote.current(0)

    def confirmar():
        codigo = estado["codigo"]
        if codigo is None:
            messagebox.showerror("Error", "Seleccioná una droga de la lista.")
            return

        if es_ingreso:
            try:
                fecha = stock.fecha_ui_a_db(entry_fecha.entry.get())
            except stock.StockError as e:
                messagebox.showerror("Error", str(e))
                return
            if fecha and stock.estado_vencimiento(fecha) == "vencido":
                if not messagebox.askyesno(
                    "Fecha vencida",
                    "La fecha de vencimiento ya pasó: el producto va a pasar directo a 'Vencidos'.\n"
                    "¿Registrar igual?",
                ):
                    return
            lote = entry_lote.get()
            ok, nuevo_stock = app.ejecutar(
                lambda c: stock.registrar_ingreso(c, codigo, entry_cantidad.get(), lote, fecha))
        else:
            idx = combo_lote.current()
            lote = estado["opciones_lote"][idx][1] if idx >= 0 else stock.CUALQUIER_LOTE
            ok, nuevo_stock = app.ejecutar(
                lambda c: stock.registrar_egreso(c, codigo, entry_cantidad.get(), lote))

        if not ok:
            return
        messagebox.showinfo("Éxito", f"{tipo.capitalize()} registrado.\nNuevo stock: {nuevo_stock}")
        entry_cantidad.delete(0, "end")
        if es_ingreso:
            entry_lote.delete(0, "end")
            entry_fecha.entry.delete(0, "end")
        cargar_lista()
        actualizar_seleccion()

    lista.bind("<<ListboxSelect>>", al_seleccionar)
    entry_cantidad.bind("<Return>", lambda e: confirmar())

    botones = ttk.Frame(v)
    botones.pack(pady=5)
    ttk.Button(botones, text="Confirmar", bootstyle="success", width=25, command=confirmar).pack(side="left", padx=5)
    ttk.Button(botones, text="Volver al menú", bootstyle="secondary", width=25, command=app.menu).pack(side="left", padx=5)

    cargar_lista()
