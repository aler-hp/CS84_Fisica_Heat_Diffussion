# Benchmarks de ejecución por lotes (I4 V0.2.1)

Esta carpeta contiene la utilidad reproducible para medir el rendimiento de la
ejecución **secuencial** implementada en `src/experimentation/runner.py`
(`run_experiment_batch`, `SimulationSession`, `run_experiment`). Las mediciones
están separadas de los resultados científicos del proyecto.

## Archivos

```text
benchmarks/
├── benchmark_batch.py          # utilidad CLI reproducible
└── README.md                   # este documento

results/benchmarks/
├── pilot_timings.csv           # 21 filas: 7 configuraciones × 3 repeticiones
└── benchmark_report.json       # entorno, resumen, proyección y recomendación
```

## Lote piloto

Se construye dinámicamente a partir de `configs/experiment_plan.json`
(intercambiando solo el bloque `design`; no se modifica el plan oficial):

| Distribución | Densidad | Semilla | `run_id` |
|---|---:|---:|---|
| Sin obstáculos | 0 % | — | `baseline` |
| Aleatoria | 5 % | 42 | `random_05_seed42` |
| Aleatoria | 30 % | 42 | `random_30_seed42` |
| Ordenada | 5 % | — | `ordered_05` |
| Ordenada | 30 % | — | `ordered_30` |
| Agrupada | 5 % | 42 | `grouped_05_seed42` |
| Agrupada | 30 % | 42 | `grouped_30_seed42` |

Parámetros comunes conservados del diseño oficial: dominio `0.025³ m`, malla
`25³`, `dt = 0.001 s`, `max_time = 2.0 s` (2000 iteraciones), `D =
0.00011625 m²/s`, `metric_interval_steps = 1`, `snapshot_interval_steps = 50`
(41 snapshots incluyendo estado inicial y final), región caliente `0.005³ m`.

Antes de las mediciones se ejecuta un **calentamiento separado** (un baseline
completo con los mismos parámetros) cuyos tiempos se descartan.

## Uso

```bash
# Benchmark oficial reproducible (3 repeticiones medidas + calentamiento)
python benchmarks/benchmark_batch.py --repetitions 3 --mode real

# Prueba rápida con mocks explícitos de fixtures/ (mediciones provisionales;
# no usar para conclusiones de rendimiento del modelo real)
python benchmarks/benchmark_batch.py \
    --repetitions 1 --mode mocks --max-time 0.01 --no-warmup \
    --output-dir results/benchmarks/smoke_mocks
```

Opciones principales:

- `--repetitions N` (por defecto `3`).
- `--mode real|mocks` (por defecto `real`).
- `--max-time T`: sobrescribe solo `simulation.max_time` para pruebas rápidas;
  no usar en la medición oficial.
- `--no-warmup`: omite el calentamiento separado.
- `--output-dir DIR` (por defecto `results/benchmarks`).
- `--verbose`: muestra progreso por simulación.

## Metodología de medición

- **Tiempo total por simulación**: `elapsed` reportado por
  `run_experiment_batch` alrededor de `run_experiment` (incluye inicialización,
  avance y ensamblado del resultado).
- **Tiempo de inicialización**: medido desde la validación hasta el primer
  `simulator.step()`; incluye validación (`validate_config`), creación de
  simulador y tracker, registro inicial de métricas y snapshot inicial.
- **Tiempo de pasos del simulador**: suma de llamadas a `step` del simulador.
- **Tiempo de métricas**: suma de llamadas a `Tracker.update` durante el avance
  (sin contar la actualización inicial ya incluida en inicialización).
- **Snapshots / overhead residual**: `total - init - pasos - métricas`; agrupa
  copia de snapshots, lectura de campos y ensamblado del resultado. Es una
  medición no intrusiva combinada, no aísla exclusivamente la copia del
  snapshot. El tiempo de lectura de temperatura se registra por separado en el
  CSV (`temperature_read_time_s`).
- **Memoria del proceso**: pico de working set/RSS vía `psutil` (con
  alternativas `resource` si está disponible).
