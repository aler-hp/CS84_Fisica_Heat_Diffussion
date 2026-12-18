# Módulo de experimentación (`src/experimentation/`)

Gestiona configuraciones, sesiones de simulación, ejecución individual y por
lotes, exportación de resultados, preflight de preparación, CLI y visualización
estática del campo térmico.

## Contenido

- [`configuration.py`](configuration.py): carga, guardado y modificación de
  configuraciones; mallas; expansión del plan experimental.
- [`dependencies.py`](dependencies.py): selección explícita de componentes
  reales o provisionales.
- [`session.py`](session.py): `SimulationSession` para avance incremental,
  métricas, snapshots, condiciones de finalización y `reset()`.
- [`runner.py`](runner.py): `run_experiment()` y `run_experiment_batch()`.
- [`exporter.py`](exporter.py): `export_results()` y `ProgressiveExporter` para
  CSV, JSON y snapshots NPZ comprimidos.
- [`preflight.py`](preflight.py): `run_preflight()` y generación de informes de
  preparación.
- [`__main__.py`](__main__.py): interfaz CLI `python -m experimentation`.
- [`visualization.py`](visualization.py): corte 2D y animación del campo térmico.
- [`gui.py`](gui.py): punto de entrada perezoso hacia la GUI.
- [`__init__.py`](__init__.py): exporta la interfaz pública del paquete.
