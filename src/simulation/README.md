# Módulo de simulación (`src/simulation/`)

Implementa el autómata celular térmico tridimensional: campo inicial,
obstáculos aislantes, actualización síncrona de seis vecinos, fronteras
adiabáticas, fuente térmica fija opcional y estado incremental del simulador.

## Contenido

- [`simulator.py`](simulator.py): `HeatSimulator` y `update_temperature()` para
  la evolución temporal, validación de estabilidad, `step()`, getters y `reset()`.
- [`initial_conditions.py`](initial_conditions.py): `central_hot_region()` y
  `uniform_field()` para construir campos iniciales.
- [`obstacles.py`](obstacles.py): `generate_obstacles()` con distribuciones
  `random`, `ordered` y `grouped`, semillas reproducibles y protección de
  regiones.
- [`__init__.py`](__init__.py): exporta la interfaz pública del paquete.
