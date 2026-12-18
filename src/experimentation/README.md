# Módulo de experimentación y visualización (`src/experimentation/`) — Responsable: I4

## Objetivo del módulo

Configurar y ejecutar simulaciones individuales de difusión térmica usando los
componentes de I1 (`simulation`), I2 (`validation`) e I3 (`metrics`), exportar
resultados según `contracts/output_spec.md` y, en etapas posteriores,
implementar la visualización. Esta entrega corresponde a
**I4 V0.1 + V0.2 + V0.3 + V0.4 + V0.5 + V0.6 + V0.7 + V0.8 + V0.9**: gestión
de configuraciones, dependencias explícitas, ejecución individual incremental,
expansión dinámica del plan, ejecución secuencial por lotes con progreso,
exportación reproducible, preflight científico, CLI de terminal, GUI PySide6
de configuración/inicialización, visor tridimensional PyVista/PyVistaQt,
simulación interactiva no bloqueante con métricas/exportación, refinamiento
visual/de rendimiento/robustez e integración definitiva verificada con
escenarios demo y compatibilidad I5 (el paquete `src/gui/` tiene su propio
README). No incluye paralelismo, ejecución gráfica de lotes, nuevas métricas
científicas ni ejecuta automáticamente las 45 simulaciones oficiales.

## Estado de los módulos de los que depende I4

- **I1 — `src/simulation/`**: implementado. `HeatSimulator`,
  `generate_obstacles`, `central_hot_region` y `update_temperature` están
  disponibles, incluidas mallas rectangulares con celdas cúbicas y obstáculos.
- **I2 — `src/validation/`**: implementado. `validate_config`,
  `analytical_solution`, `calculate_rmse`, `check_energy_conservation`,
  `check_temperature_bounds`, `check_obstacle_insulation` y
  `run_convergence_study` están disponibles y verificados; la evidencia real de
  validación está en `results/validation/`.
- **I3 — `src/metrics/`**: implementado. `MetricsTracker` y las métricas
  espaciales/temporales están disponibles y se usan por defecto.

## Naturaleza del trabajo

Orquestación de software, manejo de archivos JSON/CSV/NPZ, inyección de
dependencias y preparación de una sesión incremental reutilizable por la futura
GUI. **La GUI no es necesaria para ejecutar simulaciones individuales.**

## Conocimientos necesarios

- Python (`pathlib`, `json`, CSV, `dataclasses`, NumPy).
- Diseño factorial y expansión de configuraciones.
- Inyección explícita de dependencias y pruebas con mocks.
- Matplotlib (solo para etapas posteriores de visualización).

## Alcance obligatorio de I4 V0.1

1. `configuration.py`: cargar, guardar y modificar configuraciones JSON sin
   mutar el original; obtener copias independientes de configuraciones
   predeterminadas; construir mallas `Nx × Ny × Nz` rectangulares con celdas
   cúbicas y coherencia física; delegar la validación en I2.
2. `dependencies.py`: centralizar la selección explícita de componentes reales,
   provisionales o combinaciones mixtas, identificando su origen.
3. `session.py`: `SimulationSession` para validar e inicializar, avanzar
   incrementalmente con `step(n=1)`, consultar estado/temperatura/obstáculos/
   tiempo/iteración/métricas, registrar métricas y snapshots por intervalo,
   detectar finalización, reiniciar completamente y recuperar resultados en
   memoria.
4. `runner.py`: `run_experiment(config, dependencies=None, ...)` ejecuta una
   sesión completa y devuelve `{"config", "summary", "timeseries",
   "snapshots"}`. Se mantiene compatibilidad con `simulator_cls`, `tracker_cls`
   y `validate_fn`, y con `run_experiment_batch`.
5. Mantener `expand_experiment_plan` (45 configuraciones, 13 escenarios) y
   `export_results` existentes; no modificar los parámetros del plan
   experimental oficial.
6. Mantener la lógica independiente de cualquier biblioteca gráfica.

## Alcance obligatorio de I4 V0.2

1. `expand_experiment_plan(plan)` en `configuration.py` (reexportado por
   `runner.py` y el paquete `experimentation`): interpreta dinámicamente el
   plan, admite planes reducidos/personalizados y genera configuraciones
   independientes con `run_id` único y reproducible.
2. `run_experiment_batch(plan, dependencies=None, ...)` en `runner.py`:
   expande el plan, resuelve dependencias una vez, ejecuta secuencialmente
   reutilizando `run_experiment`, informa progreso/estado y aísla errores
   individuales sin interrumpir el lote.
3. Separación estricta de resultados por ejecución y cumplimiento del contrato
   de salida; sin paralelismo ni ejecución de las 45 simulaciones físicas
   definitivas en pruebas.

## Alcance obligatorio de I4 V0.3

1. `exporter.py`: `export_results(results, output_dir, ...)` escribe
   `summary.csv`, `timeseries.csv`, `configurations.json`, `metadata.json` y
   `snapshots/<run_id>.npz` comprimido con `np.savez_compressed()`, sin mutar
   los resultados en memoria.
2. `metadata.json` registra versión de formato/esquema, unidades, origen y
   procedencia de dependencias (`dependencies`, `uses_provisional`, `all_real`).
   Los valores faltantes se escriben como campo vacío en CSV y `null` en JSON,
   nunca como ceros.
3. Protección contra sobrescritura accidental: por defecto se lanza
   `FileExistsError` si el directorio ya contiene resultados; `overwrite=True`
   debe solicitarse explícitamente.
4. Exportación progresiva opcional con `ProgressiveExporter` o
   `run_experiment_batch(..., export_dir=..., progressive_export=True)`, con
   opción `drop_snapshots_after_export=True` para no retener snapshots en
   memoria tras escribirlos.
5. `run_experiment` y `run_experiment_batch` pueden exportar opcionalmente sin
   dejar de funcionar sin archivos; las simulaciones fallidas se identifican en
   `summary.csv` (`status=failed`) y no generan snapshot.
