# Interfaces públicas

Las firmas siguientes son el acuerdo entre integrantes. Se indican las
anotaciones de tipos esperadas y el estado en el repositorio base. Los módulos
pueden reorganizar su implementación interna siempre que respeten estas firmas.

Notación: `Array3D = numpy.ndarray` tridimensional. `Config = dict` con la
estructura de `contracts/input_example.json`.

## 1. Configuración JSON (`Config`)

Claves y tipos:

```text
schema_version: str ("1.0")
experiment_id: str
run_id: str
domain: {domain_size: [float, float, float] m,
         grid_shape: [int, int, int]}
physics: {material: str, diffusivity: float (m²/s),
          boundary_condition: str ("adiabatic")}
simulation: {dt: float (s), max_time: float (s),
             stop_on_homogenization: bool}
initial_conditions: {type: str ("central_hot_region"),
                     ambient_temperature: float (°C),
                     hot_temperature: float (°C),
                     hot_region_size: [float, float, float] m,
                     maintain_hot_temperature: bool (opcional, por defecto false)}
obstacles: {distribution: str ("none" | "random" | "ordered" | "grouped"),
            density: float (fracción [0, 1]),
            seed: int | null,
            protect_hot_region: bool}
evaluation: {homogenization_threshold: float (K²),
             temperature_range_threshold: float (°C),
             metric_interval_steps: int,
             snapshot_interval_steps: int | null,
             effective_diffusivity_fit_window: [float, float] | null}
```

`dx` se deriva como `domain_size[i] / grid_shape[i]`; las celdas deben ser
cúbicas. Ejemplo canónico: `contracts/input_example.json` (sin
`maintain_hot_temperature`, equivalente a `false`). Las configuraciones
anteriores que omiten el campo conservan exactamente su comportamiento y las
45 configuraciones oficiales no lo modifican. La GUI expresa
`hot_region_size` en celdas (`count_i * dx`) y valida enteros positivos que no
excedan la malla.

## 2. I1 — Simulador (`simulation`)

### `HeatSimulator` (`src/simulation/simulator.py`)

```python
class HeatSimulator:
    def __init__(
        self,
        initial_temperature: np.ndarray,
        mask: np.ndarray,
        dx: float,
        dt: float,
        D: float,
        *,
        fixed_temperature_mask: np.ndarray | None = None,
        fixed_temperature: float | None = None,
    ) -> None: ...

    @classmethod
    def from_config(cls, config: Mapping[str, Any]) -> "HeatSimulator": ...

    def step(self, n: int = 1) -> None: ...

    def get_temperature(self) -> np.ndarray: ...

    def get_obstacles(self) -> np.ndarray: ...

    def get_time(self) -> float: ...

    def reset(self) -> None: ...

    # Propiedades opcionales V0.9.3:
    # maintain_hot_temperature: bool
    # fixed_temperature: float | None
    # fixed_temperature_mask: np.ndarray | None (copia)
```

Contrato:

| Miembro | Entrada | Salida / efecto | Errores |
|---|---|---|---|
| `__init__` | Campo inicial `float64` 3D (°C), máscara booleana 3D, `dx` (m), `dt` (s), `D` (m²/s) | Inicializa estado; copia las entradas; `get_time() == 0.0` | `ValueError` formas/parámetros inválidos o `r > 1/6`; `TypeError` si `mask` no es booleana |
| `from_config` | `Config` | Instancia con condición inicial y máscara generada | `ValueError` dominio no cúbico, tipo no soportado o parámetros inválidos |
| `step(n=1)` | `n` entero `>= 0` | Avanza `n` pasos síncronos; `get_time()` aumenta `n·dt` | `TypeError`/`ValueError` |
| `get_temperature()` | — | Copia `float64` 3D del campo actual (°C) | — |
| `get_obstacles()` | — | Copia booleana 3D de la máscara (`True` = bloqueada) | — |
| `get_time()` | — | `float` en segundos | — |
| `reset()` | — | Restaura campo, máscara, tiempo e iteración iniciales exactamente | — |

