# Módulo de análisis estadístico (`src/analysis/`)

## Objetivo del módulo

Leer los resultados generados por I4 (reales o sintéticos), procesarlos,
calcular estadísticas descriptivas, generar tablas y gráficas comparativas entre
densidades y distribuciones, y facilitar la interpretación y discusión de
resultados.

## Naturaleza del trabajo

Análisis de datos con Pandas y Matplotlib. El módulo solo depende del contrato
de salida (`summary.csv`, `timeseries.csv`, `configurations.json`,
`metadata.json`), por lo que el módulo puede avanzar con los fixtures sintéticos y
luego cambiar a resultados reales **sin modificar el código de análisis**.

## Conocimientos necesarios

- Estadística descriptiva: media, desviación estándar, mediana, mínimo,
  máximo, proporciones.
- Interpretación de repeticiones experimentales y variabilidad.
- Pandas, Matplotlib, lectura/escritura CSV y JSON.
- Diseño factorial y variación porcentual respecto al caso base.

## Responsabilidades

- `load_results(results_dir)` para cargar resultados reales o sintéticos.
- `calculate_statistics(summary)` con estadísticas descriptivas por escenario.
- `generate_comparison_tables(summary, output_dir=None)`.
- `generate_comparison_plots(summary, timeseries, output_dir)`.
- Documentar supuestos y limitaciones en el notebook y README.
- No interpretar muestras temporales como repeticiones independientes.
- No presentar una única ejecución `ordered` como muestra con variabilidad
  estadística conocida.

## Alcance obligatorio

1. Cargar resumen, series temporales, configuraciones y metadatos desde un
   directorio, manejando valores faltantes (`homogenization_time`,
   `effective_diffusivity`, `effective_diffusivity_r2`) como `NaN`.
2. Calcular por escenario `(distribution, density_requested)`:
   - media, desviación estándar, mediana, mínimo, máximo;
   - número de ejecuciones válidas (`status == "completed"` y valor no nulo);
   - proporción de ejecuciones homogenizadas;
   - variación porcentual respecto al caso base cuando esté definida.
3. Generar tablas comparativas (por densidad, por distribución, proporción de
   homogenización) y exportarlas si se indica `output_dir`.
4. Generar las gráficas previstas:
   - evolución temporal de la varianza;
   - evolución de la varianza normalizada (`Var(t)/Var_inicial`);
   - evolución del gradiente térmico;
   - tiempo de homogenización frente a densidad;
   - difusividad efectiva frente a densidad;
   - comparación entre distribuciones;
   - proporción de ejecuciones homogenizadas.
5. Mantener el código de carga idéntico para datos sintéticos y reales.

## Funcionalidades opcionales

- Intervalos de confianza o bootstrap para las configuraciones con 5
  repeticiones (nunca para `ordered`).
- Exportación de tablas en Markdown/LaTeX.
- Figuras con barras de error y anotaciones de `n` válido.
- Informe automático resumido.

## Archivos que debe desarrollar

- `src/analysis/statistics.py`: implementar `calculate_statistics` (y ampliar
  `load_results` si es necesario sin romper el contrato).
- `src/analysis/tables.py`: implementar `generate_comparison_tables`.
- `src/analysis/plots.py`: implementar `generate_comparison_plots`.
- `notebooks/analysis.ipynb`: completar TODO y presentar resultados.
- `tests/test_analysis.py`: convertir los `xfail` en pruebas activas y añadir
  las de estadísticas/tablas/gráficas.

## Interfaces que debe respetar

```python
def load_results(results_dir): ...            # implementado en el repositorio base
def calculate_statistics(summary): ...
def generate_comparison_tables(summary, output_dir=None): ...
def generate_comparison_plots(summary, timeseries, output_dir): ...
```

`load_results` retorna un diccionario con `summary` (DataFrame), `timeseries`
(DataFrame), `configurations`, `metadata`, `paths` y `results_dir`. Ver
`contracts/interfaces.md`.

## Entradas y salidas

- **Entradas**: directorio con `summary.csv` y `timeseries.csv` (más
  `configurations.json`, `metadata.json` opcionales) **o** directorio
  `fixtures/` con `sample_summary.csv`, `sample_timeseries.csv`,
  `sample_configurations.json`.
- **Salidas**: DataFrames de estadísticas y tablas, lista de rutas de figuras
  en `output_dir`.
- **Datos faltantes**: `load_results` convierte faltantes a `NaN` en columnas
  numéricas; `homogenized` queda booleano. El análisis debe excluir `NaN` del estadístico
  correspondiente e informar `n` válido.