6. Lote piloto exportado en `results/pilot/` y verificado con
   `analysis.load_results` (I5) sin modificar I5.

## Alcance obligatorio de I4 V0.4

1. `preflight.py`: `run_preflight(...)` verifica funcionalmente I1, I2, I3 e
   I5, el plan oficial (45 configuraciones / 13 escenarios), estabilidad,
   geometría e inicialización, resultados numéricos y archivos. Reutiliza
   `validate_config` y las comprobaciones/métricas existentes sin introducir
   fórmulas ni tolerancias nuevas. Estados: `PASS`, `WARNING`, `FAIL`,
   `NOT_CHECKED`; decisión global `READY`/`NOT_READY`.
2. `__main__.py`: CLI `python -m experimentation` con `--plan`, `--config`,
   `--pilot`, `--output`, `--official`, `--mocks`, `--check-only`,
   `--report-dir` y `--results-dir`. El modo oficial exige componentes reales,
   ejecuta el preflight y bloquea la ejecución si la decisión es `NOT_READY`.
3. Informes `results/readiness/readiness_report.json` y `.md` con
   descripción, estado, evidencia y responsable por comprobación.
4. Lote piloto de integración real en `results/pilot_real/` (7 simulaciones,
   sin repeticiones de benchmark) y compatibilidad con I5.
5. El preflight debe declarar `NOT_READY` y bloquear las 45 simulaciones
   oficiales ante cualquier incumplimiento crítico o dependencia provisional; con
   I2 completo y verificado el estado actual es `READY`.

## Alcance obligatorio de I4 V0.5 (GUI inicial)

La interfaz gráfica V0.5 vive en `src/gui/` y usa **PySide6 como dependencia
opcional** (`pip install -e ".[gui]"`); la ejecución por terminal no importa
bibliotecas gráficas. `app.py`, `experimentation.gui.launch()` y
`gui.launch()` abren la ventana si PySide6 está disponible o muestran un
mensaje de instalación en caso contrario. En V0.6 el extra `gui` incorpora
además PyVista y PyVistaQt para el visor tridimensional.

1. Ventana principal con panel izquierdo de configuración, panel central
   reservado para PyVista/PyVistaQt y panel inferior de estado/validaciones/
   mensajes, con `QSplitter` redimensionables y menú de cargar, guardar y
   restablecer.
2. Controles de distribución (`none`/`random`/`ordered`/`grouped`), densidad
   sincronizada slider+entrada numérica, semilla y tiempo máximo; controles
   deshabilitados/normalizados según la distribución.
3. Opciones avanzadas colapsables cerradas por defecto con `Nx`, `Ny`, `Nz`
   independientes que conservan `dx`, recalculan `domain_size` y muestran
   celdas totales y dimensiones físicas de solo lectura.
4. Resumen físico compacto de solo lectura (material, difusividad, `dt`,
   temperaturas y región caliente). Los parámetros internos no tienen controles
   editables y se preservan al cargar/modificar/guardar.
5. Validación interactiva mediante I2 (`validate_configuration`), distinta del
   preflight estricto oficial; preparación de `SimulationSession` sin avanzar
   tiempo, invalidación automática al modificar parámetros y consulta del campo
   inicial y máscara de obstáculos. Identificación visible de dependencias
   provisionales inyectadas explícitamente.
6. Sin renderizado 3D, animación, reproducción ni ejecución gráfica de lotes.

## Alcance obligatorio de I4 V0.6 (visualización tridimensional)

Se incorpora `src/gui/visualization.py` con PyVista y PyVistaQt como
dependencias opcionales del extra `gui` (`pip install -e ".[gui]"`). La
ejecución desde terminal no importa bibliotecas gráficas.

1. El panel central de la GUI reemplaza el marcador de posición por un visor
   PyVistaQt (`QtInteractor`) con mallas de celdas discretas: una malla
   `ImageData`/`UnstructuredGrid` para las celdas libres coloreadas por
   temperatura y otra independiente para los obstáculos (sin temperatura
   física ni barra de colores).
2. Barra de colores fija en °C basada en las temperaturas iniciales de las
   celdas libres, ejes de orientación/dominio y correspondencia exacta entre
   índices NumPy `(i, j, k)` y coordenadas PyVista `(x, y, z)` para dominios
   rectangulares.
3. Controles visuales separados de la configuración física: rotar/zoom/
   restablecer cámara, opacidad del campo, visibilidad de obstáculos y cortes
   internos XY/XZ/YZ con slider adaptado a la dimensión del eje normal.
   Modificarlos no invalida la sesión.
4. «Preparar simulación» construye/actualiza la escena con el campo inicial y
   la máscara; si cambia la configuración se marca la escena anterior como
   desactualizada hasta preparar una nueva sesión.
5. Interfaz incremental preparada para V0.7: `initialize_field`,
   `update_temperature`, `set_opacity`, `set_obstacles_visible`, `set_slice`,
   `show_full_domain`, `reset_camera`, `clear`. `update_temperature` reutiliza
   geometría y actores, conserva la escala y no restablece la cámara. La
   preparación repetida no acumula objetos gráficos.
6. Sin reproducción continua, pausa/reanudación, velocidad, gráficas dinámicas
   ni ejecución gráfica de lotes.

## Alcance obligatorio de I4 V0.7 (simulación interactiva)

1. `GuiController` añade una máquina de estados explícita (`Sin preparar`,
   `Preparada`, `En ejecución`, `Pausada`, `Finalizada`, `Error`) con
   `start`, `pause`, `resume`, `step_once`, `advance_running`, `reset`,
   `discard_session` y `set_speed`. La velocidad (`0.25×`–`4×`) cambia solo
   las iteraciones por tick de cálculo, nunca `dt`.
