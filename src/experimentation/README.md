# Módulo de experimentación y visualización (`src/experimentation/`) — Responsable: I4

## Objetivo del módulo

Configurar y ejecutar simulaciones individuales de difusión térmica usando los
componentes de I1 (`simulation`), I2 (`validation`) e I3 (`metrics`), exportar
resultados según `contracts/output_spec.md` y, en etapas posteriores,
implementar la visualización y la GUI definitiva. Esta entrega corresponde a
**I4 V0.1**: gestión de configuraciones, dependencias explícitas y ejecución
individual incremental; no incluye GUI, exportación definitiva nueva ni
análisis estadístico.

## Estado de los módulos de los que depende I4

- **I1 — `src/simulation/`**: implementado. `HeatSimulator`,
  `generate_obstacles`, `central_hot_region` y `update_temperature` están
  disponibles, incluidas mallas rectangulares con celdas cúbicas y obstáculos.
- **I2 — `src/validation/`**: parcialmente implementado. `validate_config` está
  disponible y se usa por defecto para validar configuraciones; el resto de
  funciones (`analytical_solution`, `calculate_rmse`, comprobaciones físicas y
  `run_convergence_study`) siguen pendientes con `NotImplementedError`.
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

## Arquitectura

```text
src/experimentation/
├── configuration.py   # carga/guardado/modificación y geometría de mallas
├── dependencies.py    # selección explícita de componentes reales/mocks
├── session.py         # SimulationSession incremental y resultados en memoria
├── runner.py          # expand_experiment_plan, run_experiment, batch
├── exporter.py        # exportación CSV/JSON/NPZ existente
├── visualization.py   # plantillas pendientes
└── gui.py             # plantilla pendiente
```

Pruebas específicas de esta etapa:

```text
tests/
├── test_configuration.py
├── test_session.py
└── test_runner.py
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
```

- `update_config` admite rutas con punto (`"simulation.dt"`) y objetos
  anidados; siempre devuelve una copia nueva.
- `set_grid`/`set_resolution` conservan `dx` salvo que se indique otro; al
  indicar `domain_size` verifican celdas cúbicas. Ejemplo rectangular:
  `set_resolution(base, 9, 12, 15, dx=0.001)` produce
  `domain_size = [0.009, 0.012, 0.015]`.
- `validate_configuration` delega en `validation.validate_config` (I2) o en el
  validador inyectado; no duplica reglas físicas.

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
expand_experiment_plan(plan) -> list[dict]
run_experiment(config, dependencies=None, *,
               simulator_cls=None, tracker_cls=None, validate_fn=None) -> dict
run_experiment_batch(plan, dependencies=None, *, simulator_cls=None,
                     tracker_cls=None, validate_fn=None) -> list[dict]
```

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

## Instrucciones de ejecución y pruebas

```bash
python -m pytest tests/test_configuration.py tests/test_session.py tests/test_runner.py -q
python -m pytest -q
python app.py   # muestra el mensaje de plantilla GUI pendiente
```

## Limitaciones e incompatibilidades pendientes

- **I2 pendiente:** solo `validate_config` está implementado; no hay
  comprobaciones físicas, solución analítica ni convergencia. I4 no las
  reimplementa.
- **Visualización/GUI:** `visualization.py` y `gui.py` siguen siendo
  plantillas; `launch()` solo muestra el mensaje de pendiente. La arquitectura
  de `SimulationSession` está preparada para reutilizarse en la GUI.
- **Exportación:** se conserva `export_results` existente; no se amplía en esta
  etapa. El origen sintético/real debe declararse explícitamente al exportar.
- **Diseño experimental:** las 45 simulaciones físicas definitivas no se
  ejecutan en esta etapa.
- Los resultados con componentes provisionales no son evidencia física.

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