- **Volumen de resultados en memoria**: estimación recursiva con
  `sys.getsizeof` sobre `config`, `summary`, `timeseries` y `snapshots`
  (incluye overhead de diccionarios/listas Python además de los arreglos
  NumPy).
- **Proyección a 45 simulaciones**: estratificada; usa el baseline medido y
  interpolación lineal entre densidades `0.05` y `0.30` por distribución,
  multiplicada por las repeticiones oficiales (`random`: 5, `ordered`: 1,
  `grouped`: 5). También se reporta la extrapolación simple basada en la media
  del piloto.

La instrumentación usa envoltorios de benchmark que delegan en los componentes
reales; no modifica `src/experimentation/`, `src/simulation/`, `src/metrics/`
ni `src/validation/`. Los envoltorios añaden un pequeño overhead de Python, por
lo que los tiempos son cotas ligeramente conservadoras.

## Entorno de la medición registrada

- **Sistema operativo**: Windows 10 (`Windows-10-10.0.19045-SP0`, AMD64).
- **Procesador**: Intel64 Family 6 Model 158 Stepping 9, GenuineIntel;
  4 núcleos físicos / 8 lógicos.
- **RAM**: ~15.89 GiB.
- **Python**: CPython 3.15.2 (64-bit), NumPy 2.5.5.
- **Dependencias**: reales — I1 `simulation.simulator.HeatSimulator`, I3
  `metrics.tracker.MetricsTracker` y `validation.verification.validate_config`
  de I2 (`uses_provisional=False`, `all_real=True`).
- **Estado de I2**: solo `validate_config` está implementado; las demás
  funciones de I2 no participan en el flujo de ejecución por lotes. No fue
  necesario usar mocks para este benchmark; el modo `--mode mocks` existe para
  pruebas provisionales explícitas.

## Resultados obtenidos (lote piloto, 3 repeticiones)

Los archivos completos están en `results/benchmarks/`. Resumen:

| Métrica | Valor |
|---|---:|
| Tiempo total del lote (media ± desv.) | **26.92 s ± 1.57 s** |
| Tiempo total del lote (mediana / rango) | 27.10 s [25.26, 28.38] s |
| Tiempo total por simulación (media) | 3.845 s |
| Tiempo promedio por iteración (media) | 1.923 ms |
| Tiempo de inicialización (media / mediana) | 14.68 ms / 5.51 ms |
| Tiempo de pasos del simulador (media) | 1.076 s (~28 % del total) |
| Tiempo de métricas (media) | 2.657 s (~69 % del total) |
| Snapshot + overhead residual (media) | 0.097 s (~2.5 % del total) |
| Volumen de resultados por simulación | 11.77 MiB |
| Volumen del lote piloto en memoria (7 resultados) | 82.40 MiB |
| Pico RSS del proceso | 96.94 MiB |
| Calentamiento separado (baseline 2 s, descartado) | 3.67 s |

Tiempos medios por configuración (3 repeticiones):

| `run_id` | Total (s) | Init (s) | Pasos (s) | Métricas (s) | Overhead (s) |
|---|---:|---:|---:|---:|---:|
| `baseline` | 3.013 | 0.0025 | 0.624 | 2.298 | 0.089 |
| `random_05_seed42` | 3.972 | 0.0086 | 1.143 | 2.720 | 0.101 |
| `random_30_seed42` | 4.617 | 0.0026 | 1.121 | 3.405 | 0.089 |
| `ordered_05` | 3.718 | 0.0054 | 1.180 | 2.425 | 0.108 |
| `ordered_30` | 3.485 | 0.0061 | 1.169 | 2.216 | 0.0936 |
| `grouped_05_seed42` | 3.955 | 0.0148 | 1.212 | 2.613 | 0.115 |
| `grouped_30_seed42` | 4.155 | 0.0629 | 1.084 | 2.922 | 0.0862 |

Las siete configuraciones finalizaron con estado `completed` en las tres
repeticiones (21/21 filas del CSV).

## Proyección para las 45 simulaciones oficiales

