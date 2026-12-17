# GUI de simulación interactiva (`src/gui/`) — Responsable: I4

## Objetivo

Interfaz gráfica V0.9 estable con **PySide6**, **PyVista** y **PyVistaQt** para
configurar, validar, inicializar y ejecutar de forma interactiva simulaciones
individuales, visualizar el campo térmico tridimensional y analizar métricas
temporales generadas por I3. La ejecución experimental por terminal no
requiere ninguna biblioteca gráfica.

V0.8 refinó presentación, capacidad de respuesta, rendimiento y robustez sin
cambiar el modelo científico ni añadir nuevas métricas. V0.9 consolida la
integración definitiva con los módulos reales I1–I5, los escenarios de
demostración en `configs/demo/`, la guía `docs/demonstration.md` y el informe
`results/readiness/final_integration_report.json`. No incluye ejecución
gráfica de lotes ni nuevas métricas científicas.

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

- `QTimer` de cálculo (`compute_interval_ms`, 40 ms por defecto) ejecuta bloques
  de `max(1, round(4 · velocidad))` iteraciones mediante
  `GuiController.advance_running(max_iterations=..., time_budget_s=...)`.
  El presupuesto de tiempo (`compute_time_budget_s`, 20 ms por defecto) corta
  el bloque entre pasos para no monopolizar el hilo de interfaz en mallas
  grandes; no omite registros ni cambia `dt`.
- `QTimer` de renderizado (`render_interval_ms`, 50 ms por defecto) actualiza
  el visor y el panel de métricas a partir del último estado disponible. Si un
  render tarda más que el intervalo base, el intervalo se adapta para dejar
  tiempo al bucle de eventos.
- Frecuencia de cálculo y de renderizado son independientes; durante
  pausa/finalización los temporizadores se detienen.
- Para matrices con `>= 250 000` celdas (`async_cell_threshold`), el bloque se
  ejecuta en un `QThread` interno (`_AdvanceThread`) que solo llama a
  `compute_advance_block`; la actualización de estado y de widgets se realiza
  siempre en el hilo principal. Pausar, reiniciar, descartar o cerrar durante
  un bloque en curso se atiende de forma segura (espera/deferido).
- El visor reutiliza mallas y actores (`update_temperature`) sin reconstruir
  la escena ni restablecer la cámara; es posible rotar, cambiar opacidad,
  ocultar obstáculos y mover cortes XY/XZ/YZ durante ejecución o pausa.
- Se respetan los criterios de finalización de `SimulationSession`
  (`max_time`, homogenización o rango térmico si están activos).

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
de actualización de las etiquetas. Las líneas se actualizan mediante blitting
de Matplotlib; el fondo (ejes/leyendas) solo se redibuja al cambiar las
escalas o al redimensionar. El panel puede colapsarse con el botón
**«Métricas»** del visor o **Ver → Mostrar panel de métricas** (`Ctrl+M`) para
ampliar el espacio de visualización.

## Refinamientos V0.8 (visual, rendimiento y robustez)

- **Interfaz:** panel de métricas compacto en cuadrícula con tipografía
  monoespaciada para valores numéricos, gráficas con rejilla, estilos
  consistentes de grupos/botones/mensajes, leyenda textual de color/obstáculos,
  barra de colores vertical y comportamiento redimensionable con panel de
  métricas en área desplazable y colapsable.
- **Visor térmico:** umbral adaptativo de bordes por celda
  (`EDGE_CELL_LIMIT = 150 000`, justificado por el coste medido en `100³`),
  leyenda de obstáculos independiente y preservación de cámara/cortes durante
  actualizaciones. No se modifican valores físicos ni la escala fija.
- **Rendimiento:** eliminación de copias redundantes de temperatura,
  extracción de valores libres mediante índices NumPy orden C precalculados,
  caché de información estática de sesión en `metrics_snapshot`, estado sin
  escaneos completos por fotograma, presupuesto de tiempo por tick, worker
  `QThread` solo para matrices grandes, render adaptativo y blitting de
  gráficas.
- **Robustez:** avisos no bloqueantes para mallas grandes (`>= 125 000` y
  `>= 1 000 000` celdas), manejo de fallos de inicialización/ejecución/exportación,
  liberación de referencias y cierre seguro durante ejecución, y protección
  contra acumulación de actores, temporizadores, listeners e historiales.
