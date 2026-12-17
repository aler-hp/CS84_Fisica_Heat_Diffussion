# Contrato de salida

Generado por `experimentation.export_results(results, output_dir, origin=...)`
y consumido por `analysis.load_results(results_dir)`.

## 1. Convenciones generales

- Codificación UTF-8; sin BOM.
- CSV separados por coma (`,`), decimal punto (`.`), fin de línea `\n`.
- `run_id` único por ejecución.
- Valores faltantes: campo vacío en CSV y `null` en JSON.
- Booleanos: `true` / `false` (minúscula) en CSV y JSON.
- Estados permitidos: `completed` o `failed`.
- Densidades como fracciones en `[0, 1]` (no porcentajes).
- Las ejecuciones sin homogenización conservan su `final_time` pero dejan
  vacío `homogenization_time`.
- Los registros temporales incluyen el estado inicial (`iteration = 0`,
  `time = 0.0`).
- Resultados sintéticos y reales en directorios separados. El campo `origin`
  de `metadata.json` debe ser `"synthetic"` o `"experimental"`.

## 2. `summary.csv`

Una fila por ejecución, en el orden de `results`. Columnas obligatorias (en
este orden):

| Columna | Tipo | Unidad | Significado |
|---|---|---|---|
| `run_id` | str | — | Identificador único de la ejecución. |
| `experiment_id` | str | — | Identificador del experimento (`baseline`, `factorial`, ...). |
| `distribution` | str | — | `none`, `random`, `ordered` o `grouped`. |
| `density_requested` | float | fracción | Densidad solicitada en la configuración. |
| `density_actual` | float | fracción | Fracción de celdas bloqueadas de la máscara efectiva (`mask.mean()`). |
| `seed` | int \| vacío | — | Semilla usada; vacío si es determinista/sin semilla. |
| `nx`, `ny`, `nz` | int | celdas | Dimensiones de la malla. |
| `dx` | float | m | Paso espacial cúbico. |
| `dt` | float | s | Paso temporal. |
| `diffusivity` | float | m²/s | Difusividad térmica configurada. |
| `final_time` | float | s | Último tiempo simulado. |
| `homogenization_threshold` | float | K² | Umbral de varianza configurado. |
| `homogenized` | bool | — | `true` si se alcanzó el umbral de homogenización. |
| `homogenization_time` | float \| vacío | s | Primer instante registrado con varianza `<=` umbral; vacío si no hubo homogenización. |
| `effective_diffusivity` | float \| vacío | m²/s | Difusividad efectiva estimada por I3; vacío si no disponible. |
| `effective_diffusivity_r2` | float \| vacío | adimensional | Coeficiente `R²` del ajuste; vacío si no disponible. |
| `initial_variance` | float | K² | Varianza espacial en `t = 0` sobre celdas libres. |
| `final_variance` | float | K² | Varianza espacial en el último registro. |
| `final_gradient` | float | K/m | Gradiente térmico medio en el último registro. |
| `status` | str | — | `completed` o `failed`. |

Con `initial_conditions.maintain_hot_temperature = true`, las columnas
`effective_diffusivity` y `effective_diffusivity_r2` quedan vacías (no
aplicables por la fuente térmica permanente); `temperature_mean` de
`timeseries.csv` puede variar y la conservación de energía no aplica. Las
columnas de salida no cambian y la configuración exportada incluye el campo
opcional cuando esté presente.

## 3. `timeseries.csv`

Una fila por instante registrado, agrupadas por ejecución en el orden de
`results` y en orden temporal creciente.

| Columna | Tipo | Unidad | Significado |
|---|---|---|---|
| `run_id` | str | — | Identificador de la ejecución. |
| `iteration` | int | — | Número de iteración (`round(time / dt)`). |
| `time` | float | s | Tiempo físico simulado. |
| `temperature_mean` | float | °C | Media sobre celdas libres. |
| `temperature_min` | float | °C | Mínimo sobre celdas libres. |
| `temperature_max` | float | °C | Máximo sobre celdas libres. |
| `temperature_variance` | float | K² | Varianza poblacional sobre celdas libres. |
| `thermal_gradient` | float | K/m | Gradiente térmico medio entre vecinos libres. |
| `mean_squared_displacement` | float | m² | Segundo momento espacial del exceso térmico respecto del origen configurado. |

## 4. `configurations.json`

Lista JSON con una configuración individual por ejecución, en el mismo orden
que `summary.csv`. Cada elemento sigue el esquema de
`contracts/input_example.json`. Valores faltantes como `null`.