Requisitos: actualización síncrona, seis vecinos, fronteras adiabáticas,
obstáculos aislantes, reproducibilidad con semilla, sin lógica de
visualización/estadística/exportación. Estado: implementado por I1, incluido
soporte completo de obstáculos y distribuciones reproducibles.

### `update_temperature(temperature, mask, r, *, fixed_temperature_mask=None, fixed_temperature=None) -> np.ndarray`

Auxiliar de actualización de un paso. Retorna un campo nuevo actualizado;
intercambia calor solo entre celdas libres vecinas y deja invariantes las
bloqueadas. Los argumentos opcionales de temperatura fija aplican la fuente
permanente en cada paso físico (las celdas bloqueadas tienen prioridad y no se
modifican). Implementado por I1.

### `generate_obstacles` (`src/simulation/obstacles.py`)

```python
def generate_obstacles(
    shape: Sequence[int],
    density: float,
    distribution: str,
    seed: int | None = None,
    protected_region: np.ndarray | None = None,
) -> np.ndarray: ...
```

- `shape`: `(nx, ny, nz)`.
- `density`: fracción en `[0, 1]`.
- `distribution`: `"random"`, `"ordered"` o `"grouped"`.
- `seed`: entero para distribuciones estocásticas; ignorada por `"ordered"`.
- `protected_region`: máscara booleana opcional de forma `shape`; las celdas
  `True` permanecen libres.
- Retorna máscara booleana `shape`. Estado: implementado por I1 para las tres
  distribuciones, con reproducibilidad y protección de `protected_region`.

### `central_hot_region(shape, dx, ambient, hot, region_size) -> np.ndarray`

- `shape`: `(nx, ny, nz)`; `dx` en m; `ambient`, `hot` en °C; `region_size`
  `(lx, ly, lz)` en m.
- Retorna campo `float64` con región caliente cúbica centrada.
- Estado base: implementado (reutilizado de la segunda entrega).
- Auxiliar adicional: `uniform_field(shape, temperature) -> np.ndarray`.

## 3. I2 — Validación (`validation`)

### `validate_config(config) -> dict` (`verification.py`)

Retorna `{"valid": bool, "errors": list[str], "warnings": list[str],
"derived_parameters": {"dx": float, "dy": float, "dz": float, "r": float}}`.
Nunca lanza excepciones por contenido inválido. Implementado según `contracts/validation_spec.md`.

### `analytical_solution` (`analytical.py`)

```python
def analytical_solution(
    grid_shape: Sequence[int],
    domain_size: Sequence[float],
    diffusivity: float,
    times: Sequence[float] | np.ndarray,
    modes: Sequence[tuple[int, int, int]],
    coefficients: Sequence[float],
    ambient_temperature: float = 0.0,
) -> np.ndarray: ...
```

Retorna `(len(times), nx, ny, nz)` `float64` con la expansión de modos coseno
(ver `validation_spec.md`). Implementado.

### `calculate_rmse(numerical, analytical, mask=None) -> float`

RMSE sobre celdas libres (`mask == False`) si se proporciona máscara. Implementado.

### `check_energy_conservation(initial_temperature, final_temperature, mask=None, rtol=1e-10, atol=1e-8, *, maintain_hot_temperature=False) -> dict`

Retorna `{"passed", "applicable", "initial_sum", "final_sum",
"absolute_error", "relative_error", "tolerance", "message"}`. Con
`maintain_hot_temperature=True` la comprobación no es aplicable:
`applicable=False`, `passed=None` y el mensaje lo indica. Implementado.

### `check_temperature_bounds(temperature, initial_min, initial_max, mask=None, atol=1e-9) -> dict`

Retorna `{"passed", "minimum", "maximum", "initial_min", "initial_max",
"message"}`. Implementado.

### `check_obstacle_insulation(initial_temperature, final_temperature, mask, atol=1e-12) -> dict`

Retorna `{"passed", "blocked_cells", "max_blocked_change", "message"}` como
mínimo. Implementado.

### `run_convergence_study(configs, simulator_factory=None, times=None) -> dict`

