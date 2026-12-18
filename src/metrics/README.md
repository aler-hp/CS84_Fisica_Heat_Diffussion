# Módulo de métricas (`src/metrics/`)

Calcula métricas espaciales y temporales sobre celdas libres y mantiene el
registro incremental de resultados de una simulación.

## Contenido

- [`spatial.py`](spatial.py): `mean_temperature()`, `temperature_variance()`,
  `mean_thermal_gradient()` y `mean_squared_displacement()`.
- [`temporal.py`](temporal.py): `homogenization_time()` y
  `effective_diffusivity()`.
- [`tracker.py`](tracker.py): `MetricsTracker` para registrar series temporales
  y construir el resumen final (`from_config`, `update`, `get_history`,
  `get_summary`, `reset`).
- [`__init__.py`](__init__.py): exporta la interfaz pública del paquete.
