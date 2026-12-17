# Especificación de métricas (I3)

Todas las métricas espaciales se calculan **exclusivamente sobre celdas
libres** (`mask == False`). Las temperaturas de celdas bloqueadas no tienen
significado físico y no deben influir en ningún resultado. Si `T` y `mask` no
tienen la misma forma tridimensional, o si no existe al menos una celda libre,
las funciones deben lanzar `ValueError`.

## 1. Métricas instantáneas (`spatial.py`)

Sea `F = T[~mask]` el conjunto de valores en celdas libres y `N = len(F)`.

### `mean_temperature(T, mask) -> float`

```text
T̄ = (1/N) Σ_{i∈libres} T_i          [°C]
```

### `temperature_variance(T, mask) -> float`

Varianza espacial **poblacional** (`ddof = 0`):

```text
Var(T) = (1/N) Σ_{i∈libres} (T_i − T̄)²          [K²]
```

### `mean_thermal_gradient(T, mask, dx) -> float`

Promedio de la diferencia absoluta entre pares de vecinos libres dividida por
`dx`, contando cada par **una sola vez** (solo direcciones +x, +y, +z):

```text
G = (1 / (P · dx)) Σ_{pares libres (i,j)} |T_i − T_j|          [K/m]
```

donde `P` es el número de pares libres adyacentes en las tres direcciones
positivas. Si `P = 0`, retorna `0.0`. `dx` debe ser positivo.

### `mean_squared_displacement(T, mask, dx, ambient_temperature, origin) -> float`

Segundo momento espacial del exceso térmico `u_i = T_i − T_ambient` sobre
celdas libres, respecto de un origen físico `origin = (x0, y0, z0)` en metros:

```text
r_i = ((i + 0.5)·dx, (j + 0.5)·dx, (k + 0.5)·dx)
M2 = Σ_{i∈libres} u_i · ||r_i − origin||² / Σ_{i∈libres} u_i          [m²]
```

- `origin` está expresado en el mismo sistema físico que los centros de celda.
- Si `Σ u_i = 0`, retorna `0.0` (I3 debe cubrir este caso en pruebas).
- Para el caso base simétrico, el origen natural es el centro del dominio
  `(L/2, L/2, L/2)`.
- `MetricsTracker` usa como origen `(Lx/2, Ly/2, Lz/2)` y deriva `dx` de
  `domain_size / grid_shape`; requiere celdas cúbicas.

## 2. Métricas temporales (`temporal.py`)

### `homogenization_time(times, variances, threshold) -> float | None`

- Criterio canónico de homogenización: **primer instante registrado** `t_i`
  tal que `variances[i] <= threshold` (umbral de varianza en K²).
- `times` debe estar en orden ascendente y tener la misma longitud que
  `variances`; `threshold > 0`; valores finitos; series no vacías.
- Ambas series deben ser unidimensionales; se permiten tiempos iguales, pero
  no tiempos descendentes.
- Si la serie nunca cumple el criterio, retorna `None`.
- El umbral de rango térmico (`temperature_range_threshold = 0.5 °C`) se
  registra en la configuración como indicador complementario; I3 puede
  reportarlo en `MetricsTracker` pero no altera esta firma ni su criterio.
- Varianza normalizada (si `Var_inicial != 0`):
  `Var_norm(t) = Var(t) / Var_inicial` (adimensional). Si `Var_inicial == 0`
  no está definida; no se incluye en el resumen de I3.

### `effective_diffusivity(times, spatial_moments, fit_window) -> dict | None`

Estimación mediante la pendiente del segundo momento espacial del exceso
térmico frente al tiempo, en una **ventana de ajuste válida y explícita**:

```text
M2(t) ≈ a + b·t
D_eff = b / 6          (difusión 3D: M2(t) = M2(0) + 6·D·t)          [m²/s]
```

- `fit_window = [t_inicio, t_fin]` en segundos. **No se debe usar
  automáticamente todo el horizonte temporal** por la saturación de la
  dispersión en dominios finitos.
- Ventana válida (mínimos): `fit_window` no es `None`, es un par finito `[t0, t1]`
  con `t0 < t1` dentro del rango observado, contiene al menos 3 puntos y la
  pendiente ajustada es positiva. No se aplica un corte mínimo adicional de
  `R²`; el valor se reporta para evaluación explícita. Ventanas ausentes,
  inválidas, fuera de rango, con menos de 3 puntos o con pendiente no positiva
  producen `None`. Series vacías, no finitas, con longitud distinta o con
  tiempos descendentes producen `ValueError`.
- Retorno cuando existe ventana válida:

```python
{
    "effective_diffusivity": float,  # m²/s
    "r2": float,                     # coeficiente de determinación del ajuste
    "slope": float,                  # m²/s
    "intercept": float,              # m²
    "fit_window": [float, float],    # s
    "n_points": int,
}
```

