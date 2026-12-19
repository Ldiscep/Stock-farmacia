# Control de Stock de Farmacia

Aplicación de escritorio (Tkinter + ttkbootstrap + SQLite) para controlar el stock
de drogas e insumos por lote y vencimiento.

## Uso

```bash
pip install -r requirements.txt
python farmacia_app.py
```

Generar el .exe:

```bash
pip install pyinstaller
pyinstaller --onefile --windowed --name Farmacia farmacia_app.py
```

`farmacia.db`, `logo.png`, los Excel exportados, la carpeta `respaldos/` y
`farmacia.log` se ubican junto al `.py` o al `.exe`.

## Tests

```bash
python -m pytest
```

## Estructura

```
farmacia_app.py          punto de entrada
farmacia/
  config.py              rutas, formatos de fecha, días de aviso de vencimiento, tema
  db.py                  conexión, esquema, migraciones, respaldo
  stock.py               reglas de negocio (sin interfaz) ← la lógica va acá
  exportar.py            exportación a Excel
  ui/
    app.py               ventana, navegación y menú principal
    comunes.py           componentes reutilizables (tabla, buscador, campo fecha)
    operaciones.py       ingreso / egreso
    consultas.py         stock, vencidos, historial, resumen de uso
    insumos.py           alta / modificación / baja de insumos
tests/test_stock.py      tests de la lógica y de la migración
```

## Modelo de datos

- `drogas(codigo, nombre)`: el código es la clave; el nombre es único.
- `lotes`: existencias reales, una fila por ingreso. **El stock de una droga es la
  suma de sus lotes**, no se guarda aparte.
- `vencidos`: lotes que vencieron (se detectan al abrir el menú).
- `movimientos`: historial (`ingreso`, `egreso`, `vencido`, `recuperado`).
  Guarda una copia del nombre, así sobrevive a renombres y bajas.

## Cómo agregar funciones

1. **Lógica**: agregar una función en `stock.py` que reciba `conn`, valide y lance
   `StockError("mensaje para el usuario")` si algo no corresponde. Agregarle un test.
2. **Pantalla**: escribir `def pantalla_x(app):` en el módulo de `ui/` que
   corresponda y sumar un botón en `pantalla_menu` (`ui/app.py`).
   Para leer o escribir la base usar `app.ejecutar(lambda c: stock.funcion(c, ...))`,
   que abre la transacción, hace rollback si algo falla y muestra el error.
3. **Cambios de esquema**: nunca editar `ESQUEMA_V1`. Agregar `_migracion_2(conn)`
   en `db.py` y sumarla a `MIGRACIONES`; se aplica sola, una vez, en cada base.
