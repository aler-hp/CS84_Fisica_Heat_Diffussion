# Fixtures y mocks — Datos SINTÉTICOS de prueba

> **Advertencia:** todo el contenido generado en esta carpeta es **sintético**.
> Sirve únicamente para probar contratos, interfaces, exportación y flujo
> provisional. No son resultados físicos, no provienen de simular la ecuación
> de difusión y no deben usarse como evidencia de validez científica.

## Estructura

| Archivo | Descripción |
|---|---|
| `generate_fixtures.py` | Generador reproducible (semilla fija `20261215`). |
| `mock_simulator.py` | `MockHeatSimulator`: relaja el campo sintéticamente hacia su media. |
| `mock_metrics.py` | `MockMetricsTracker`: curvas sintéticas de métricas. |
| `mock_validation.py` | `mock_validate_config`: comprobación estructural mínima. |
| `sample_fields.npz` | Campos, máscaras y series pequeñas de prueba. |
| `sample_summary.csv` | 45 ejecuciones sintéticas con columnas de `summary.csv`. |
| `sample_timeseries.csv` | 45 × 2001 registros temporales relacionados por `run_id`. |
| `sample_configurations.json` | 45 configuraciones del plan maestro expandido. |

## Regeneración

Desde la raíz del repositorio:

```bash
python fixtures/generate_fixtures.py
python fixtures/generate_fixtures.py --output-dir /ruta/alternativa
```

La generación es determinista: mismos archivos CSV/JSON y mismos arreglos en
el NPZ. La semilla maestra es fija y cada ejecución usa
`numpy.random.default_rng(20261215 + índice)`. Los valores flotantes de los CSV
se serializan con 12 dígitos significativos para que la salida byte a byte sea
estable entre versiones de Python/NumPy.

## `sample_fields.npz`

### Datos para I1 (simulación)

| Clave | Forma / tipo | Descripción |
|---|---|---|
| `uniform_field` | `(5,5,5)` float64 | Todo 20 °C. |
| `uniform_mask` | `(5,5,5)` bool | Máscara libre. |
| `hot_region_field` | `(9,9,9)` float64 | Región central 3×3×3 a 80 °C, resto 20 °C. |
| `hot_region_mask` | `(9,9,9)` bool | Máscara libre. |
| `free_mask` | `(5,5,5)` bool | Máscara completamente libre (todo `False`). |
| `isolated_obstacles_mask` | `(5,5,5)` bool | Obstrucciones aisladas en `(0,0,0)`, `(2,2,2)`, `(4,4,4)`. |
| `barrier_mask` | `(5,5,5)` bool | Barrera interna completa en el plano `x = 2` (25 celdas bloqueadas). |
| `barrier_field` | `(5,5,5)` float64 | `x < 2`: 80 °C; `x > 2`: 20 °C; plano `x = 2`: 999.0 (valor basura bloqueado). |
| `reference_field` | `(25,25,25)` float64 | Configuración de referencia de la segunda entrega: 20 °C con cubo central 5³ a 80 °C. |
| `reference_mask` | `(25,25,25)` bool | Máscara libre para `reference_field`. |

Valores de referencia de `reference_field`: 125 celdas a 80 °C y 15500 a
20 °C; media 20.48 °C; varianza poblacional 28.5696 K²; gradiente inicial
medio 200 K/m con `dx = 0.001 m`.

### Datos para I3 (métricas)

| Clave | Forma / tipo | Descripción |
|---|---|---|
| `metrics_uniform_field` | `(3,3,3)` float64 | Todo 20 °C. |
| `metrics_uniform_mask` | `(3,3,3)` bool | Máscara libre. |
| `metrics_two_level_field` | `(3,3,3)` float64 | 18 celdas a 20 °C; plano `x = 2` (9 celdas) a 80 °C. |
| `metrics_two_level_mask` | `(3,3,3)` bool | Máscara libre. |
| `metrics_obstacle_field` | `(3,3,3)` float64 | Igual al anterior, con celdas bloqueadas en `(0,0,0)` y `(2,2,2)` con valor basura `1e6`. |
| `metrics_obstacle_mask` | `(3,3,3)` bool | `True` en `(0,0,0)` y `(2,2,2)`. |

Resultados esperados con `dx = 0.001 m`:

| Caso | Media (°C) | Varianza (K²) | Gradiente medio (K/m) |
|---|---:|---:|---:|
| Uniforme | 20.0 | 0.0 | 0.0 |
| Dos niveles | 40.0 | 800.0 | 10000.0 |
| Dos niveles con obstáculos | 39.2 | 783.36 | 10000.0 |

