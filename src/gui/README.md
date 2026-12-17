# GUI de simulación interactiva (`src/gui/`) — Responsable: I4

## Objetivo

Interfaz gráfica V0.7 con **PySide6**, **PyVista** y **PyVistaQt** para
configurar, validar, inicializar y ejecutar de forma interactiva simulaciones
individuales, visualizar el campo térmico tridimensional y analizar métricas
temporales generadas por I3. La ejecución experimental por terminal no
requiere ninguna biblioteca gráfica.

No incluye ejecución gráfica de lotes ni nuevas métricas científicas.

## Estructura

```text
src/gui/
├── __init__.py        # launch() perezoso y GuiController
├── controller.py      # configuración, estados, sesión, métricas y exportación (sin Qt)
├── controls.py        # paneles de configuración, simulación y visualización
├── window.py          # ventana principal, QTimer no bloqueante y eventos
├── visualization.py   # visor PyVista/PyVistaQt y controles visuales
├── metrics_panel.py   # métricas instantáneas y gráficas temporales (I3)
└── README.md
app.py                 # punto de entrada python app.py
tests/test_controller.py     # estados, avance, reset, métricas y exportación
tests/test_gui.py            # widgets, temporizadores y controles
tests/test_visualization.py  # visor 3D y correspondencia geometry/field
```

`src/experimentation/gui.py` conserva el punto de entrada histórico
`experimentation.launch()` como envoltorio perezoso de `gui.launch()`.

## Instalación y ejecución

```bash
python -m pip install -e ".[dev]"        # infraestructura y pruebas sin GUI
python -m pip install -e ".[gui]"        # PySide6 + PyVista + PyVistaQt
python app.py
```

- Si falta PySide6, `app.py` muestra la instrucción de instalación y termina
  con código distinto de cero.
- Si faltan PyVista/PyVistaQt, la configuración y la ejecución interactiva
  siguen disponibles y el panel central muestra un aviso de dependencias
  faltantes.
- La ejecución de terminal no importa PySide6, PyVista ni PyVistaQt.

## Flujo de uso

1. Ajustar la configuración en el panel izquierdo (el panel de ejecución está
   separado en su propio grupo).
2. Pulsar **«Preparar simulación»**: se valida con I2, se crea
   `SimulationSession` en `t = 0` y se muestra el campo inicial en el visor.
3. Usar los controles de ejecución:
   - **Iniciar**: comienza la evolución temporal (`Preparada → En ejecución`).
   - **Pausar**: detiene temporalmente sin modificar campo ni máscara
     (`En ejecución → Pausada`).
   - **Reanudar**: continúa desde el estado actual (`Pausada → En ejecución`).
   - **Avanzar paso**: ejecuta exactamente una iteración en estado `Preparada`
     o `Pausada`.
   - **Reiniciar**: llama a `SimulationSession.reset()` y recupera exactamente
     el campo y la máscara originales sin regenerar obstáculos.
   - **Velocidad**: `0.25×`, `0.5×`, `1×`, `2×`, `4×`. Modifica únicamente
     las iteraciones procesadas por tick de cálculo; nunca cambia
     `simulation.dt` ni la física.
   - **Exportar resultados**: habilitado solo en estado `Finalizada`; usa el
     exportador V0.3 y no sobrescribe directorios con resultados previos.
4. El panel derecho muestra métricas y gráficas; el panel inferior muestra
   estado, validaciones, dependencias y mensajes.

## Estados de la GUI

| Estado | Etiqueta | Controles de ejecución |
|---|---|---|
| `unprepared` | Sin preparar | Configuración editable; ejecución deshabilitada. |
| `prepared` | Preparada | Iniciar, Avanzar paso y Reiniciar habilitados; configuración editable (si cambia, la sesión se invalida). |
| `running` | En ejecución | Pausar y Reiniciar habilitados; pasos/velocidad según estado; parámetros físicos/geométricos bloqueados; controles visuales habilitados. |
| `paused` | Pausada | Reanudar, Avanzar paso y Reiniciar habilitados; parámetros bloqueados; controles visuales habilitados. |
| `finished` | Finalizada | Exportar y Reiniciar habilitados; configuración editable para iniciar otra preparación. |
| `error` | Error | Se informa el error; sin sesión activa o conservando la escena; configuración editable para corregir. |

