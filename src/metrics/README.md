# Módulo de métricas (`src/metrics/`) — Responsable: I3

## Objetivo del módulo

Implementar las métricas espaciales y temporales sobre celdas libres, el
registro incremental de métricas (`MetricsTracker`), los criterios de
homogenización y la estimación de difusividad efectiva mediante una ventana de
ajuste válida, manteniendo el diseño experimental de 45 ejecuciones.

## Naturaleza del trabajo

Cálculo numérico con NumPy y diseño experimental. Las métricas deben ser
verificables a mano con matrices pequeñas y coherentes con el contrato de
salida. El módulo puede desarrollarse **independientemente de I1 e I2** usando
los campos sintéticos de `fixtures/sample_fields.npz`.

## Conocimientos necesarios

- Estadística descriptiva (media, varianza poblacional, regresión lineal, R²).
- Difusión y segundo momento espacial (`M2(t) ≈ M2(0) + 6·D·t` en 3D).
- Indexación booleana en NumPy y diferencias finitas en mallas 3D.
- Diseño factorial de experimentos y conceptos de repetibilidad.

## Responsabilidades

- Implementar y documentar `src/metrics/spatial.py`, `temporal.py`, `tracker.py`.
- Excluir siempre las celdas bloqueadas de las evaluaciones.
- Implementar `MetricsTracker` con historial y resumen compatibles con
  `contracts/output_spec.md` y con `experimentation.runner`.
- Estimar difusividad efectiva solo en una ventana explícita y válida; retornar
  `None` cuando no exista (documentar el motivo).
- Mantener `configs/experiment_plan.json` sincronizado con el diseño de 45
  ejecuciones (13 escenarios).
- Aportar pruebas con resultados esperados.

## Alcance obligatorio

1. `mean_temperature(T, mask)`, `temperature_variance(T, mask)`,
   `mean_thermal_gradient(T, mask, dx)`,
   `mean_squared_displacement(T, mask, dx, ambient_temperature, origin)`.
2. `homogenization_time(times, variances, threshold)`.
3. `effective_diffusivity(times, spatial_moments, fit_window)`.
4. `MetricsTracker.from_config/update/get_history/get_summary/reset`.
5. Validación de entradas con `ValueError` cuando corresponda.
6. Pruebas con los seis casos de `fixtures/sample_fields.npz`.

## Funcionalidades opcionales

- Varianza normalizada como campo adicional en el resumen.
- Criterio complementario de rango térmico reportado como diagnóstico.
- Vectorización/optimización de métricas para mallas 100³.
- Estimación de incertidumbre del ajuste de difusividad efectiva.

## Archivos que debe desarrollar

- `src/metrics/spatial.py`
- `src/metrics/temporal.py`
- `src/metrics/tracker.py`
- `notebooks/metrics_demo.ipynb`
- `tests/test_metrics.py`
- `configs/experiment_plan.json` (revisar; no cambiar sin acuerdo)

## Fórmulas, unidades, entradas y salidas

Todas las métricas espaciales operan sobre celdas libres (`mask == False`):

| Función | Fórmula | Unidades | Salida |
|---|---|---|---|
| `mean_temperature` | `mean(T[~mask])` | °C | `float` |
| `temperature_variance` | `mean((T_libre − media)²)` (`ddof=0`) | K² | `float` |
| `mean_thermal_gradient` | promedio de `|T_i − T_j|/dx` sobre pares libres adyacentes (+x,+y,+z), cada par una vez; `0.0` si no hay pares | K/m | `float` |
| `mean_squared_displacement` | `Σ u_i·‖r_i − origen‖² / Σ u_i`, `u=T−T_amb`, `r_i=(i+0.5)dx` | m² | `float` (0.0 si `Σu=0`) |
| `homogenization_time` | primer `t_i` con `varianza_i <= umbral` | s | `float \| None` |
| `effective_diffusivity` | ajuste lineal `M2(t)≈a+b·t` en ventana explícita; `D_eff=b/6` | m²/s | `dict \| None` |

`effective_diffusivity` retorna, si la ventana existe:

```python
{
    "effective_diffusivity": float,
    "r2": float,
    "slope": float,
    "intercept": float,
    "fit_window": [t0, t1],
    "n_points": int,
}
```

y `None` si `fit_window is None`, la ventana no contiene al menos 3 puntos, cae
fuera del rango observado o la pendiente no es positiva. **Nunca** usar todo el
horizonte por defecto: la dispersión satura en dominios finitos.

`MetricsTracker`:

- `from_config(config, mask)`: guarda `run_id`, `dt`, umbrales, ventana de
  ajuste y origen del MSD (I3 decide y documenta el origen, por ejemplo el
  centro del dominio).
- `update(T, time)`: añade un registro con `run_id`, `iteration=round(time/dt)`,
  `time`, `temperature_mean`, `temperature_min`, `temperature_max`
  (sobre celdas libres), `temperature_variance`, `thermal_gradient`,
  `mean_squared_displacement`.