Estudio de refinamiento usando el simulador de I1 (o `simulator_factory`
compatible). Implementado.

## 4. I3 — Métricas (`metrics`)

Estado: implementado por I3 (ver `contracts/metrics_spec.md` y
`src/metrics/README.md`).

### Métricas espaciales (`spatial.py`)

```python
def mean_temperature(T: np.ndarray, mask: np.ndarray) -> float: ...
def temperature_variance(T: np.ndarray, mask: np.ndarray) -> float: ...
def mean_thermal_gradient(T: np.ndarray, mask: np.ndarray, dx: float) -> float: ...
def mean_squared_displacement(
    T: np.ndarray,
    mask: np.ndarray,
    dx: float,
    ambient_temperature: float,
    origin: Sequence[float],
) -> float: ...
```

### Métricas temporales (`temporal.py`)

```python
def homogenization_time(
    times: Sequence[float] | np.ndarray,
    variances: Sequence[float] | np.ndarray,
    threshold: float,
) -> float | None: ...

def effective_diffusivity(
    times: Sequence[float] | np.ndarray,
    spatial_moments: Sequence[float] | np.ndarray,
    fit_window: tuple[float, float] | Sequence[float] | None,
) -> dict[str, Any] | None: ...
```

`effective_diffusivity` retorna `None` si no hay ventana válida; si la hay,
retorna un diccionario con `effective_diffusivity`, `r2`, `slope`, `intercept`,
`fit_window`, `n_points` (ver `metrics_spec.md`).

### `MetricsTracker` (`tracker.py`)

```python
class MetricsTracker:
    @classmethod
    def from_config(cls, config: Mapping[str, Any], mask: np.ndarray) -> "MetricsTracker": ...
    def update(self, T: np.ndarray, time: float) -> None: ...
    def get_history(self) -> list[dict[str, Any]]: ...
    def get_summary(self) -> dict[str, Any]: ...
    def reset(self) -> None: ...
    # Propiedades V0.9.3:
    # maintain_hot_temperature: bool
    # effective_diffusivity_applicable: bool
```

Estado: implementado por I3 (todas las funciones espaciales/temporales y
`MetricsTracker` con historial, resumen seguro y `reset`). Con
`maintain_hot_temperature = true`, la varianza, el gradiente y la
homogenización se siguen registrando; `effective_diffusivity` y
`effective_diffusivity_r2` se reportan como `None` porque la fuente permanente
introduce energía y el segundo momento no equivale a difusión libre.

## 5. I4 — Experimentación (`experimentation`)

### `expand_experiment_plan(plan) -> list[dict]` (`configuration.py`, reexportado por `runner.py`) — implementado

Entrada: plan maestro (`base` + `design`, ver `configs/experiment_plan.json`).
Salida: lista ordenada de configuraciones individuales independientes. Para el
plan maestro: 45 configuraciones, 45 `run_id` únicos, 13 escenarios
(`baseline` sin obstáculos; `random` 20 = 5 semillas 42–46 × 4 densidades;
`ordered` 4 determinista sin semilla; `grouped` 20 = 5 semillas × 4). Admite
planes reducidos o personalizados (`baseline.enabled`, `densities`,
`distributions` con `repetitions`/`seeds`). Lanza `ValueError` ante planes
inconsistentes (repeticiones vs semillas, distribución desconocida, `run_id`
duplicados).

### Configuración, dependencias y sesión (`configuration.py`, `dependencies.py`, `session.py`) — I4 V0.1

- `configuration.py`: `load_config`, `save_config`, `get_default_config`
  (también `default_config`/`load_default_config`/`get_default_configs`),
  `update_config`/`modify_config`/`set_nested_value`, `set_grid`,
  `set_resolution`/`resize_grid`, `set_domain_size` y
  `validate_configuration`. Las modificaciones son puras (no mutan la entrada)
  y las mallas admiten `Nx`, `Ny`, `Nz` independientes con celdas cúbicas. La
  validación física/numerica se delega en I2 (`validate_config`).
