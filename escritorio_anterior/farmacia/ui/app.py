"""Ventana principal, navegación y menú."""
import logging
import os
from tkinter import messagebox

import ttkbootstrap as ttk

from .. import config, db, stock
from ..exportar import exportar_a_excel
from . import consultas, insumos, operaciones

log = logging.getLogger(__name__)


class App:
    """Ventana única: cada pantalla es una función `pantalla(app)` que dibuja
    su contenido. Para agregar una pantalla nueva: escribir la función y
    sumar un botón en `pantalla_menu` (o llamar a `app.mostrar(...)`)."""

    def __init__(self, db_path=None):
        self.db_path = db_path
        self.ventana = ttk.Window(themename=config.TEMA)
        self.ventana.title(config.TITULO_APP)
        self.ventana.geometry("950x720")
        self.ventana.minsize(800, 600)

    # --- navegación ---------------------------------------------------------
    def mostrar(self, pantalla, *args):
        for widget in self.ventana.winfo_children():
            widget.destroy()
        pantalla(self, *args)

    def menu(self):
        self.mostrar(pantalla_menu)

    # --- acceso a datos -------------------------------------------------------
    def ejecutar(self, accion, titulo_error="Error"):
        """Corre `accion(conn)` en una transacción.

        Devuelve (True, resultado) o (False, None). Si falla, avisa al usuario
        y no deja cambios a medias en la base.
        """
        try:
            with db.conectar(self.db_path) as conn:
                return True, accion(conn)
        except stock.StockError as e:
            messagebox.showerror(titulo_error, str(e))
        except Exception as e:  # error inesperado: se registra para poder investigarlo
            log.exception("Error inesperado")
            messagebox.showerror("Error inesperado",
                                 f"{e}\n\nEl detalle quedó guardado en farmacia.log")
        return False, None

    def consultar(self, accion, por_defecto=None):
        ok, resultado = self.ejecutar(accion)
        return resultado if ok else por_defecto

    def iniciar(self):
        self.menu()
        self.ventana.mainloop()


# ----------------------------------------------------------------------------
# Menú principal
# ----------------------------------------------------------------------------

def _mostrar_logo(parent):
    if not os.path.exists(config.LOGO_PATH):
        return
    try:
        from PIL import Image, ImageTk
        img = Image.open(config.LOGO_PATH)
        img.thumbnail((400, 160))  # respeta la proporción
        logo = ImageTk.PhotoImage(img)
        label = ttk.Label(parent, image=logo)
        label.image = logo  # mantener referencia para que no lo borre el GC
        label.pack(pady=(10, 0))
    except Exception:
        log.exception("No se pudo cargar el logo")


def _avisar_vencidos(app):
    nuevos = app.consultar(stock.procesar_vencidos, [])
    if nuevos:
        detalle = "\n".join(
            f"• {v.nombre} — {v.cantidad} u. — lote {v.lote or 'sin lote'} — vto {stock.fecha_db_a_ui(v.fecha_vencimiento)}"
            for v in nuevos[:15]
        )
        if len(nuevos) > 15:
            detalle += f"\n… y {len(nuevos) - 15} más"
        messagebox.showwarning("Productos vencidos",
                               f"Se retiraron del stock {len(nuevos)} lote(s) vencido(s):\n\n{detalle}")


def _exportar(app):
    ok, archivo = app.ejecutar(exportar_a_excel, "No se pudo exportar")
    if ok:
        messagebox.showinfo("Exportación exitosa", f"Archivo guardado:\n{archivo}")


def _borrar_base(app):
    if not messagebox.askyesno(
        "Confirmación",
        "¿Seguro que querés borrar TODOS los datos?\n\n"
        "Se borran stock, vencidos, historial y los insumos agregados.\n"
        "Antes se guarda una copia en la carpeta 'respaldos'.",
        icon="warning",
    ):
        return
    try:
        respaldo = db.reiniciar_db(app.db_path)
    except Exception as e:
        log.exception("Error al reiniciar la base")
        messagebox.showerror("Error", f"No se pudo reiniciar la base:\n{e}")
        return
    messagebox.showinfo("Base de datos", f"La base fue reiniciada.\nRespaldo guardado en:\n{respaldo}")
    app.menu()


def pantalla_menu(app):
    v = app.ventana
    _mostrar_logo(v)
    ttk.Label(v, text="Control de Stock de Drogas e Insumos", font=("Segoe UI", 20)).pack(pady=15)

    botones = [
        ("Ingreso de producto", "primary", lambda: app.mostrar(operaciones.pantalla_operacion, "ingreso")),
        ("Egreso de producto", "warning", lambda: app.mostrar(operaciones.pantalla_operacion, "egreso")),
        ("Consultar stock total", "secondary", lambda: app.mostrar(consultas.pantalla_stock)),
        ("Elementos vencidos", "secondary", lambda: app.mostrar(consultas.pantalla_vencidos)),
        ("Historial de movimientos", "primary-outline", lambda: app.mostrar(consultas.pantalla_historial)),
        ("Resumen de uso de insumos", "info-outline", lambda: app.mostrar(consultas.pantalla_resumen_uso)),
        ("Agregar insumo", "info", lambda: app.mostrar(insumos.pantalla_agregar)),
        ("Modificar / eliminar insumo", "warning-outline", lambda: app.mostrar(insumos.pantalla_editar)),
        ("Exportar a Excel", "success", lambda: _exportar(app)),
    ]
    for texto, estilo, comando in botones:
        ttk.Button(v, text=texto, width=30, bootstyle=estilo, command=comando).pack(pady=5)
    ttk.Button(v, text="Salir", width=30, bootstyle="danger", command=v.destroy).pack(pady=(15, 5))

    # Leyenda de colores (abajo a la derecha)
    leyenda = ttk.Frame(v)
    leyenda.place(relx=1.0, rely=1.0, anchor="se", x=-20, y=-20)
    ttk.Label(leyenda, text="● Vencido", foreground="red", font=("Segoe UI", 9)).pack(anchor="e")
    ttk.Label(leyenda, text=f"● Vence en ≤{config.DIAS_AVISO_VENCIMIENTO} días",
              foreground="darkorange", font=("Segoe UI", 9)).pack(anchor="e")
    ttk.Label(leyenda, text="● Sin vencimiento próximo", font=("Segoe UI", 9)).pack(anchor="e")

    # Borrar base (abajo a la izquierda)
    ttk.Button(v, text="🗑 Borrar DB", bootstyle="danger-outline",
               command=lambda: _borrar_base(app)).place(relx=0.0, rely=1.0, anchor="sw", x=20, y=-20)

    # Se procesa después de dibujar el menú para que el aviso aparezca sobre la ventana
    v.after(100, lambda: _avisar_vencidos(app))


def main():
    logging.basicConfig(
        filename=os.path.join(config.RUTA_BASE, "farmacia.log"),
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    try:
        db.inicializar_db()
    except Exception as e:
        log.exception("No se pudo abrir la base")
        messagebox.showerror("Error", f"No se pudo abrir la base de datos:\n{e}")
        return
    App().iniciar()