Justificación del caso con obstáculos: quedan 17 celdas libres a 20 °C y 8 a
80 °C (`N = 25`): media `(17·20 + 8·80)/25 = 39.2`; varianza
`(17·(20−39.2)² + 8·(80−39.2)²)/25 = 783.36`. De los 54 pares adyacentes
originales se eliminan 3 por cada celda bloqueada (sin pares compartidos):
quedan 48 pares libres, 8 de ellos con salto de 60 K →
`8·60/(48·0.001) = 10000 K/m`.

### Datos para I3 (series temporales y segundo momento)

| Clave | Descripción | Resultado esperado |
|---|---|---|
| `homogenization_series_times` | `[0, 1, 2, 3, 4, 5]` s | — |
| `homogenization_series_variances` | `[10, 5, 2, 0.8, 0.3, 0.1]` K² | — |
| `homogenization_series_threshold` | `1.0` K² | `homogenization_time` = `3.0` s |
| `homogenization_series_expected_time` | `3.0` s | — |
| `non_homogenization_series_times` | `[0, 1, 2, 3, 4, 5]` s | — |
| `non_homogenization_series_variances` | `[10, 8, 7, 6, 5, 4.5]` K² | `homogenization_time` = `None` con umbral 1.0 |
| `non_homogenization_series_threshold` | `1.0` K² | — |
| `synthetic_moment_times` | `[0, 0.5, 1, 1.5, 2]` s | — |
| `synthetic_moment_values` | `0.0001 + 0.0012·t` m² | `[0.0001, 0.0007, 0.0013, 0.0019, 0.0025]` |
| `synthetic_moment_fit_window` | `[0.0, 2.0]` s | — |
| `synthetic_moment_expected_diffusivity` | `2e-4` m²/s | `slope = 0.0012`; `D_eff = slope/6 = 2e-4` |
| `synthetic_moment_expected_r2` | `1.0` | ajuste lineal exacto |

## `sample_summary.csv` y `sample_timeseries.csv`

- 45 ejecuciones: 1 base + 4 densidades × (5 `random` + 1 `ordered` + 5
  `grouped`). `run_id` únicos y coherentes con `sample_configurations.json`.
- Las semillas de `ordered` son `null` (columna `seed` vacía); las
  estocásticas usan 42–46.
- `density_actual` es cercana a `density_requested` pero ligeramente menor
  (simula el efecto de proteger la región caliente).
- Variabilidad entre repeticiones en `density_actual`, tiempos de
  homogenización, varianzas finales y difusividades efectivas.
- Hay ejecuciones homogenizadas y no homogenizadas; las no homogenizadas
  tienen `homogenization_time` vacío y conservan `final_time = 2.0`.
- Hay ejecuciones con `effective_diffusivity` y `effective_diffusivity_r2`
  vacíos (no disponibles).
- Las series temporales tienen 2001 registros por ejecución (`t = 0` a
  `2.0 s` con `dt = 0.001 s`), incluyen el estado inicial y son coherentes con
  el resumen: varianza inicial/final, gradiente final, umbral y tiempo de
  homogenización se derivan de la misma serie.
- Formato: UTF-8, coma, punto decimal, booleanos `true`/`false`, faltantes
  vacíos.

## Mocks: uso explícito

Los mocks **no** se importan desde `src/`. Para usarlos en pruebas o demos hay
que añadir `fixtures/` al `sys.path` e inyectarlos explícitamente:

```python
import sys
sys.path.insert(0, "fixtures")
from mock_simulator import MockHeatSimulator
from mock_metrics import MockMetricsTracker
from mock_validation import mock_validate_config

result = run_experiment(
    config,
    simulator_cls=MockHeatSimulator,
    tracker_cls=MockMetricsTracker,
    validate_fn=mock_validate_config,
)
```

Si se omiten esos argumentos, `run_experiment` usa los componentes reales de
`src/` (I1, I2, I3). Para pasar a componentes reales simplemente se eliminan
las inyecciones; no hay ningún cambio automático ni silencioso entre ambos.

Comportamiento de los mocks:

- `MockHeatSimulator`: misma interfaz que `HeatSimulator`; relaja las celdas
  libres hacia su media inicial con `exp(-dt/0.25)` por paso y genera una
  máscara aleatoria sintética con la semilla indicada. No resuelve la ecuación
  de difusión.
- `MockMetricsTracker`: misma interfaz que `MetricsTracker`; produce curvas
  sintéticas de varianza, mínimo, máximo, gradiente y MSD a partir de `time`
  (no calcula métricas sobre `T`). Devuelve una difusividad efectiva fija
  (`0.000105 m²/s`, `r2 = 0.97`) solo si la configuración define
  `effective_diffusivity_fit_window` y hay al menos 3 registros; en caso
  contrario retorna `None`, de forma coherente con el contrato de métricas.
- `mock_validate_config`: comprueba estructura básica, celdas cúbicas y
  `r <= 1/6`; devuelve el mismo diccionario que `validate_config`.