- `get_history()`: copia segura de los registros.
- `get_summary()`: `initial_variance`, `final_variance`, `final_gradient`,
  `homogenized`, `homogenization_time`, `effective_diffusivity`,
  `effective_diffusivity_r2` (y opcionalmente otros indicadores).
- `reset()`: historial vacío y estado inicial restaurado.

Especificación completa: `contracts/metrics_spec.md`.

## Dependencias con otros módulos

- Solo depende de NumPy (y biblioteca estándar). **No** depende de `simulation`,
  `validation` ni `experimentation`.
- I4 usa `MetricsTracker` a través de su interfaz; no debe modificar su
  semántica.
- I5 consume las columnas producidas por el tracker vía CSV.

## Datos de prueba disponibles

En `fixtures/sample_fields.npz` (ver `fixtures/README.md`):

1. Campo uniforme 3×3×3: media 20, varianza 0, gradiente 0, MSD 0.
2. Campo de dos niveles (`x=2` a 80 °C, resto 20 °C): media 40, varianza 800
   K², gradiente 10000 K/m con `dx=0.001`.
3. Campo con obstáculos y valores basura `1e6` en celdas bloqueadas: media
   39.2, varianza 783.36, gradiente 10000 K/m (los valores basura no afectan).
4. Serie que alcanza umbral 1.0 en `t = 3.0 s`.
5. Serie que nunca alcanza el umbral (`None`).
6. Segundo momento sintético `0.0001 + 0.0012·t`: pendiente 0.0012, `D_eff =
   2e-4 m²/s`, `r2 = 1.0`, ventana `[0, 2]`.

`fixtures/sample_summary.csv` y `sample_timeseries.csv` muestran el formato de
salida esperado (son sintéticos y no validan físicamente el módulo).

## Ejemplo mínimo de uso

```python
import numpy as np
from metrics import (
    mean_temperature, temperature_variance, mean_thermal_gradient,
    homogenization_time, effective_diffusivity,
)

with np.load("fixtures/sample_fields.npz") as data:
    T = data["metrics_two_level_field"]
    mask = data["metrics_two_level_mask"]
    print(mean_temperature(T, mask))          # 40.0 °C
    print(temperature_variance(T, mask))      # 800.0 K^2
    print(mean_thermal_gradient(T, mask, 0.001))  # 10000.0 K/m

    t = data["homogenization_series_times"]
    v = data["homogenization_series_variances"]
    print(homogenization_time(t, v, 1.0))     # 3.0 s

    m2 = data["synthetic_moment_values"]
    fit = effective_diffusivity(data["synthetic_moment_times"], m2, (0.0, 2.0))
    print(fit["effective_diffusivity"])       # 0.0002 m^2/s
```

Uso con el tracker (cuando I3 lo implemente):

```python
tracker = MetricsTracker.from_config(config, sim.get_obstacles())
tracker.update(sim.get_temperature(), sim.get_time())
history = tracker.get_history()
summary = tracker.get_summary()
```

## Instrucciones para ejecutar sus pruebas

```bash
pytest tests/test_metrics.py -q
pytest -q
```

## Criterios de aceptación

1. Todos los resultados esperados de los seis casos de prueba coinciden.
2. Los valores basura en celdas bloqueadas no alteran ninguna métrica.
3. `effective_diffusivity` retorna `None` cuando no hay ventana válida y
   documenta el motivo; no usa el horizonte completo automáticamente.
4. `get_history()` y `get_summary()` no exponen referencias mutables internas;
   `reset()` deja el tracker como nuevo salvo la configuración.
5. Las pruebas `xfail` de `tests/test_metrics.py` se convierten en pruebas
   activas y pasan.
6. El README documenta fórmulas, unidades, entradas, salidas y criterios.

## Productos que debe entregar

- Implementaciones en `src/metrics/spatial.py`, `temporal.py`, `tracker.py`.
- Pruebas activas en `tests/test_metrics.py`.
- `notebooks/metrics_demo.ipynb` actualizado con resultados.
- `configs/experiment_plan.json` revisado (45 configuraciones, 13 escenarios).
- README del módulo con decisiones (origen del MSD, criterios de ventana).

## Actividades que quedan fuera de su responsabilidad

- Modificar el simulador o la generación de obstáculos (I1).
- Implementar validación matemática o convergencia (I2).
- Orquestar/exportar resultados o GUI (I4).
- Estadísticas comparativas y gráficas de análisis (I5).

## Checklist de implementación

- [ ] Revisar `contracts/metrics_spec.md` y `contracts/output_spec.md`.
- [ ] Implementar `mean_temperature` y `temperature_variance`.
- [ ] Implementar `mean_thermal_gradient` (pares libres contados una vez).
- [ ] Implementar `mean_squared_displacement` (origen y signo definidos).
- [ ] Implementar `homogenization_time`.
- [ ] Implementar `effective_diffusivity` con ventana explícita y `None` documentado.
- [ ] Implementar `MetricsTracker` completo con copias seguras y `reset`.
- [ ] Verificar los seis casos de prueba manuales.
- [ ] Convertir los `xfail` de `tests/test_metrics.py` en pruebas activas.
- [ ] Actualizar `notebooks/metrics_demo.ipynb` y el README.
