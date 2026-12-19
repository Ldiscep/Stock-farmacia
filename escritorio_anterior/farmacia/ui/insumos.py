"""Alta, modificación y baja de insumos."""
from tkinter import messagebox

import ttkbootstrap as ttk

from .. import stock
from . import comunes


def pantalla_agregar(app):
    v = app.ventana
    comunes.titulo(v, "Agregar nuevo insumo")

    form = ttk.Frame(v)
    form.pack(pady=10)
    ttk.Label(form, text="Nombre del insumo:").grid(row=0, column=0, sticky="e", padx=5, pady=5)
    entry_nombre = ttk.Entry(form, width=40)
    entry_nombre.grid(row=0, column=1, padx=5, pady=5)
    ttk.Label(form, text="Código (opcional):").grid(row=1, column=0, sticky="e", padx=5, pady=5)
    entry_codigo = ttk.Entry(form, width=40)
    entry_codigo.grid(row=1, column=1, padx=5, pady=5)
    ttk.Label(form, text="Si no se indica código se genera uno automático (AUTO-001, AUTO-002…).",
              font=("Segoe UI", 9)).grid(row=2, column=0, columnspan=2, pady=(0, 5))
    entry_nombre.focus_set()

    def confirmar():
        ok, codigo = app.ejecutar(lambda c: stock.agregar_insumo(c, entry_nombre.get(), entry_codigo.get()))
        if ok:
            messagebox.showinfo("Éxito", f"Insumo '{entry_nombre.get().strip().upper()}' agregado con código {codigo}.")
            app.menu()

    ttk.Button(v, text="Agregar", bootstyle="success", width=25, command=confirmar).pack(pady=5)
    comunes.boton_volver(app)


def pantalla_editar(app):
    v = app.ventana
    comunes.titulo(v, "Modificar o eliminar insumos")
    _, entry_busqueda = comunes.barra_busqueda(v, lambda texto: cargar(texto))
    tree = comunes.tabla(v, [("codigo", "Código", 90), ("nombre", "Nombre", 320), ("stock", "Stock", 80)], alto=12)

    def cargar(filtro=""):
        comunes.vaciar(tree)
        for d in app.consultar(lambda c: stock.listar_drogas(c, filtro), []):
            tree.insert("", "end", iid=d.codigo, values=(d.codigo, d.nombre, d.stock))

    form = ttk.Frame(v)
    form.pack(pady=5)
    ttk.Label(form, text="Nuevo nombre:").pack(side="left", padx=5)
    entry_nuevo = ttk.Entry(form, width=45)
    entry_nuevo.pack(side="left", padx=5)

    def seleccionado():
        sel = tree.selection()
        if not sel:
            messagebox.showerror("Error", "Seleccioná un insumo.")
            return None
        return sel[0]  # iid = código

    def al_seleccionar(event=None):
        sel = tree.selection()
        if sel:
            entry_nuevo.delete(0, "end")
            entry_nuevo.insert(0, tree.item(sel[0])["values"][1])

    def modificar():
        codigo = seleccionado()
        if codigo is None:
            return
        ok, _ = app.ejecutar(lambda c: stock.renombrar_insumo(c, codigo, entry_nuevo.get()))
        if ok:
            messagebox.showinfo("Éxito", "Nombre modificado correctamente.")
            cargar(entry_busqueda.get())

    def eliminar():
        codigo = seleccionado()
        if codigo is None:
            return
        _, nombre, stock_actual = tree.item(codigo)["values"]
        aviso = f"¿Eliminar el insumo {nombre} ({codigo})?"
        if int(stock_actual) > 0:
            aviso += f"\n\n⚠ Tiene {stock_actual} unidades en stock que también se borrarán."
        aviso += "\n\nEl historial de movimientos se conserva."
        if not messagebox.askyesno("Confirmar", aviso, icon="warning"):
            return
        ok, _ = app.ejecutar(lambda c: stock.eliminar_insumo(c, codigo))
        if ok:
            messagebox.showinfo("Eliminado", "Insumo eliminado correctamente.")
            entry_nuevo.delete(0, "end")
            cargar(entry_busqueda.get())

    tree.bind("<<TreeviewSelect>>", al_seleccionar)
    botones = ttk.Frame(v)
    botones.pack(pady=5)
    ttk.Button(botones, text="Modificar nombre", bootstyle="primary", width=20, command=modificar).pack(side="left", padx=5)
    ttk.Button(botones, text="Eliminar insumo", bootstyle="danger", width=20, command=eliminar).pack(side="left", padx=5)
    cargar()
    comunes.boton_volver(app)
