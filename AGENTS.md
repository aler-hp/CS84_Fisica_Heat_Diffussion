# AGENTS.md — Guía para agentes de programación

## Objetivo del repositorio

Infraestructura base de una simulación universitaria de difusión térmica 3D
con obstáculos (autómata celular síncrono, 6 vecinos, fronteras adiabáticas).
Debe permitir trabajo paralelo de cinco integrantes (I1–I5) mediante
interfaces, contratos, configuraciones, fixtures sintéticos y pruebas. **No**
contiene todavía la implementación completa de las tareas de los integrantes.

## Distribución de responsabilidades

- **I1 — `src/simulation/`**: `HeatSimulator`, obstáculos aislantes,
  `generate_obstacles`, condiciones iniciales, actualización incremental.
- **I2 — `src/validation/`**: `validate_config`, solución analítica, RMSE,
  conservación de energía, límites térmicos, aislamiento, convergencia. Valida
  el simulador de I1; no crea un segundo simulador.
- **I3 — `src/metrics/`**: métricas espaciales/temporales sobre celdas libres,
  homogenización, difusividad efectiva y `MetricsTracker`.
- **I4 — `src/experimentation/` y `src/gui/`**: expansión del plan (45
  ejecuciones), runner, exportación, visualización PyVista/PyVistaQt, GUI
  PySide6 con simulación interactiva y `app.py`.
- **I5 — `src/analysis/`**: carga de resultados, estadísticas, tablas y
  gráficas comparativas.

## Especificaciones

La fuente de verdad está en `contracts/`:

- `contracts/model_spec.md`: física, unidades, obstáculos, parámetros y diseño.
- `contracts/interfaces.md`: firmas y contratos de todas las interfaces.
- `contracts/validation_spec.md`: reglas y criterios de I2.
- `contracts/metrics_spec.md`: fórmulas y criterios de I3.
- `contracts/output_spec.md`: CSV, JSON y NPZ de salida.
- `contracts/input_example.json`: configuración canónica.

Cada módulo tiene además su `README.md` autónomo en `src/<modulo>/README.md`.

## Interfaces públicas que NO deben modificarse unilateralmente

- `simulation`: `HeatSimulator` (`__init__`, `from_config`, `step`,
  `get_temperature`, `get_obstacles`, `get_time`, `reset`),
  `generate_obstacles`, `central_hot_region`.
- `validation`: `validate_config`, `analytical_solution`, `calculate_rmse`,
  `check_energy_conservation`, `check_temperature_bounds`,
  `check_obstacle_insulation`, `run_convergence_study`.
- `metrics`: `mean_temperature`, `temperature_variance`,
  `mean_thermal_gradient`, `mean_squared_displacement`,
  `homogenization_time`, `effective_diffusivity`, `MetricsTracker`.
- `experimentation`: `expand_experiment_plan`, `run_experiment`,
  `run_experiment_batch`, `export_results`, `launch`.
- `analysis`: `load_results`, `calculate_statistics`,
  `generate_comparison_tables`, `generate_comparison_plots`.

Cualquier cambio de firma, nombre de columna, unidad o semántica exige
actualizar `contracts/` y las pruebas/fixtures afectados en el mismo cambio.

## Convenciones de código

- Python ≥ 3.10, anotaciones de tipos y docstrings (español).
- PySide6, PyVista y PyVistaQt son dependencias opcionales de la GUI
  (`src/gui/`, extra `gui`); la ejecución por terminal no debe importar
  bibliotecas gráficas.
- NumPy para cálculo, Pandas para resultados, Matplotlib para visualización.
- No introducir dependencias circulares: `simulation` no importa otros
  módulos del proyecto; `experimentation` es el único orquestador que importa
  I1/I2/I3; `analysis` solo depende del contrato de salida.
- Marcar lo pendiente con `TODO` y `NotImplementedError`; no simular
  funcionalidades inexistentes.
- No añadir visualización/exportación dentro del simulador.
- No usar datos sintéticos como evidencia de validez física.

## Instalación y pruebas

```bash
python -m pip install -e ".[dev]"
python fixtures/generate_fixtures.py
python -m pytest
python -m pip install -e ".[gui]"   # PySide6 + PyVista + PyVistaQt (opcional)
python app.py   # abre la GUI de simulación interactiva (V0.7)
```

Las pruebas pendientes usan `@pytest.mark.xfail(strict=True, raises=NotImplementedError)`.
Al implementar la funcionalidad, convertir esas pruebas en pruebas activas.

## Fixtures vs. implementación definitiva

- `fixtures/` contiene datos **sintéticos**, `generate_fixtures.py` y mocks
  (`mock_simulator.py`, `mock_metrics.py`, `mock_validation.py`).
- Los mocks son implementaciones provisionales **explícitas** para probar I4
  sin esperar a I1–I3. Se inyectan pasando `simulator_cls`, `tracker_cls` y
  `validate_fn` a `run_experiment`; nunca se importan silenciosamente desde
  `src/`.
- No importar `fixtures/` desde `src/`. No presentar fixtures/mocks como
  resultados físicos.
- Los datos sintéticos y reales exportados deben ir en directorios separados
  y con `origin` correcto en `metadata.json`.

## Reglas de convivencia

- No modificar módulos de otros integrantes sin justificación ni acuerdo.
- Mantener el núcleo numérico reutilizado de la segunda entrega
  (`simulacion_difusion.py`) sin reemplazos innecesarios.
- Actualizar la documentación (`contracts/`, README del módulo, `fixtures/README.md`)
  cuando cambien contratos o datos de prueba.
- No ejecutar las 45 simulaciones físicas definitivas ni inventar resultados
  científicos en esta etapa.
- No hacer commits ni publicar el repositorio remoto sin autorización explícita.
