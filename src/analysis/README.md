# Módulo de análisis estadístico (`src/analysis/`)

Carga resultados experimentales exportados y genera estadísticas descriptivas,
tablas comparativas y gráficas por escenario.

## Contenido

- [`statistics.py`](statistics.py): `load_results()` y
  `calculate_statistics()`.
- [`tables.py`](tables.py): `generate_comparison_tables()`.
- [`plots.py`](plots.py): `generate_comparison_plots()`.
- [`__main__.py`](__main__.py): ejecución del análisis desde terminal.
- [`__init__.py`](__init__.py): exporta la interfaz pública del paquete.
