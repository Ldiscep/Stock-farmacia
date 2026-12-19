"""Componentes reutilizables de la interfaz."""
import ttkbootstrap as ttk
from ttkbootstrap.widgets import DateEntry

from .. import config

COLORES_ESTADO = {"vencido": "red", "cercano": "darkorange", "normal": ""}


def titulo(parent, texto):
    ttk.Label(parent, text=texto, font=("Segoe UI", 18, "bold")).pack(pady=(15, 10))


def boton_volver(app, parent=None, texto="Volver al menú"):
    ttk.Button(parent or app.ventana, text=texto, bootstyle="secondary", width=25,
               command=app.menu).pack(pady=10)


def barra_busqueda(parent, al_cambiar, texto="Buscar:"):
    """Entry de búsqueda que llama a `al_cambiar(texto)` mientras se escribe."""
    frame = ttk.Frame(parent)
    frame.pack(fill="x", padx=20, pady=(0, 5))
    ttk.Label(frame, text=texto, font=("Segoe UI", 11)).pack(side="left", padx=(0, 5))
    entry = ttk.Entry(frame, font=("Segoe UI", 11), width=35)
    entry.pack(side="left")
    entry.bind("<KeyRelease>", lambda e: al_cambiar(entry.get()))
    entry.focus_set()
    return frame, entry


def tabla(parent, columnas, alto=15):
    """Treeview con scrollbar.

    columnas: lista de (id, título, ancho) — la columna 'nombre' se alinea a la izquierda.
    """
    frame = ttk.Frame(parent)
    frame.pack(fill="both", expand=True, padx=20, pady=5)
    tree = ttk.Treeview(frame, columns=[c[0] for c in columnas], show="headings",
                        height=alto, bootstyle="info")
    scroll = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=scroll.set)
    scroll.pack(side="right", fill="y")
    tree.pack(side="left", fill="both", expand=True)
    for col, texto, ancho in columnas:
        tree.heading(col, text=texto)
        tree.column(col, width=ancho, anchor="w" if col == "nombre" else "center")
    for estado, color in COLORES_ESTADO.items():
        if color:
            tree.tag_configure(estado, foreground=color)
    return tree


def vaciar(tree):
    tree.delete(*tree.get_children())


def campo_fecha(parent):
    """DateEntry que arranca VACÍO (la fecha es opcional).

    Leer con `widget.entry.get()` y convertir con stock.fecha_ui_a_db().
    Compatible con ttkbootstrap 1.x y 2.x.
    """
    try:
        widget = DateEntry(parent, date_format=config.FORMATO_FECHA_UI, value=None, width=18)
    except Exception:
        widget = DateEntry(parent, dateformat=config.FORMATO_FECHA_UI, width=18)
    widget.entry.delete(0, "end")
    return widget