- Tiempo proyectado estratificado: **183.6 s ≈ 3.06 minutos**.
- Extrapolación simple (media del piloto × 45): 2.88 minutos.
- Volumen proyectado de los 45 resultados si se conservan todos en memoria:
  **~529.9 MiB**; pico estimado del proceso: **~544.4 MiB** (overhead base +
  volumen de resultados). Con el diseño actual `run_experiment_batch` devuelve
  todos los resultados en memoria simultáneamente.
- La proyección asume el mismo entorno y no incluye posible variación térmica
  del equipo ni ejecuciones fallidas; está por debajo del umbral de 5 minutos.

## Cuellos de botella

1. **Cálculo de métricas en cada iteración** (`metric_interval_steps = 1`):
   domina ~69 % del tiempo (~2.66 s por simulación de 2000 pasos). Es el
   principal candidato a optimización si en el futuro se necesita reducir el
   tiempo sin cambiar el diseño experimental.
2. **Actualización del simulador**: ~28 %; aumenta con obstáculos respecto del
   baseline (paso medio ~0.62 s sin obstáculos vs ~1.1–1.2 s con obstáculos).
3. **Snapshots/resultados**: ~2.5 % del total; el volumen en memoria es
   relevante a escala de 45 resultados (~530 MiB), no el tiempo de captura.
4. **Inicialización**: despreciable en el lote (< 0.1 s por configuración);
   la generación de obstáculos agrupados a 30 % es la parte más costosa pero
   sigue siendo pequeña (~0.06 s).

## Evaluación del paralelismo

Criterio orientativo aplicado:

- Menos de 5 minutos → mantener ejecución secuencial.
- Entre 5 y 15 minutos → evaluar si el ahorro justifica la complejidad.
- Más de 15 minutos → considerar prueba aislada con 2 y 4 procesos.

La proyección obtenida es **3.06 minutos (< 5 minutos)**. Por tanto, la
recomendación es **mantener la ejecución secuencial** y **no incorporar
paralelismo** al ejecutor principal. No se realizó prueba aislada de
paralelismo con 2/4 procesos porque los resultados no la justifican según el
criterio acordado. Además, el cuello de botella principal es el cálculo de
métricas por iteración, que no se reparte automáticamente entre simulaciones
sin aumentar el consumo de memoria (~530 MiB proyectados para los 45
resultados) y la complejidad del ejecutor.

## Limitaciones

- Mediciones de un único equipo; la variabilidad entre repeticiones fue de
  ~6 % (desviación estándar 1.57 s sobre media 26.92 s).
- La instrumentación no intrusiva agrupa snapshots y overhead residual; no
  aísla por separado el coste de copia de cada snapshot.
- La estimación de volumen en memoria usa `sys.getsizeof` recursivo, que es
  una aproximación del consumo real del proceso; el pico RSS sí es medido por
  el sistema operativo.
- El benchmark usa los componentes reales disponibles; si se ejecuta con
  `--mode mocks`, los tiempos son provisionales y no deben extrapolarse al
  modelo físico real.
- No se ejecutaron las 45 simulaciones científicas definitivas; solo el lote
  piloto de 7 configuraciones × 3 repeticiones.

## Benchmark de la GUI interactiva (I4 V0.8)

`benchmarks/benchmark_gui.py` mide por separado la preparación de la GUI, un
paso científico de `SimulationSession` (I1+I3), la copia de temperatura, el
ciclo de renderizado, la construcción de la escena, la memoria RSS y la
actualización de gráficas con 2000 puntos. Las mediciones se guardan en la
carpeta independiente `results/gui_benchmarks/` (ver su `README.md`):

```bash
# Medición base sin la matriz de estrés
python benchmarks/benchmark_gui.py --label before

# Medición completa incluyendo 100x100x100 (prueba de estrés opcional)
python benchmarks/benchmark_gui.py --label after --include-stress
```

El benchmark se ejecuta en modo offscreen; no modifica resultados científicos
ni ejecuta las 45 simulaciones oficiales.