2. La ventana ejecuta bloques pequeños con `QTimer` no bloqueante y
   temporizadores separados de cálculo y renderizado; durante ejecución y
   pausa se puede interactuar con cámara, opacidad, obstáculos y cortes. El
   visor reutiliza mallas/actores y conserva la cámara.
3. Los parámetros físicos/geométricos se bloquean durante ejecución o pausa
   (widgets y controlador) y se habilitan tras reiniciar o descartar.
   `SimulationSession.reset()` recupera exactamente campo y máscara iniciales
   sin regenerar obstáculos.
4. `metrics_panel.py` muestra tiempo, iteración, progreso, temperaturas,
   varianza, gradiente, homogenización, tiempo de homogenización y difusividad
   efectiva a partir de I3, con gráficas temporales de varianza/gradiente y
   frecuencia de actualización limitada. Los valores no disponibles no se
   representan como cero.
5. Exportación de simulaciones finalizadas mediante el exportador V0.3, con
   `execution_mode="interactive"`, `interactive=true`,
   `source="gui_interactive"`, `official_batch=false` en `metadata.json`,
   `origin` experimental o synthetic según dependencias y sin sobrescritura por
   defecto.
6. Pruebas nuevas de controlador, temporizadores, métricas, exportación,
   equivalencia numérica GUI/terminal, distribuciones de obstáculos y dominio
   rectangular.

## Alcance obligatorio de I4 V0.8 (refinamiento visual, rendimiento y robustez)

1. Refinamiento visual de la GUI: panel de métricas compacto y colapsable
   (`Ctrl+M`/botón «Métricas»), estilos consistentes, leyenda de obstáculos,
   barra de colores vertical, gráficas con rejilla y visor como elemento
   principal redimensionable.
2. Optimizaciones de rendimiento sin cambiar el modelo científico: menos copias
   de temperatura, índices orden C precalculados en el visor, caché de
   información estática de sesión, umbral de bordes para mallas masivas,
   render adaptativo, bloques con presupuesto de tiempo (20 ms), worker
   `QThread` opcional para matrices `>= 250 000` celdas y blitting de
   Matplotlib para las gráficas dinámicas.
3. Robustez: avisos de mallas grandes, manejo de fallos de
   inicialización/ejecución/exportación, liberación de recursos al cerrar,
   cierre seguro durante ejecución y ausencia de acumulación de actores,
   temporizadores, listeners o historiales.
4. Benchmark reproducible `benchmarks/benchmark_gui.py` con mediciones
   separadas en `results/gui_benchmarks/` para `25³`, `50³`, `25×50×25` y
   `100³` (estrés opcional), incluyendo memoria y gráficas de 2000 puntos.
5. Sin nuevas métricas científicas, algoritmos, lotes gráficos ni cambios a
   resultados experimentales oficiales.

## Alcance obligatorio de I4 V0.9 (integración definitiva)

1. Escenarios demo reproducibles en `configs/demo/` (`baseline`, `random`,
   `ordered`, `clustered`) con las condiciones físicas y numéricas del plan
   oficial y semillas verificadas (42 para `random`/`grouped` 20 %).
2. Guía de presentación `docs/demonstration.md` y verificador reproducible
   `scripts/verify_final_integration.py`, que genera
   `results/readiness/final_integration_report.json`.
3. Evidencia de integración real: I1–I3 e I5 funcionales, GUI sin mocks,
   flujo GUI→exportación→I5, equivalencia numérica GUI/terminal, consistencia
   de `results/pilot_real` con los módulos actuales, preflight `READY` del
   plan oficial (sin ejecutar las 45 simulaciones) y aislamiento de librerías
   gráficas en terminal.
4. Decisión final `READY` registrada con bloqueos vacíos y limitaciones para
   V1.0 (lote oficial de 45 no ejecutado, comprobación visual manual pendiente
   en pantalla real, recomendación de hasta `50³` para interacción fluida).

## Arquitectura

```text
src/experimentation/
├── configuration.py   # configuración, geometría de mallas y expansión del plan
├── dependencies.py    # selección explícita de componentes reales/mocks
├── session.py         # SimulationSession incremental y resultados en memoria
├── runner.py          # run_experiment, run_experiment_batch, ejecución/exportación
├── exporter.py        # exportación CSV/JSON/NPZ y ProgressiveExporter
├── preflight.py       # verificación de preparación experimental
├── __main__.py        # CLI python -m experimentation
├── visualization.py   # plantillas estáticas de gráficas de análisis
└── gui.py             # envoltorio perezoso de gui.launch()

src/gui/
├── __init__.py        # launch() perezoso y GuiController
├── controller.py      # configuración, estados, SimulationSession, métricas y exportación
├── controls.py        # paneles de configuración, ejecución y visualización
├── visualization.py   # visor 3D PyVista/PyVistaQt y panel central
├── metrics_panel.py   # métricas y gráficas temporales de I3
├── window.py          # ventana principal, QTimer y eventos
└── README.md
```

Pruebas específicas:

```text
tests/
├── test_configuration.py
├── test_session.py
├── test_runner.py
├── test_exporter.py
├── test_preflight.py
├── test_cli.py
├── test_controller.py
├── test_gui.py
├── test_visualization.py
└── test_integration.py
```

## Interfaces públicas

### Configuración (`configuration.py`)

```python
load_config(path) -> dict
save_config(config, path) -> Path
get_default_config(name="baseline", *, configs_dir=None) -> dict
# alias: default_config, load_default_config, get_default_configs
update_config(config, updates) -> dict
modify_config(config, updates=None, **kwargs) -> dict
set_nested_value(config, path, value) -> dict
set_grid(config, grid_shape=None, *, dx=None, domain_size=None, nx=None, ny=None, nz=None) -> dict
set_resolution(config, nx=None, ny=None, nz=None, *, dx=None, grid_shape=None) -> dict
resize_grid(config, nx, ny, nz, *, dx=None) -> dict
set_domain_size(config, domain_size, *, grid_shape=None, dx=None) -> dict
validate_configuration(config, validate_fn=None) -> dict
expand_experiment_plan(plan) -> list[dict]
```