El bloqueo de parámetros se aplica tanto en los widgets (`ConfigurationPanel.
set_editable`) como en `GuiController` (`RuntimeError` si se intenta modificar
en ejecución o pausa). El menú **Simulación → Descartar sesión** vuelve a
`Sin preparar` y limpia visor y métricas.

## Ejecución no bloqueante

- `QTimer` de cálculo (`compute_interval_ms`, 40 ms por defecto) llama a
  `GuiController.advance_running()`, que avanza
  `max(1, round(4 · velocidad))` iteraciones por tick.
- `QTimer` de renderizado (`render_interval_ms`, 50 ms por defecto) actualiza
  el visor y el panel de métricas a partir del último estado disponible.
- Frecuencia de cálculo y de renderizado son independientes; durante
  pausa/finalización los temporizadores se detienen.
- El visor reutiliza mallas y actores (`update_temperature`) sin reconstruir
  la escena ni restablecer la cámara; es posible rotar, cambiar opacidad,
  ocultar obstáculos y mover cortes XY/XZ/YZ durante ejecución o pausa.
- Se respetan los criterios de finalización de `SimulationSession`
  (`max_time`, homogenización o rango térmico si están activos).
- No se utiliza `QThread`: las mediciones con `QTimer` mantienen la interfaz
  responsiva para las mallas y bloqueos configurados.

## Panel de métricas (`metrics_panel.py`)

Valores mostrados (tomados de `get_current_metrics`, `get_metrics_summary` y
`get_history` de la sesión; la GUI no recalcula métricas):

- tiempo físico y tiempo máximo, iteración actual y total, progreso;
- temperaturas mínima, máxima y promedio en celdas libres;
- varianza espacial y gradiente térmico medio;
- estado de homogenización, tiempo de homogenización y difusividad efectiva
  (con `R²` si está disponible);
- gráficas temporales de varianza y gradiente reutilizando el historial de I3.

Los valores no disponibles se muestran como `—` o «No disponible», nunca como
cero. La actualización de las gráficas está limitada por
`graph_interval_s` (0.25 s por defecto), independientemente de la frecuencia
de actualización de las etiquetas.

## Exportación interactiva

`GuiController.export_results(output_dir)` solo funciona en estado
`Finalizada` y produce el contrato de salida V0.3 (`summary.csv`,
`timeseries.csv`, `configurations.json`, `metadata.json`,
`snapshots/<run_id>.npz`). Añade metadatos:

```json
{
  "execution_mode": "interactive",
  "interactive": true,
  "source": "gui_interactive",
  "official_batch": false,
  "gui_version": "0.7"
}
```

`origin` es `"experimental"` con componentes reales y `"synthetic"` con
dependencias provisionales; las notas indican que es una simulación
interactiva y, si aplica, que usa mocks/provisionales. La GUI no ofrece
sobrescritura: un directorio con resultados previos produce
`FileExistsError` y no se modifica.

## Configuración y visor 3D (V0.5/V0.6)

- Distribuciones `none/random/ordered/grouped`, densidad sincronizada
  slider/entrada numérica, semilla y tiempo máximo; opciones avanzadas
  colapsables `Nx/Ny/Nz` que conservan `dx`; resumen físico de solo lectura;
  carga/guardado JSON y restablecimiento a `configs/baseline.json`.
- Visor de celdas discretas con `ImageData` + celdas extraídas una vez, campo
  térmico `coolwarm` con escala fija inicial y barra en °C, obstáculos en
  malla/actor independiente sin temperatura física, ejes de orientación y
  dominio, y correspondencia exacta NumPy–PyVista mediante
  `ravel(order="F")`.
- Controles visuales: rotar/zoom/restablecer cámara, opacidad del campo,
  visibilidad de obstáculos y cortes XY/XZ/YZ con slider adaptado a la
  dimensión del eje normal (`XY` corta en Z, `XZ` en Y, `YZ` en X).