- **Metodología**:
  - cada fila de `summary` es una repetición independiente;
  - las filas de `timeseries` de una misma simulación **no** son repeticiones
    independientes (para promedios temporales, agregar primero por `run_id`);
  - `ordered` tiene una única ejecución determinista: reportar el valor sin
    desviación estándar ni inferencia de variabilidad.

## Cómo sustituir datos sintéticos por reales

No se modifica el código de análisis; solo cambia el directorio:

```python
from analysis import load_results

# Etapa de desarrollo con fixtures sinteticos:
data = load_results("fixtures")

# Etapa con resultados reales exportados por I4:
data = load_results("results/experiments/real/factorial")
```

`load_results` busca primero `summary.csv`/`timeseries.csv` y, si no existen,
`sample_summary.csv`/`sample_timeseries.csv`. `metadata.json` declara
`origin = "synthetic"` o `"experimental"`. Recuerde que los fixtures no son
resultados físicos y no deben usarse en la discusión científica.

## Dependencias con otros módulos

- Solo depende de Pandas, NumPy, Matplotlib y del contrato de salida. **No**
  importa `simulation`, `validation`, `metrics` ni `experimentation`.
- I4 produce los archivos que consume este módulo.

## Flujo de análisis

```python
from analysis import (
    calculate_statistics,
    generate_comparison_plots,
    generate_comparison_tables,
    load_results,
)

# Datos sintéticos de prueba (fixtures):
data = load_results("fixtures")
# Datos reales exportados:
# data = load_results("results/experiments/real/factorial")

summary = data["summary"]
timeseries = data["timeseries"]
```

- `summary` tiene una fila por ejecución; `timeseries` una fila por instante
  registrado. La relación se establece por `run_id`.
- Las muestras temporales de una misma simulación **no** son repeticiones
  independientes.
- Las configuraciones `ordered` son deterministas: una sola ejecución no
  permite estimar variabilidad estadística.
- Las columnas faltantes (`homogenization_time`, `effective_diffusivity`, ...)
  se leen como `NaN` y se excluyen de los cálculos correspondientes.
- `calculate_statistics`, `generate_comparison_tables` y
  `generate_comparison_plots` generan estadísticas, tablas y gráficas
  comparativas a partir de `summary` y `timeseries`.

## Datos de prueba disponibles

- `fixtures/sample_summary.csv`: 45 ejecuciones sintéticas con todas las
  columnas de `summary.csv`, diferentes densidades, distribuciones, semillas,
  variabilidad entre repeticiones, casos homogenizados y no homogenizados y
  difusividades efectivas ausentes.
- `fixtures/sample_timeseries.csv`: series temporales correspondientes
  (2001 registros por ejecución, relacionadas por `run_id`).
- `fixtures/sample_configurations.json`: 45 configuraciones.
- `fixtures/README.md`: descripción detallada y advertencia de datos sintéticos.

## Ejemplo mínimo de uso

```python
from analysis import load_results

data = load_results("fixtures")
summary = data["summary"]
timeseries = data["timeseries"]

print(summary.shape)          # (45, 22)
print(summary["distribution"].value_counts())
print(summary[["run_id", "density_requested", "homogenized", "effective_diffusivity"]].head())
print(timeseries.groupby("run_id").size().head())
```

## Instrucciones para ejecutar sus pruebas

```bash
pytest tests/test_analysis.py -q
pytest -q
```

## Criterios de aceptación

1. `load_results` carga correctamente fixtures sintéticos y resultados
   exportados reales/sintéticos sin cambios de código.
2. La integridad resumen ↔ series temporales se conserva (mismos `run_id`,
   varianza inicial/final y tiempo de homogenización coherentes).
3. Las estadísticas usan `n` válido por indicador, excluyen faltantes y no
   tratan muestras temporales como repeticiones.
4. `ordered` se reporta como caso determinista sin desviación estándar engañosa.
5. Las siete gráficas previstas se generan en `output_dir`.
6. Las pruebas `xfail` de `tests/test_analysis.py` se convierten en pruebas
   activas y pasan.
7. Las tablas/figuras se guardan en `results/analysis/` y el notebook es
   reproducible.

## Productos que debe entregar

- Implementaciones en `src/analysis/statistics.py`, `tables.py`, `plots.py`.
- Pruebas activas en `tests/test_analysis.py`.
- `notebooks/analysis.ipynb` con análisis reproducible y discusión.
- Tablas y figuras en `results/analysis/`.
- README actualizado con decisiones metodológicas.

## Actividades que quedan fuera de su responsabilidad

- Implementar simulación, validación o métricas (I1, I2, I3).
- Expandir el plan, ejecutar simulaciones, exportar o GUI (I4).
- Modificar los contratos de entrada/salida sin acuerdo.
- Interpretar datos sintéticos como resultados físicos.

## Decisiones metodológicas y salidas definitivas

### Carga y trazabilidad