- `update_config` admite rutas con punto (`"simulation.dt"`) y objetos
  anidados; siempre devuelve una copia nueva.
- `set_grid`/`set_resolution` conservan `dx` salvo que se indique otro; al
  indicar `domain_size` verifican celdas cúbicas. Ejemplo rectangular:
  `set_resolution(base, 9, 12, 15, dx=0.001)` produce
  `domain_size = [0.009, 0.012, 0.015]`.
- `validate_configuration` delega en `validation.validate_config` (I2) o en el
  validador inyectado; no duplica reglas físicas.
- `expand_experiment_plan` lee dinámicamente `base` y `design` del plan: no hay
  45 configuraciones codificadas. Admite `baseline.enabled`, densidades
  personalizadas, distribuciones con `repetitions`/`seeds` distintos y
  semillas `null` para `ordered`. Cada configuración es una copia profunda
  independiente con claves ordenadas según el contrato de entrada.
  Para el plan oficial genera **45 configuraciones en 13 escenarios**:
  `baseline` sin obstáculos; `random` 5 semillas (42–46) × 4 densidades = 20;
  `ordered` determinista sin semilla × 4 = 4; `grouped` 5 semillas (42–46) ×
  4 = 20. Nombres: `baseline`, `random_<dd>_seed<semilla>`,
  `ordered_<dd>`, `grouped_<dd>_seed<semilla>`.

### Dependencias (`dependencies.py`)

```python
@dataclass(frozen=True)
class ExperimentDependencies:
    simulator_cls: Any = None
    tracker_cls: Any = None
    validate_fn: Any = None

resolve_dependencies(dependencies=None, *, simulator_cls=None,
                     tracker_cls=None, validate_fn=None) -> ExperimentDependencies
default_real_dependencies() -> ExperimentDependencies
describe_dependencies(dependencies=None, **overrides) -> dict
```

`resolve_dependencies` acepta `ExperimentDependencies`, un diccionario con
claves `simulator`/`simulator_cls`, `tracker`/`tracker_cls` y
`validator`/`validate_fn`/`validation`, o `None` (todos reales). Los campos
`None` se completan con la implementación real correspondiente. El resultado
expone `component_origins` (`simulation`/`metrics`/`validation` →
`real`/`provisional`/`injected`), `uses_provisional`, `is_provisional`,
`all_real` y `describe()`.

### Sesión incremental (`session.py`)

```python
class SimulationSession:
    def __init__(self, config, dependencies=None, *,
                 simulator_cls=None, tracker_cls=None, validate_fn=None): ...
    def step(self, n=1) -> None: ...
    def run_to_completion(self) -> None: ...   # alias: run()
    def get_temperature(self) -> np.ndarray: ...
    def get_obstacles(self) -> np.ndarray: ...
    def get_time(self) -> float: ...
    def get_iteration(self) -> int: ...
    def get_current_metrics(self) -> dict | None: ...
    def get_history/get_timeseries(self) -> list[dict]: ...
    def get_snapshots(self) -> dict | None: ...
    def get_state(self) -> dict: ...
    def get_summary(self) -> dict: ...
    def get_results(self) -> dict: ...
    def reset(self) -> None: ...
```

Propiedades: `iteration`, `time`, `is_finished`/`finished`, `finish_reason`,
`simulator`, `tracker`, `uses_provisional`, `dependency_info`.

Comportamiento:

- Valida la configuración con `validate_fn` antes de construir simulador y
  tracker; configuración inválida lanza `ConfigurationError` (subclase de
  `ValueError`).
- Registra siempre `iteration = 0`, `time = 0.0` y el estado final.
- Las métricas se registran cada `evaluation.metric_interval_steps` y en el
  estado final si no coincide con el intervalo.
- Los snapshots se capturan en iteración 0, cada
  `evaluation.snapshot_interval_steps` y en el estado final si no coincide; con
  `snapshot_interval_steps = null` no hay snapshots (`None`).
- `step(n)` no supera `simulation.max_time`; `max_steps =
  floor(max_time / dt + 1e-9)`. Un contador entero de iteraciones sigue el
  avance.
- Con `stop_on_homogenization = true` se detiene cuando la varianza registrada
  es `<= homogenization_threshold` o, si está definido, cuando el rango
  térmico (`max - min`) es `<= temperature_range_threshold`. El motivo queda en
  `finish_reason` (`homogenization`, `thermal_range` o `max_time`).
- `reset()` reinicia simulador, tracker, snapshots, contadores y vuelve a
  registrar el estado inicial; no modifica la configuración ni las
  dependencias.

### Ejecutor (`runner.py`)

```python
# expand_experiment_plan se importa desde configuration.py y se reexporta aquí
expand_experiment_plan(plan) -> list[dict]
run_experiment(config, dependencies=None, *,
               simulator_cls=None, tracker_cls=None, validate_fn=None,
               export_dir=None, output_dir=None, export_origin="experimental",
               export_metadata=None, overwrite_export=False) -> dict
run_experiment_batch(plan, dependencies=None, *,
                     simulator_cls=None, tracker_cls=None,
                     validate_fn=None, progress_callback=None,
                     verbose=True,
                     export_dir=None, output_dir=None,
                     export_origin="experimental", export_metadata=None,
                     progressive_export=False, overwrite_export=False,
                     drop_snapshots_after_export=False) -> list[dict]
```

`run_experiment_batch` expande el plan maestro (o acepta una lista de
configuraciones), resuelve las dependencias una sola vez y ejecuta
secuencialmente cada configuración mediante `run_experiment`. Devuelve una
lista de resultados independientes con el mismo contrato que
`run_experiment`; cada uno conserva su `config`, `summary`, `timeseries` y
`snapshots`. Un fallo de validación o ejecución queda registrado en el
resultado correspondiente (`summary["status"] == "failed"` y clave `error`)
sin interrumpir el resto del lote.