- Si se modifica la configuración tras preparar, la sesión se invalida y la
  escena anterior se marca como «Visualización desactualizada».
- Interfaz incremental del visor: `initialize_field`, `update_temperature`,
  `set_opacity`, `set_obstacles_visible`, `set_slice`, `show_full_domain`,
  `reset_camera`, `clear`, `rotate_camera`, `zoom_camera`.

### Dependencias reales y provisionales

Por defecto se usan I1 (`HeatSimulator`), I2 (`validate_config`) e I3
(`MetricsTracker`). Pueden inyectarse explícitamente `dependencies` (mocks de
`fixtures/`) en `GuiController`, `MainWindow` o `gui.launch`; la GUI identifica
las dependencias provisionales y advierte que no son evidencia física. No se
importan mocks silenciosamente desde `src/`.

### Validación interactiva vs. preflight oficial

«Validar configuración» delega en I2 mediante
`experimentation.validate_configuration`; no ejecuta
`experimentation.run_preflight` ni exige el plan oficial de 45 simulaciones.
El preflight estricto sigue siendo responsabilidad de la CLI
(`python -m experimentation --official`).

## Pruebas

```bash
python -m pytest tests/test_controller.py -q
python -m pytest tests/test_gui.py -q
python -m pytest tests/test_visualization.py -q
python -m pytest -q
```

Las pruebas de widgets requieren PySide6; las del visor requieren también
PyVista y PyVistaQt y se omiten con `pytest.importorskip` si faltan. En
entornos sin pantalla se usan `QT_QPA_PLATFORM=offscreen` y
`PYVISTA_OFF_SCREEN=true`.

Cobertura principal:

- estados y transiciones, pausa sin avance, paso único, finalización;
- velocidad independiente de `dt` y del paso temporal físico;
- reinicio exacto de campo/máscara sin regenerar obstáculos;
- bloqueo de configuración en ejecución/pausa y habilitación tras reiniciar o
  descartar;
- equivalencia numérica GUI vs. `run_experiment` con caso base,
  `random`, `ordered`, `grouped` y dominio rectangular;
- exportación interactiva, metadatos y no sobrescritura;
- temporizadores no bloqueantes, métricas/gráficas y conservación de cámara y
  cortes durante actualizaciones;
- formato de valores no disponibles y limitación de frecuencia de gráficas;
- pruebas heredadas de V0.5/V0.6 y ausencia de importación de librerías
  gráficas desde terminal.

## Comprobaciones manuales recomendadas

1. Ejecutar `python app.py`, preparar `baseline` e iniciar; verificar que la
   interfaz responde, que el tiempo/iteración avanzan y que se puede rotar,
   cambiar opacidad y usar cortes durante la ejecución.
2. Pausar y comprobar que tiempo/iteración no cambian; avanzar un paso y
   reanudar; dejar finalizar y comprobar la etiqueta `Finalizada`.
3. Cambiar velocidad entre `0.25×` y `4×` y comprobar que cambia el ritmo de
   avance sin cambiar el tiempo físico por iteración.
4. Reiniciar y verificar que reaparecen exactamente la región caliente inicial
   y la misma máscara de obstáculos.
5. Exportar a un directorio nuevo y revisar `metadata.json`; intentar exportar
   al mismo directorio y confirmar que no se sobrescribe.
6. Probar `random`, `ordered`, `grouped` y un dominio rectangular; repetir
   inicio/pausa/reanudación y observar las gráficas de varianza/gradiente y los
   valores de homogenización/difusividad efectiva.

## Limitaciones pendientes

- Sin ejecución gráfica de lotes experimentales (sigue en la CLI).
- Sin nuevas métricas científicas ni cambios al diseño experimental.
- La edición de parámetros internos (`dx`, `dt`, difusividad, temperaturas,
  tamaño de región caliente, umbrales) continúa realizándose en los JSON.
- La revisión visual OpenGL final requiere ejecución manual con pantalla real.