- **Mediciones:** ver `results/gui_benchmarks/README.md` y
  `benchmarks/benchmark_gui.py`. Resumen: fetch de temperatura `100³` de
  ~5.8 ms a ~2 ms, render `100³` de ~92 ms a ~60 ms (offscreen), actualización
  de gráficas con 2000 puntos de ~313 ms a ~29–37 ms con blitting, y p95 de
  latencia de interfaz en `100³` de ~366 ms (síncrono) a ~14 ms con worker;
  un paso individual de `100³` sigue costando ~0.17–0.21 s.

### Recomendaciones para matrices mayores

- `25³` (15 625 celdas): interactiva y fluida.
- `25×50×25` (31 250) y `50³` (125 000): interactivas con presupuesto de
  tiempo; el paso científico domina (~2 ms y ~15–17 ms respectivamente).
- `100³` (1 000 000): prueba de estrés; ~0.17–0.21 s por paso, ~558 MB de pico.
  El worker mantiene la interfaz mayormente responsiva, pero cada paso tarda
  más que el presupuesto; se recomienda reducir la resolución o usar cortes
  para trabajo interactivo prolongado.
- No se impone un límite máximo arbitrario de dimensiones; los avisos son
  informativos y se recomienda usar la CLI/lote para simulaciones muy grandes.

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
  gráficas desde terminal;
- V0.8: colapso/restauración del panel de métricas, avisos de malla grande,
  ruta `QThread` con pausa/reinicio, cierre durante ejecución, preparación/
  reinicio/descarte repetidos sin acumulación, blitting de gráficas, umbral de
  bordes y presupuesto de tiempo por bloque.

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
7. Colapsar y restaurar el panel de métricas con el botón **«Métricas»** y con
   `Ctrl+M`; redimensionar la ventana y comprobar que el visor conserva el
   espacio principal y las gráficas siguen legibles.
8. Introducir una malla `50³` o `100³` y comprobar el aviso informativo; en
   `100³` verificar que la ventana sigue respondiendo (pausa, cámara, cierre)
   aunque cada paso científico sea lento.

## Integración final V0.9 y demostración

- Escenarios reproducibles: `configs/demo/baseline.json`,
  `configs/demo/random.json`, `configs/demo/ordered.json` y
  `configs/demo/clustered.json` (mismas condiciones del plan oficial; densidad
  20 % con semilla 42 para `random`/`grouped`, `ordered` determinista).
- Secuencia de presentación paso a paso: `docs/demonstration.md`.
- Verificación automática reproducible con componentes reales (sin mocks):
  `python scripts/verify_final_integration.py --output results/readiness/final_integration_report.json --run-tests`.
  Comprueba I1–I5, demo en GUI offscreen, flujo GUI→exportación→I5,
  equivalencia numérica GUI/terminal, consistencia de `results/pilot_real`,
  preflight READY del plan oficial (sin ejecutar las 45 simulaciones) y
  aislamiento de la ejecución por terminal.
- Decisión registrada: **READY** (ver
  `results/readiness/final_integration_report.json`). La comprobación visual
  manual en pantalla real no se declara superada por el entorno automatizado y
  queda recomendada antes de exponer. El lote oficial de 45 no se ejecuta en
  esta etapa.

## Limitaciones pendientes (V1.0)

- Sin ejecución gráfica de lotes experimentales (sigue en la CLI).
- Sin nuevas métricas científicas ni cambios al diseño experimental.
- La edición de parámetros internos (`dx`, `dt`, difusividad, temperaturas,
  tamaño de región caliente, umbrales) continúa realizándose en los JSON.
- La revisión visual OpenGL final requiere ejecución manual con pantalla real.
- En `100³` un paso científico (~0.17–0.21 s) supera el presupuesto de 20 ms;
  el worker evita bloquear el bucle de eventos y la latencia p95 baja a ~14 ms,
  pero el bloqueo máximo (~0.34 s) corresponde a un paso en curso. Para mayor
  fluidez se recomienda ≤ `50³` o reducir la resolución/cortes.
- Los tiempos `render_cycle_ms` del benchmark offscreen incluyen eventos de
  pintado de Qt/VTK y son ruidosos; las decisiones de optimización se apoyan
  también en `temperature_fetch_ms`, `viewer_scene_ms`, gráficas y memoria.