- `verbose=True` (por defecto) imprime la procedencia de componentes, una línea
  `[i/total] run_id: completed|failed` por ejecución y el recuento final de
  completados/fallidos. Use `verbose=False` para silenciar la salida.
- `progress_callback(event)` se invoca tras cada ejecución con un diccionario:
  `index` (1-based), `zero_based_index`, `total`, `run_id`, `status`,
  `completed`, `failed` (acumulados), `result`, `error`, `elapsed` (s) y
  `dependencies` (`describe()` con orígenes real/provisional y módulos). Este
  mecanismo no depende de bibliotecas gráficas y sirve para futuras GUIs.
- La ejecución es estrictamente secuencial; no hay paralelismo.
- `export_dir` (alias `output_dir`) exporta el lote al finalizar; con
  `progressive_export=True` se usa `ProgressiveExporter` para escribir cada
  resultado al terminar su simulación. `drop_snapshots_after_export=True` libera
  los snapshots de los resultados devueltos en memoria (ya quedaron en NPZ).
  `metadata.json` incluye la procedencia real/provisional y el recuento del
  lote (`batch`). Si no se indica directorio, no se escribe ningún archivo.

`run_experiment` usa internamente `SimulationSession`. Devuelve:

```python
{
    "config": dict,
    "summary": dict,          # columnas de summary.csv
    "timeseries": list[dict], # columnas de timeseries.csv
    "snapshots": {            # o None si snapshot_interval_steps es null
        "temperature": np.ndarray,  # (n_snapshots, nx, ny, nz) float64
        "mask": np.ndarray,         # (nx, ny, nz) bool
        "times": np.ndarray,        # (n_snapshots,) float64
        "iterations": np.ndarray,   # (n_snapshots,) int64
    } | None,
}
```

Si la validación falla o la ejecución lanza una excepción, no se oculta el
error: retorna `summary["status"] == "failed"`, `timeseries == []`,
`snapshots is None` y una clave adicional `"error"` con el detalle. No hay
sustitución automática por mocks.

## Flujo de experimentación

1. Cargar `configs/experiment_plan.json`.
2. `configs = expand_experiment_plan(plan)` → 45 configuraciones individuales.
3. Ejecutar con los componentes reales:

   ```python
   import json
   from pathlib import Path
   from experimentation import expand_experiment_plan, run_experiment_batch, export_results

   plan = json.loads(Path("configs/experiment_plan.json").read_text(encoding="utf-8"))
   configs = expand_experiment_plan(plan)
   print(len(configs), len({c["run_id"] for c in configs}))  # 45 45

   results = run_experiment_batch(plan)
   export_results(results, "results/experiments/real/factorial", origin="experimental")
   ```

   Para pruebas de infraestructura pueden inyectarse explícitamente los mocks de
   `fixtures/` como se documenta en [`fixtures/README.md`](../../fixtures/README.md).

4. También puede ejecutarse desde terminal:

   ```bash
   # Simulación individual
   python -m experimentation --config configs/baseline.json --output results/baseline

   # Lote oficial (requiere preflight READY)
   python -m experimentation --plan configs/experiment_plan.json \
       --output results/official --official
   ```

5. `export_results` escribe `summary.csv`, `timeseries.csv`,
   `configurations.json`, `metadata.json` y `snapshots/<run_id>.npz` según
   [`contracts/output_spec.md`](../../contracts/output_spec.md).

### Exportación (`exporter.py`)

```python
export_results(results, output_dir, origin="experimental", metadata=None, *,
               overwrite=False, dependency_info=None, dependencies=None) -> dict[str, Path]
ensure_output_available(output_dir, *, overwrite=False) -> None

class ProgressiveExporter:
    def __init__(self, output_dir, *, origin="experimental", metadata=None,
                 overwrite=False, dependency_info=None, dependencies=None): ...
    def export_result(self, result) -> None: ...
    def finalize(self, metadata=None) -> dict[str, Path]: ...
    def paths(self) -> dict[str, Path]: ...
```

Acepta un resultado individual o una lista (lote). Reglas principales:

- Escribe `summary.csv` (columnas de `SUMMARY_COLUMNS`), `timeseries.csv`
  (`TIMESERIES_COLUMNS`), `configurations.json`, `metadata.json` y
  `snapshots/<run_id>.npz` (`temperature` float64, `mask` bool, `times`
  float64, `iterations` int64) mediante `np.savez_compressed()`.
- Valida `run_id` únicos/seguros, `status` en `{completed, failed}`, tipos de
  `timeseries` y dimensiones de snapshots antes de escribir; no muta los
  resultados de entrada.
- Valores ausentes: campo vacío en CSV y `null` en JSON; booleanos
  `true`/`false` en minúscula; UTF-8 con fin de línea `\n`.
- Resultados fallidos aparecen en `summary.csv` con `status=failed`, sin filas
  de `timeseries.csv` y sin archivo NPZ.
- `metadata.json` incluye `origin` (`experimental`/`synthetic`), `units`,
  `snapshot_keys`, `dependencies` (componentes, orígenes, `uses_provisional`,
  `all_real`) y `uses_provisional`. Con `origin="synthetic"` o con componentes
  provisionales, `notes` advierte explícitamente que no son evidencia física.
- **Sin sobrescritura accidental:** `export_results` y `ProgressiveExporter`
  lanzan `FileExistsError` si el directorio ya contiene `summary.csv`,
  `timeseries.csv`, `configurations.json`, `metadata.json` o archivos en
  `snapshots/`; `overwrite=True` reemplaza explícitamente los archivos.