`load_results` valida las columnas obligatorias de `summary.csv` y
`timeseries.csv`, rechaza `run_id` duplicados o faltantes y series con
`run_id` desconocidos, convierte faltantes a `NaN` y `homogenized` a booleano.
Si existe `metadata.json`, exige `origin` en `{"synthetic", "experimental"}`.
El origen se propaga en `summary.attrs["origin"]` y
`timeseries.attrs["origin"]`; con fixtures sin metadatos se marca como
`synthetic`. Las figuras generadas con origen sintético llevan una nota
discreta indicando que no son evidencia física.

### Estadísticas por escenario

`calculate_statistics` agrupa por `(distribution, density_requested)` y usa
solo ejecuciones con `status == "completed"`. Devuelve una fila por escenario
con las columnas:

- `distribution`, `density_requested`;
- `n_runs`, `n_completed`, `n_homogenized`, `homogenized_proportion`,
  `deterministic`, `density_actual_mean`;
- para cada indicador en `homogenization_time`, `effective_diffusivity`,
  `final_variance` y `final_gradient`, las columnas
  `<indicador>_mean`, `<indicador>_std`, `<indicador>_median`,
  `<indicador>_min`, `<indicador>_max`, `<indicador>_n` y
  `<indicador>_variation_pct`.

Cada fila de `summary` es una repetición independiente. La desviación estándar
es muestral (`ddof=1`) y se deja como `NaN` cuando hay menos de dos valores
válidos o cuando la distribución es `ordered`, porque es determinista. Los
valores `NaN` se excluyen del cálculo y `<indicador>_n` informa el número de
valores válidos. La variación porcentual es
`100 * (media_escenario - media_base) / |media_base|` usando como base
`distribution == "none"` y queda `NaN` si no hay caso base o la base es cero.
`homogenized_proportion` se calcula sobre las ejecuciones completadas del
escenario.

### Tablas comparativas

`generate_comparison_tables` devuelve un diccionario con estas tablas de
Pandas:

- `scenario_summary`: estadísticas por `(distribution, density_requested)`.
- `by_distribution`: agregado por distribución.
- `by_density`: agregado por densidad solicitada.
- `homogenization_proportion`: tabla pivote distribución x densidad con
  proporción homogenizada y columna `total`.

Si se indica `output_dir`, cada tabla se exporta como `<clave>.csv` y
`<clave>.md` con encabezados descriptivos en español y unidades. Los booleanos
se escriben como `true` o `false` en la exportación; los faltantes quedan
vacíos en CSV y Markdown.

### Gráficas comparativas

`generate_comparison_plots` usa el backend `Agg`, guarda PNG a 250 dpi y
devuelve las rutas en este orden:

1. `01_varianza_temporal.png` (varianza frente a tiempo)
2. `02_varianza_normalizada_temporal.png` (`Var(t)/Var(0)`)
3. `03_gradiente_termico_temporal.png` (gradiente térmico frente a tiempo)
4. `04_tiempo_homogenizacion_vs_densidad.png`
5. `05_difusividad_efectiva_vs_densidad.png`
6. `06_comparacion_distribuciones.png` (varianza final media y caso base)
7. `07_proporcion_homogenizadas.png`

En las gráficas temporales el color identifica la distribución y el estilo de
línea la densidad. En las gráficas frente a densidad, el color identifica la
distribución. Las barras de error representan la desviación estándar muestral
entre ejecuciones y no se dibujan para `ordered` ni cuando hay menos de dos
valores válidos. Las series temporales se promedian por escenario después de
agregar por `run_id`, nunca tratando cada instante como repetición
independiente.

### Ejecución completa

El módulo incluye un punto de entrada `python -m analysis` y un `Makefile`:

```bash
# Con fixtures sintéticos
make

# Con resultados reales exportados por experimentación
make RESULTS_DIR=results/experiments/real/factorial OUTPUT_DIR=results/analysis
```

El comando genera `results/analysis/tables/` y `results/analysis/figures/`.
La bandera `--results-dir` y `--output-dir` también puede pasarse directamente
a `python -m analysis`.

## Checklist de implementación

- [x] Revisar `contracts/output_spec.md` y `contracts/interfaces.md`.
- [x] Verificar `load_results` con fixtures y con exportación real/sintética.
- [x] Implementar `calculate_statistics` (media, desv. est., mediana, mín, máx,
      n válido, variación % vs base, proporción homogenizada).
- [x] Implementar `generate_comparison_tables`.
- [x] Implementar `generate_comparison_plots` (7 gráficas).
- [x] Respetar repeticiones independientes y `ordered` determinista.
- [x] Convertir los `xfail` de `tests/test_analysis.py` en pruebas activas.
- [x] Actualizar `notebooks/analysis.ipynb` y el README.