- `dependencies.py`: `ExperimentDependencies`, `resolve_dependencies`,
  `default_real_dependencies` y `describe_dependencies`. Permiten combinar
  componentes reales y provisionales e identifican su origen
  (`real`/`provisional`/`injected`). Los mocks nunca se importan desde `src/`.
- `session.py`: `SimulationSession(config, dependencies=None, *,
  simulator_cls=None, tracker_cls=None, validate_fn=None)` con `step(n=1)`,
  `run()`, `run_to_completion()`, consultas de estado/métricas/snapshots,
  `get_results()`, `reset()`, `is_finished`, `finish_reason` y
  `dependency_info`. Registra siempre los estados inicial y final.

### `run_experiment(config, dependencies=None, *, simulator_cls=None, tracker_cls=None, validate_fn=None) -> dict` — implementado (orquestador)

- `config`: `Config`.
- `dependencies`: `ExperimentDependencies` o diccionario con componentes
  explícitos; si se omite se usan los reales. Admite combinaciones reales/mock.
- `simulator_cls`: clase/fabrica con interfaz `HeatSimulator`; por defecto
  `simulation.simulator.HeatSimulator` (alternativa compatible a
  `dependencies`).
- `tracker_cls`: clase con interfaz `MetricsTracker`; por defecto
  `metrics.tracker.MetricsTracker`.
- `validate_fn`: función con interfaz `validate_config`; por defecto
  `validation.verification.validate_config`.
- Retorna:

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

- Si la validación falla o la ejecución lanza una excepción, retorna el
  resultado con `summary["status"] == "failed"`, `timeseries == []`,
  `snapshots is None` y una clave adicional `"error"` con el detalle.
- Registra siempre el estado inicial (`iteration = 0`, `time = 0.0`) y el
  estado final; las métricas se registran cada `metric_interval_steps` y en el
  estado final si no coincide.
- Snapshots: iteración 0, cada `snapshot_interval_steps` y estado final si no
  coincide con un intervalo.
- **Cambio explícito entre mocks y reales**: los mocks se inyectan pasando
  `dependencies=ExperimentDependencies(...)` (o un diccionario) o los
  argumentos compatibles `simulator_cls=MockHeatSimulator`,
  `tracker_cls=MockMetricsTracker`, `validate_fn=mock_validate_config` desde
  `fixtures/`. Si se omiten, se usan los componentes reales. Nunca se importan
  mocks silenciosamente ni se sustituyen errores de ejecución.

### `run_experiment_batch(plan, dependencies=None, *, simulator_cls=None, tracker_cls=None, validate_fn=None, progress_callback=None, verbose=True) -> list[dict]` — implementado

Acepta un plan maestro (lo expande con `expand_experiment_plan`) o una lista de
configuraciones. Resuelve dependencias una vez, ejecuta secuencialmente
`run_experiment` para cada una y retorna la lista de resultados independientes
en orden. Un fallo individual queda en `summary["status"] == "failed"` y
`error` sin interrumpir el lote. `verbose=True` imprime procedencia y progreso;
`progress_callback(event)` recibe tras cada ejecución un diccionario con
`index`, `zero_based_index`, `total`, `run_id`, `status`, `completed`, `failed`,
`result`, `error`, `elapsed` y `dependencies` (`describe()`). Sin paralelismo
ni dependencias gráficas.

### `export_results(results, output_dir, origin="experimental", metadata=None, *, overwrite=False, dependency_info=None, dependencies=None) -> dict[str, Path]` (`exporter.py`) — implementado

- `results`: un resultado o lista de resultados.
- `output_dir`: directorio de salida (se crea).
- `origin`: `"experimental"` o `"synthetic"` (se registra en `metadata.json`).
- `metadata`: campos adicionales opcionales para `metadata.json`.
- `overwrite`: `False` por defecto; con `False` lanza `FileExistsError` si el
  directorio ya contiene resultados (`summary.csv`, `timeseries.csv`,
  `configurations.json`, `metadata.json` o archivos en `snapshots/`).
- `dependency_info`/`dependencies`: procedencia real/provisional de
  dependencias (`ExperimentDependencies`, `describe()` o diccionario);
  `metadata.json` incluye `dependencies`, `uses_provisional` y `all_real`.