- La exportación es opcional para el ejecutor; si falla la exportación, el
  error se propaga y no se silencia.

Ejemplo de exportación individual y por lotes:

```python
import json
from pathlib import Path
from experimentation import export_results, get_default_config, run_experiment, run_experiment_batch

result = run_experiment(get_default_config("pilot"))
export_results(result, "results/experiments/real/pilot_single", origin="experimental")

plan = json.loads(Path("configs/experiment_plan.json").read_text(encoding="utf-8"))
results = run_experiment_batch(
    plan,  # plan maestro o lista/plan reducido
    export_dir="results/experiments/real/factorial",
    export_origin="experimental",
    progressive_export=True,
    drop_snapshots_after_export=True,
)
```

### Preflight y CLI (`preflight.py`, `__main__.py`)

```python
run_preflight(plan=None, *, config=None, dependencies=None, use_mocks=False,
              mode="official", results_dir=None, output_dir=None) -> dict
is_ready(report) -> bool
write_readiness_report(report, output_dir) -> dict[str, Path]
format_readiness_markdown(report) -> str
```

El informe estructurado contiene `decision`, `summary` (conteos por estado),
`blocking_checks`, `dependencies`, `code_version`, `environment` y `checks`;
cada comprobación incluye `id`, `category`, `description`, `status`, `evidence`,
`responsible` y `critical`. El informe Markdown presenta la misma información
en tablas legibles.

Comandos de terminal (desde la raíz del repositorio):

```bash
# Verificar preparación para el plan oficial (escribe results/readiness/)
python -m experimentation --plan configs/experiment_plan.json --check-only

# Verificar incluyendo integridad de un directorio exportado
python -m experimentation --plan configs/experiment_plan.json --check-only \
    --results-dir results/pilot_real

# Ejecutar una simulación individual (modo desarrollo)
python -m experimentation --config configs/baseline.json --output results/baseline

# Ejecutar una configuración individual con mocks explícitos (provisional)
python -m experimentation --config configs/pilot.json --output results/pilot_dev --mocks

# Ejecutar el lote piloto de 7 simulaciones (V0.2.1) con dependencias reales
python -m experimentation --pilot --output results/pilot_real

# Ejecutar el lote oficial (bloqueado hasta que el preflight sea READY)
python -m experimentation --plan configs/experiment_plan.json \
    --output results/official --official
```

Notas de adaptación al repositorio: `configs/pilot.json` es una configuración
individual; `--plan` la acepta como una sola simulación, mientras que el lote
piloto de 7 simulaciones se lanza con `--pilot`. El modo `--official` exige
componentes reales (rechaza `--mocks`), ejecuta el preflight y no escribe
resultados si la decisión es `NOT_READY`. El modo de desarrollo puede usar
`--mocks`, en cuyo caso la exportación usa `origin="synthetic"`,
`uses_provisional=True` y notas explícitas de resultados provisionales.

Criterios de preparación (`contracts/` y módulos existentes):

- **Dependencias**: I1 funcional; I2 con `validate_config`, solución analítica,
  RMSE, conservación, límites, aislamiento y convergencia ejecutables y
  superadas; I3 con métricas verificadas contra fixtures; I5 compatible;
  interfaces comprobadas con una simulación real de humo; ausencia de mocks en
  modo oficial.
- **Configuración**: 45 configuraciones / 13 escenarios, IDs únicos, semillas
  42–46, parámetros físicos y frontera adiabática consistentes, estabilidad vía
  `validate_config`, coherencia `domain_size/grid_shape/dx`, umbrales/horizonte/
  intervalos y ventana de ajuste `null` (WARNING permitido).
- **Geometría**: campo/máscara coherentes, región caliente protegida, densidad
  objetivo exacta, reproducibilidad de máscaras, consistencia de exceso térmico
  inicial e identificación de regiones libres desconectadas (WARNING si no hay
  política contractual que las regule).
- **Resultados numéricos**: finitud, conservación/límites/aislamiento mediante
  funciones de I2 (si no existen → `FAIL` de disponibilidad y `NOT_CHECKED` en
  resultados), varianza/gradiente no negativos, consistencia de homogenización
  y difusividad efectiva, tratamiento de no homogenizadas y reproducibilidad
  estocástica. No alcanzar homogenización o no estimar `D_eff` no invalida una
  simulación.
- **Archivos**: exportación/reimportación, NPZ comprimido, estados inicial/final,
  orden de tiempos/iteraciones e intervalos, columnas/unidades compatibles I5,
  correspondencia con snapshots, comparación del caso base con
  `reference_field`, espacio libre, salida accesible y versión de código.

Estado actual del repositorio: **READY**. I2 está completo y el preflight
ejecuta funcionalmente `validate_config`, `analytical_solution`,
`calculate_rmse`, conservación, límites, aislamiento (incluida
`validation.scenarios.isolation_study`) y convergencia; las comprobaciones
críticas pasan. Quedan dos WARNING no bloqueantes: `plan.fit_window` (`null`,
sin `D_eff`) y `geom.connectivity` (29 configuraciones con más de un componente
libre, sin política contractual de rechazo). El informe actualizado está en
`results/readiness/`.

## Uso explícito de componentes reales y provisionales

- **Todos reales (por defecto):** omitir `dependencies` y argumentos de
  inyección. Se importan perezosamente `simulation.HeatSimulator`,
  `metrics.MetricsTracker` y `validation.validate_config`.
- **Todos provisionales (mocks de `fixtures/`):** los mocks viven fuera de
  `src/` y se inyectan explícitamente:

  ```python
  import sys
  sys.path.insert(0, "fixtures")
  from mock_simulator import MockHeatSimulator
  from mock_metrics import MockMetricsTracker
  from mock_validation import mock_validate_config
  from experimentation import ExperimentDependencies, run_experiment

  deps = ExperimentDependencies(
      simulator_cls=MockHeatSimulator,
      tracker_cls=MockMetricsTracker,
      validate_fn=mock_validate_config,
  )
  result = run_experiment(config, dependencies=deps)
  print(deps.describe())  # origins -> provisional, uses_provisional=True
  ```

