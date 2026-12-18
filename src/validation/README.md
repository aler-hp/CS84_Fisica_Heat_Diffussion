# Módulo de validación (`src/validation/`)

Verifica matemática y numéricamente el simulador térmico: configuración,
estabilidad, solución analítica, error, conservación, límites térmicos,
aislamiento de obstáculos y convergencia.

## Contenido

- [`verification.py`](verification.py): `validate_config()`,
  `check_energy_conservation()`, `check_temperature_bounds()` y
  `check_obstacle_insulation()`.
- [`analytical.py`](analytical.py): `analytical_solution()` y
  `calculate_rmse()`.
- [`convergence.py`](convergence.py): `run_convergence_study()` y
  `smooth_mode_study()`.
- [`scenarios.py`](scenarios.py): `physical_study()`, `isolation_study()` y
  `temporal_study()`.
- [`report.py`](report.py): generación de la evidencia de validación en CSV,
  JSON y gráficas.
- [`__init__.py`](__init__.py): exporta la interfaz pública del paquete.