- Retorno cuando **no** existe ventana válida: `None`. El motivo debe quedar
  documentado en el docstring definitivo y en el README del módulo.
- El plan maestro mantiene `effective_diffusivity_fit_window: null`; por
  tanto, sus ejecuciones no estiman difusividad efectiva hasta que se acuerde
  una ventana explícita.
- Con `initial_conditions.maintain_hot_temperature = true`, la fuente térmica
  permanente introduce energía: la media térmica puede cambiar, la conservación
  de energía no aplica y `effective_diffusivity`/`effective_diffusivity_r2` se
  reportan como `None` aunque exista ventana. La varianza, el gradiente y la
  homogenización se siguen registrando según sus definiciones. El tracker expone
  `maintain_hot_temperature` y `effective_diffusivity_applicable`.
- En `summary.csv`: `effective_diffusivity` y `effective_diffusivity_r2`
  quedan vacíos cuando el retorno es `None`.

## 3. `MetricsTracker`

Interfaz:

```python
class MetricsTracker:
    @classmethod
    def from_config(cls, config, mask) -> "MetricsTracker": ...
    def update(self, T, time) -> None: ...
    def get_history(self) -> list[dict]: ...
    def get_summary(self) -> dict: ...
    def reset(self) -> None: ...
```

Requisitos:

1. `from_config` guarda `run_id`, `dt`, umbrales, ventana de ajuste y origen
   del segundo momento; valida la máscara.
2. `update(T, time)` calcula las métricas instantáneas sobre celdas libres y
   añade un registro con las columnas de `timeseries.csv`:
   `run_id, iteration, time, temperature_mean, temperature_min,
   temperature_max, temperature_variance, thermal_gradient,
   mean_squared_displacement`.
   - `iteration = round(time / dt)`.
   - `temperature_min` y `temperature_max` se calculan sobre celdas libres.
   - Debe almacenar copias/valores derivados, nunca una referencia mutable al
     arreglo del simulador.
3. `get_history()` retorna una copia segura de los registros (no permite mutar
   el estado interno) y debe incluir el estado inicial si el runner llamó a
   `update` en `t = 0`.
4. `get_summary()` retorna al menos:
   `initial_variance`, `final_variance`, `final_gradient`, `homogenized`,
   `homogenization_time`, `effective_diffusivity`,
   `effective_diffusivity_r2`. Valores no disponibles = `None`.
   `homogenized` es `True` si y solo si `homogenization_time` no es `None`.
5. `reset()` deja el historial vacío y restaura el estado inicial.
6. La difusividad efectiva solo se estima si `effective_diffusivity_fit_window`
   está definida en la configuración; en caso contrario el valor es `None`.
   No se debe ampliar la ventana automáticamente a todo el horizonte.

## 4. Datos de prueba verificables manualmente

En `fixtures/sample_fields.npz`:

| Clave | Descripción | Resultado esperado |
|---|---|---|
| `metrics_uniform_field` / `metrics_uniform_mask` | 3×3×3 a 20 °C | media 20, varianza 0, gradiente 0, MSD 0 |
| `metrics_two_level_field` / `metrics_two_level_mask` | 18 celdas a 20 °C, 9 a 80 °C (`x = 2`) | media 40 °C, varianza 800 K², gradiente medio 10000 K/m con `dx = 0.001` |
| `metrics_obstacle_field` / `metrics_obstacle_mask` | igual al anterior, con celdas bloqueadas en `(0,0,0)` y `(2,2,2)` con valor basura `1e6` | media 39.2 °C, varianza 783.36 K², gradiente medio 10000 K/m |
| `homogenization_series_*` | `t = 0..5`, varianzas `[10, 5, 2, 0.8, 0.3, 0.1]`, umbral 1.0 | tiempo de homogenización 3.0 s |
| `non_homogenization_series_*` | varianzas `[10, 8, 7, 6, 5, 4.5]`, umbral 1.0 | `None` |
| `synthetic_moment_*` | `M2(t) = 0.0001 + 0.0012·t`, ventana `[0, 2]` | `slope = 0.0012`, `D_eff = 2e-4 m²/s`, `r2 = 1` |

## 5. Criterios de aceptación de I3

1. Todas las fórmulas anteriores están implementadas y probadas con los
   fixtures, incluyendo el caso de valores basura en celdas bloqueadas.
2. `MetricsTracker` produce historial compatible con `contracts/output_spec.md`
   y resumen compatible con `experimentation.runner`.
3. Las pruebas `xfail` de `tests/test_metrics.py` se convierten en pruebas
   activas y pasan.
4. `src/metrics/README.md` documenta fórmulas, unidades, entradas, salidas y
   criterios de aceptación, así como el motivo de retorno `None` en
   `effective_diffusivity`.
5. `configs/experiment_plan.json` se mantiene sincronizado con el diseño de 45
   ejecuciones (I3 puede proponer cambios de parámetros con acuerdo del equipo).
