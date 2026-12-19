# Farmacia · Control de stock

Aplicación web para la red local: una PC hace de servidor y el resto del equipo
entra desde el navegador, cada persona con su usuario.

- **Stock por lote**, con marca y vencimiento.
- **Notas de pedido**: compras las carga y depósito tilda cada producto al recibirlo.
- **Entradas**: lote, vencimiento y marca obligatorios, consulta ANMAT (Producto OK / Devolución)
  y unidades no conformes por rotura.
- **Salidas** con destino (Sala A, B, C, D, Depósito PA, editable).
- **Listados** de entradas y salidas con fecha, hora y usuario.
- **Vencidos**: se retiran del stock automáticamente cada día.
- **Exportación a Excel** (6 hojas, con fechas reales).
- **Usuarios con roles y permisos individuales.**
- **Tutorial guiado** en cada pantalla (botón **?**) y una guía completa.

## Instalación (una sola vez, en la PC servidor)

1. Instalar Python 3.12 o superior (python.org, tildar «Add python.exe to PATH»).
2. En esta carpeta: `pip install -r requirements.txt`
3. Doble clic en **`iniciar_servidor.bat`**.
4. Abrir `http://localhost:8000`: la primera vez pide crear el usuario administrador.

La ventana del servidor muestra la dirección para las demás PCs
(por ejemplo `http://NOMBRE-PC:8000`). Si no conectan, hay que permitir el puerto 8000
en el Firewall de Windows de la PC servidor.

Para que arranque solo al prender la PC: poner un acceso directo a
`iniciar_servidor.bat` en `shell:startup` (Win+R → `shell:startup`).

## Datos y respaldos

Todo queda en la carpeta `datos/`:

| Archivo | Qué es |
|---|---|
| `farmacia.sqlite3` | La base de datos |
| `respaldos/` | Copia automática diaria (se conservan las últimas 30) |
| `clave_secreta.txt` | Clave de las sesiones. No compartirla |
| `farmacia.log` | Registro de errores |

Para restaurar un respaldo: detener el servidor, reemplazar `datos/farmacia.sqlite3`
por la copia y volver a iniciar.

## Importar los datos del programa de escritorio anterior

```bash
python manage.py importar_base_anterior ruta\a\farmacia.db
```

El archivo original no se modifica. Lo que no existía antes (hora, marca, consulta ANMAT,
destino) queda marcado como «Importado / Sin dato».

## Desarrollo

```bash
set FARMACIA_DEBUG=1
python manage.py runserver      # servidor de desarrollo
python manage.py test stock     # tests
```

```
config/                 configuración de Django
stock/
  models.py             datos: Insumo, Lote, Ingreso, Egreso, Pedido, Vencido, Destino, Perfil
  servicios.py          reglas de negocio (toda operación de stock pasa por acá)
  permisos.py           permisos y roles
  views/                pantallas
  templates/stock/      HTML; cada pantalla define los pasos de su tutorial en {% block tour %}
  static/stock/         CSS y JS propios (sin dependencias externas, funciona sin internet)
  exportar.py           Excel
  importacion.py        importación de la versión de escritorio
  tareas.py             tareas diarias: vencidos y respaldo
  tests/
escritorio_anterior/    versión de escritorio (referencia; la usa la importación)
servidor.py             servidor para la red local (waitress)
```

**Agregar una función:**
1. Escribir la regla en `servicios.py`, que lanza `StockError` con un mensaje para el usuario, y su test.
2. Escribir la vista y la plantilla, con los pasos del tutorial en `{% block tour %}`.
3. Sumar la sección a la guía (`ayuda.html`).
4. Si necesita un permiso nuevo, agregarlo en `permisos.py`.

Los cambios de base se hacen con `python manage.py makemigrations`.