## 5. `metadata.json`

Objeto JSON con:

| Clave | Descripción |
|---|---|
| `format_version` | Versión del formato de salida (`"1.0"`). |
| `schema_version` | Versión del esquema de configuración (`"1.0"`). |
| `origin` | `"experimental"` o `"synthetic"`. |
| `generated_at` | Fecha/hora UTC ISO 8601 de exportación. |
| `result_count` | Número de ejecuciones exportadas. |
| `units` | Diccionario columna/magnitud → unidad. |
| `files` | Nombres relativos de los archivos generados. |
| `snapshot_keys` | `["temperature", "mask", "times", "iterations"]`. |
| `dependencies` | Procedencia de dependencias: `components`, `origins` (`real`/`provisional`/`injected`), `uses_provisional`, `all_real` y `provided`. |
| `uses_provisional` | `true`/`false`/`null` según si se usaron componentes provisionales (mocks). |
| `all_real` | `true`/`false`/`null` según si todos los componentes fueron reales. |
| `notes` | Nota sobre el origen de los datos (los sintéticos y los provisionales se identifican como tales). |

`export_results` admite un diccionario `metadata` opcional con campos
adicionales, que se incorporan al documento. La procedencia de dependencias
puede pasarse con `dependency_info`/`dependencies` (objeto
`ExperimentDependencies` o resultado de `describe()`), o mediante
`metadata["dependencies"]`; si no se proporciona se registra `provided: false`.
`run_experiment` y `run_experiment_batch` incorporan automáticamente la
procedencia de las dependencias resueltas.

Por defecto `export_results` **no sobrescribe** un directorio que ya contenga
resultados (`summary.csv`, `timeseries.csv`, `configurations.json`,
`metadata.json` o archivos en `snapshots/`): lanza `FileExistsError`. Para
reemplazar archivos existentes debe indicarse `overwrite=True` explícitamente.
`ProgressiveExporter` permite escribir incrementalmente por simulación
(`summary.csv` y `timeseries.csv` al finalizar cada una, NPZ individual y
`configurations.json`/`metadata.json` en `finalize()`).

## 6. `snapshots/<run_id>.npz`

Un archivo NPZ comprimido por ejecución con snapshots. Claves y dimensiones
obligatorias:

| Clave | dtype | Dimensiones |
|---|---|---|
| `temperature` | `float64` | `(n_snapshots, nx, ny, nz)` — °C |
| `mask` | `bool` | `(nx, ny, nz)` — `True` = bloqueada |
| `times` | `float64` | `(n_snapshots,)` — s |
| `iterations` | `int64` | `(n_snapshots,)` |

Momentos de captura del runner:

- iteración `0` (estado inicial);
- cada `evaluation.snapshot_interval_steps` iteraciones;
- estado final si la última iteración no coincide con un múltiplo del intervalo.

Si `snapshot_interval_steps` es `null`, `result["snapshots"]` es `None` y no se
escribe archivo NPZ para esa ejecución. Las ejecuciones fallidas no escriben
snapshot.

## 7. Directorios de resultados

```text
results/
├── validation/          # salidas de I2 (validación y convergencia)
├── experiments/
│   ├── synthetic/       # exportaciones de flujos provisionales con mocks
│   └── real/            # exportaciones de simulaciones físicas reales
└── analysis/            # tablas y figuras de I5
```

Los directorios se conservan en Git mediante `.gitkeep`; los archivos
generados se ignoran según `.gitignore`. Los resultados con
`origin = "synthetic"` deben ir en `results/experiments/synthetic/` y los
reales en `results/experiments/real/` (o subdirectorios equivalentes
separados). Los fixtures sintéticos viven en `fixtures/` con prefijo `sample_`
y no son resultados físicos.

## 8. Formato de fixtures sintéticos

`python fixtures/generate_fixtures.py` genera:

- `sample_configurations.json`: lista de 45 configuraciones (plan expandido).
- `sample_summary.csv`: 45 filas con las columnas de `summary.csv`.
- `sample_timeseries.csv`: 45 × 2001 filas (estado inicial + 2000 pasos,
  `dt = 0.001 s`) relacionadas por `run_id`.
- `sample_fields.npz`: campos, máscaras y series pequeñas documentadas en
  `fixtures/README.md`.

`analysis.load_results("fixtures")` reconoce automáticamente los nombres
`sample_*`. Los fixtures no incluyen `metadata.json`; en pruebas de exportación
sintética sí se genera `metadata.json` con `origin = "synthetic"`.