- **Combinación mixta:** construir `ExperimentDependencies` dejando en `None`
  los componentes que deben ser reales. Por ejemplo, simulador mock con
  validación y métricas reales:

  ```python
  deps = ExperimentDependencies(
      simulator_cls=MockHeatSimulator,
      tracker_cls=None,   # MetricsTracker real
      validate_fn=None,   # validate_config real de I2
  )
  ```

  `resolve_dependencies(...).describe()` / `session.dependency_info` indican
  explícitamente qué componente es `real`, `provisional` o `injected`. Al
  exportar resultados provisionales use `origin="synthetic"` y un directorio
  separado; nunca se presentan como resultados físicos.

## Ejemplo reproducible con el caso base

```python
from experimentation import (
    SimulationSession,
    get_default_config,
    save_config,
    update_config,
)

# Caso base sin obstáculos (configs/baseline.json), copia independiente.
base = get_default_config("baseline")

# Para una comprobación rápida se acorta el horizonte; quite este update para
# ejecutar el horizonte completo de 2 s (2000 pasos).
quick = update_config(base, {"simulation.max_time": 0.01})

session = SimulationSession(quick)
while not session.is_finished:
    session.step(2)
    state = session.get_state()
    print(state["iteration"], state["time"], state["temperature"].max())

results = session.get_results()
print(results["summary"]["status"])        # completed
print(results["summary"]["final_time"])    # 0.01
print(len(results["timeseries"]))          # 11 registros (0..10)

# Guardar la configuración usada (la original no se modifica).
save_config(session.config, "results/experiments/real/baseline_quick.json")
```

## Ejemplo reproducible de ejecución por lotes con plan personalizado

El siguiente ejemplo usa un plan reducido (1 densidad, 1 semilla por
distribución estocástica, horizonte corto) con mocks explícitos para verificar
el flujo sin ejecutar las 45 simulaciones definitivas. Para usar componentes
reales basta omitir `dependencies`.

```python
import copy
import json
from pathlib import Path

from experimentation import (
    ExperimentDependencies,
    expand_experiment_plan,
    run_experiment_batch,
)

# Mocks explícitos desde fixtures/; nunca se importan automáticamente desde src/.
import sys
sys.path.insert(0, "fixtures")
from mock_simulator import MockHeatSimulator
from mock_metrics import MockMetricsTracker
from mock_validation import mock_validate_config

plan = json.loads(Path("configs/experiment_plan.json").read_text(encoding="utf-8"))
plan = copy.deepcopy(plan)
plan["base"]["domain"] = {"domain_size": [0.009, 0.009, 0.009], "grid_shape": [9, 9, 9]}
plan["base"]["initial_conditions"]["hot_region_size"] = [0.003, 0.003, 0.003]
plan["base"]["simulation"]["max_time"] = 0.01
plan["design"] = {
    "baseline": {"enabled": True, "run_id": "baseline", "experiment_id": "baseline"},
    "densities": [0.10],
    "distributions": [
        {"name": "random", "repetitions": 2, "seeds": [42, 43]},
        {"name": "ordered", "repetitions": 1, "seeds": [None]},
        {"name": "grouped", "repetitions": 2, "seeds": [42, 43]},
    ],
}

configs = expand_experiment_plan(plan)
print([config["run_id"] for config in configs])  # 6 configuraciones en este plan

deps = ExperimentDependencies(
    simulator_cls=MockHeatSimulator,
    tracker_cls=MockMetricsTracker,
    validate_fn=mock_validate_config,
)

def on_progress(event):
    print(
        f"Progreso {event['index']}/{event['total']}: "
        f"{event['run_id']} -> {event['status']} "
        f"(ok={event['completed']}, fallidos={event['failed']})"
    )

results = run_experiment_batch(
    plan,
    dependencies=deps,
    progress_callback=on_progress,
    verbose=False,
)
completed = [r["summary"]["run_id"] for r in results if r["summary"]["status"] == "completed"]
failed = [r["summary"]["run_id"] for r in results if r["summary"]["status"] == "failed"]
print("Completados:", completed)
print("Fallidos:", failed)
print("Provisional:", deps.describe()["uses_provisional"])  # True con mocks
```

Para un plan personalizado basta variar `design` (`baseline.enabled`,
`densities`, `distributions` con `repetitions` y `seeds`); el generador no
depende de una lista fija de configuraciones.

## Datos de prueba disponibles

- `configs/experiment_plan.json`: plan maestro de 45 ejecuciones (13
  escenarios); no se modifican sus parámetros.
- `configs/baseline.json`: caso base sin obstáculos.
- `configs/pilot.json`: configuración reducida (9³, 50 pasos) para pruebas
  rápidas.
- `configs/validation.json`: configuraciones estable/inestable y convergencia.
- `fixtures/mock_simulator.py`, `mock_metrics.py`, `mock_validation.py`.
- `fixtures/sample_*.csv/json/npz`: datos sintéticos para exportación y
  análisis (no evidencia física).

## Lotes piloto exportados (`results/pilot/` y `results/pilot_real/`)

`results/pilot/` contiene el piloto de V0.3. `results/pilot_real/` contiene el
lote piloto de integración V0.4: las mismas 7 simulaciones (baseline,
`random`/`ordered`/`grouped` a 5 % y 30 %, semilla 42 en estocásticas) usando
exclusivamente los componentes reales disponibles (I1, I3 y `validate_config`
de I2), sin repeticiones de rendimiento, exportación progresiva,
`origin="experimental"`, `uses_provisional=False`, `all_real=True`,
`is_definitive=False` y nota explícita de piloto no definitivo. Incluye 7
filas en `summary.csv`, 14 007 filas en `timeseries.csv`, 7 configuraciones y
7 snapshots NPZ; se verificó la reproducibilidad estocástica y la comparación
del caso base con `reference_field` (media/varianza/gradiente iniciales
20.48 / 28.5696 / 200). Las diferencias de acabado/registro respecto de la
segunda entrega se justifican porque el flujo oficial usa
`stop_on_homogenization=false`, `metric_interval_steps=1` y
`snapshot_interval_steps=50`, mientras la segunda entrega detenía por rango
< 0.5 °C y no registraba todas las iteraciones.