- Escribe `summary.csv`, `timeseries.csv`, `configurations.json`,
  `metadata.json` y `snapshots/<run_id>.npz` comprimido con
  `np.savez_compressed()` según `contracts/output_spec.md`; no modifica los
  resultados de entrada.
- Retorna rutas generadas: `summary_csv`, `timeseries_csv`,
  `configurations_json`, `metadata_json`, `snapshots_dir`.
- Lanza `ValueError` si hay `run_id` duplicados/inseguros, `status` inválido o
  dimensiones de snapshots incompatibles.

`ProgressiveExporter` (`exporter.py`) — implementado: `export_result(result)`
anexa un resultado (CSV incremental, configuración y NPZ) y `finalize()`
escribe `configurations.json`/`metadata.json`; soporta bloque `with`. El
ejecutor `run_experiment` acepta `export_dir`/`output_dir` opcionales y
`run_experiment_batch` acepta `export_dir`/`output_dir`, `export_origin`,
`export_metadata`, `progressive_export`, `overwrite_export` y
`drop_snapshots_after_export`.

### `plot_temperature_slice(...)` y `animate_temperature(...)` (`visualization.py`)

Plantillas pendientes de I4 (ver docstrings de `src/experimentation/visualization.py`).

### `launch() -> None` (`gui.py`) — plantilla operativa

Muestra un mensaje explícito indicando que la GUI es una plantilla pendiente y
retorna sin abrir ventanas. `app.py` llama a esta función.

### Preflight y CLI (`preflight.py`, `__main__.py`) — I4 V0.4

- `run_preflight(plan=None, *, config=None, dependencies=None, use_mocks=False,
  mode="official", results_dir=None, output_dir=None) -> dict` verifica
  funcionalmente I1, I2, I3 e I5, plan/configuración, geometría e
  inicialización, resultados numéricos e integridad de archivos. Cada
  comprobación incluye `id`, `category`, `description`, `status`
  (`PASS`/`WARNING`/`FAIL`/`NOT_CHECKED`), `evidence`, `responsible` y
  `critical`; el resultado global es `READY` o `NOT_READY`.
- `write_readiness_report(report, output_dir) -> dict[str, Path]` escribe
  `readiness_report.json` y `readiness_report.md`;
  `format_readiness_markdown(report)` y `is_ready(report)` son auxiliares.
- CLI `python -m experimentation` admite `--plan`, `--config`, `--pilot`,
  `--output`, `--official`, `--mocks`, `--check-only`, `--report-dir` y
  `--results-dir`. El modo `--official` rechaza mocks, ejecuta el preflight y
  bloquea la ejecución si la decisión no es `READY`; el modo desarrollo permite
  mocks explícitos con exportación `origin="synthetic"` y procedencia
  provisional identificada.

## 6. I5 — Análisis (`analysis`)

### `load_results(results_dir) -> dict` (`statistics.py`) — implementado

```python
{
    "summary": pandas.DataFrame,
    "timeseries": pandas.DataFrame,
    "configurations": list | dict | None,
    "metadata": dict | None,
    "paths": {"summary": Path, "timeseries": Path,
              "configurations": Path | None, "metadata": Path | None,
              "snapshots": Path | None},
    "results_dir": Path,
}
```

Acepta los nombres del contrato de salida (`summary.csv`, `timeseries.csv`,
`configurations.json`, `metadata.json`) o los nombres de fixtures
(`sample_summary.csv`, `sample_timeseries.csv`, `sample_configurations.json`).
`homogenized` se convierte a booleano; los faltantes numéricos quedan como
`NaN`. Lanza `FileNotFoundError` si falta el directorio/CSV y `ValueError` si
los CSV están vacíos o sin columnas mínimas.

### `calculate_statistics(summary) -> pandas.DataFrame` (`statistics.py`) — implementado

### `generate_comparison_tables(summary, output_dir=None) -> dict` (`tables.py`) — implementado

### `generate_comparison_plots(summary, timeseries, output_dir) -> list[Path]` (`plots.py`) — implementado
