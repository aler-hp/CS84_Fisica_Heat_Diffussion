# GUI de simulación interactiva (`src/gui/`)

Interfaz gráfica opcional basada en PySide6, PyVista y PyVistaQt para
configurar, validar, ejecutar y visualizar simulaciones individuales. La
ejecución por terminal no requiere bibliotecas gráficas.

## Contenido

- [`controller.py`](controller.py): configuración, estados, sesión de
  simulación, métricas y exportación sin dependencia de Qt.
- [`controls.py`](controls.py): controles de configuración y barra de
  reproducción.
- [`window.py`](window.py): ventana principal y ejecución no bloqueante.
- [`visualization.py`](visualization.py): visor 3D PyVista/PyVistaQt, modos de
  visualización y opacidad térmica.
- [`metrics_panel.py`](metrics_panel.py): panel de métricas y gráficas
  temporales.
- [`theme.py`](theme.py) e [`icons.py`](icons.py): tema visual e iconos.
- [`assets/`](assets): recursos SVG auxiliares.
- [`__init__.py`](__init__.py): `launch()` y `GuiController`.