Verificación de compatibilidad con I5 sin modificar su código:

```python
from analysis import load_results, calculate_statistics, generate_comparison_tables
loaded = load_results("results/pilot")
assert loaded["summary"].shape[0] == 7
assert loaded["timeseries"].shape[0] == 7 * 2001
assert len(loaded["configurations"]) == 7
stats = calculate_statistics(loaded["summary"])
tables = generate_comparison_tables(loaded["summary"])
```

## Instrucciones de ejecución y pruebas

```bash
python -m pytest tests/test_preflight.py tests/test_cli.py -q
python -m pytest -q
python -m experimentation --plan configs/experiment_plan.json --check-only
python -m pip install -e ".[gui]"   # PySide6 + PyVista + PyVistaQt (opcional)
python app.py   # abre la GUI V0.7 de simulación interactiva
```

## Limitaciones e incompatibilidades pendientes

- **Regiones libres desconectadas:** 29 configuraciones del plan oficial
  presentan más de un componente libre según el análisis de conectividad; los
  contratos no definen una política de aceptación/rechazo, por lo que se emite
  WARNING (no bloquea el preflight `READY`) y conviene acuerdo del equipo.
- **Ventana de difusividad:** el plan mantiene
  `effective_diffusivity_fit_window = null`; no se estima `D_eff` (WARNING no
  bloqueante permitido por el contrato de I3).
- **Visualización/GUI:** `src/experimentation/visualization.py` contiene las
  plantillas estáticas de gráficas de análisis; el visor 3D interactivo y la
  simulación interactiva viven en `src/gui/` con PySide6/PyVista/PyVistaQt
  (V0.6–V0.8). La GUI permite configurar, validar, preparar sesiones,
  visualizar el campo y obstáculos, ejecutar/pausar/reanudar/avanzar/reiniciar,
  consultar métricas y gráficas optimizadas de I3 y exportar resultados
  interactivos sin sobrescritura; incluye worker `QThread` opcional y
  presupuesto de tiempo para matrices grandes. No incluye ejecución gráfica de
  lotes ni nuevas métricas científicas. PySide6, PyVista y PyVistaQt son
  opcionales; las pruebas de widgets/visor se omiten si faltan. Rendimiento:
  ver `results/gui_benchmarks/` y `src/gui/README.md` (recomendado hasta `50³`
  para uso interactivo; `100³` es prueba de estrés).
- **Exportación:** no hay exportación incremental a nivel de fila dentro de una
  simulación (solo por simulación finalizada con `ProgressiveExporter`); una
  exportación con `overwrite=True` reemplaza los archivos obligatorios pero no
  elimina snapshots antiguos de otros `run_id`.
- **Diseño experimental:** las 45 simulaciones físicas definitivas no se
  ejecutan en esta etapa; `results/pilot_real/` es un piloto de integración no
  definitivo y `results/readiness/readiness_report.*` documenta el estado
  `READY` con los WARNING no bloqueantes.
- **Paralelismo:** no implementado; el lote es secuencial (benchmark V0.2.1
  proyectó ~3.06 min para 45 simulaciones).
- **Errores del lote:** se aíslan por ejecución en `summary["status"]`/`error`;
  no se sustituyen automáticamente por mocks.
- Los resultados con componentes provisionales no son evidencia física.

## Criterios de aceptación de V0.2

1. `expand_experiment_plan` genera exactamente 45 configuraciones oficiales con
   la distribución correcta de densidades, repeticiones y semillas 42–46.
2. Los `run_id` son únicos y reproducibles; las configuraciones son
   independientes y compatibles con el contrato de entrada.
3. Se admiten planes reducidos o personalizados sin codificar configuraciones.
4. `run_experiment_batch` ejecuta secuencialmente, reutiliza `run_experiment`,
   informa progreso/estado y aísla fallos individuales.
5. Los resultados del lote respetan el contrato de salida y la procedencia
   real/provisional queda identificada.
6. Sin regresiones en V0.1 ni en la suite completa.

## Criterios de aceptación de V0.1

1. Carga, modificación sin mutación y guardado JSON funcionan.
2. Se admiten mallas rectangulares `Nx × Ny × Nz` con celdas cúbicas y la
   validación se delega en I2.
3. `SimulationSession` ejecuta de forma incremental y completa, registra
   tiempos/métricas/snapshots, reinicia y detecta condiciones de finalización.
4. Ejecución incremental y completa producen los mismos resultados.
5. `run_experiment` mantiene el contrato de salida, maneja configuraciones
   inválidas/errores sin ocultarlos y funciona con componentes reales, mocks y
   combinaciones mixtas.
6. Las pruebas nuevas y la suite existente pasan.

## V0.9.3 — Configuración térmica avanzada

- `set_hot_region_cells(config, nx, ny, nz)` deriva `initial_conditions.hot_region_size` en metros a partir de `dx` y valida enteros positivos dentro de la malla.
- `set_maintain_hot_temperature(config, enabled)` escribe el booleano opcional `initial_conditions.maintain_hot_temperature` de forma pura y retrocompatible.
- `SimulationSession` expone `maintain_hot_temperature` y `effective_diffusivity_applicable`; las configuraciones sin el campo mantienen el comportamiento clásico. La exportación interactiva identifica la fuente permanente y recuerda que no pertenece al lote oficial.
