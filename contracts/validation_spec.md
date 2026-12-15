# Especificación de validación (I2)

I2 valida el simulador desarrollado por I1. **No debe implementar un segundo
simulador independiente** ni reemplazar el núcleo numérico de I1. Puede usar
`HeatSimulator.from_config` (o inyectar una fábrica compatible) y los fixtures
de `fixtures/` y `configs/validation.json`.

## 1. `validate_config(config)`

Retorna siempre un diccionario, nunca lanza excepciones por contenido inválido:

```python
{
    "valid": bool,
    "errors": list[str],
    "warnings": list[str],
    "derived_parameters": {
        "dx": float,
        "dy": float,
        "dz": float,
        "r": float,       # D * dt / dx**2
    },
}
```

Los parámetros derivados se incluyen solo cuando pueden calcularse.

### Implementación provisional en el repositorio base

`src/validation/verification.py::validate_config` ya comprueba:

1. `schema_version == "1.0"`, `experiment_id` y `run_id` no vacíos.
2. `domain_size` y `grid_shape` tridimensionales positivos; **celdas cúbicas**
   (`dx = dy = dz`, tolerancia relativa `1e-9`).
3. `diffusivity > 0`, `boundary_condition == "adiabatic"`.
4. `dt > 0`, `max_time > 0`, `stop_on_homogenization` booleano.
5. Estabilidad `r = D · dt / dx² <= 1/6` (error si se supera; advertencia si
   `r > 0.99/6`).
6. Condición inicial `central_hot_region`: temperaturas finitas con
   `hot > ambient`, `hot_region_size` positivo y contenido en el dominio.
7. Obstáculos: distribución en `{none, random, ordered, grouped}`, densidad
   como fracción en `[0, 1]`, semilla entera para `random`/`grouped`
   (`ordered` admite `null`), `none` exige densidad `0`, y
   `protect_hot_region` booleano.
8. Evaluación: umbrales positivos, `metric_interval_steps >= 1`,
   `snapshot_interval_steps >= 1` o `null`, y ventana de difusividad `null` o
   `[t0, t1]` con `0 <= t0 < t1 <= max_time`.

I2 debe revisar, ampliar (por ejemplo, consistencia de la protección de la
región caliente con la máscara, advertencias de resoluciones) y documentar
cualquier regla nueva aquí y en el docstring.

### Casos de prueba esperados

- `contracts/input_example.json`, `configs/baseline.json` y
  `configs/pilot.json`: válidos, con `dx = 0.001` y `r = 0.11625`.
- `configs/validation.json -> configs.stable`: válido.
- `configs/validation.json -> configs.unstable` (`dt = 0.002`,
  `r = 0.2325 > 1/6`): inválido.
- Configuración con celdas no cúbicas: inválida.
- Configuraciones de convergencia 25³, 50³ y 100³: válidas, mismo dominio
  físico y `r = 0.11625`.

## 2. Solución analítica de referencia (`analytical.py`)

Firma acordada:

```python
def analytical_solution(
    grid_shape, domain_size, diffusivity, times,
    modes, coefficients, ambient_temperature=0.0
) -> np.ndarray
```

Para centros de celda `x_i = (i + 0.5) · dx` y modos coseno que satisfacen
derivada normal nula en las fronteras adiabáticas:

```text
T(r, t) = T_amb + Σ_k c_k · Π_j cos(π m_kj r_j / L_j)
          · exp(-D π² Σ_j (m_kj / L_j)² t)
```

Retorna forma `(len(times), nx, ny, nz)` y tipo `float64`. I2 debe implementar
la evaluación y validar entradas (modos enteros no negativos, coeficientes de
igual longitud, tiempos no negativos).

`calculate_rmse(numerical, analytical, mask=None)` retorna la raíz del error
cuadrático medio sobre celdas libres (`mask == False`) cuando se proporciona
máscara. Si `numerical` es una serie `(n_times, nx, ny, nz)`, la máscara se
aplica a las dimensiones espaciales.

## 3. Comprobaciones físicas y numéricas (`verification.py`)

Todas retornan un diccionario con `"passed": bool` y `"message": str`, más las
claves indicadas. En el repositorio base están pendientes (`NotImplementedError`).

### `check_energy_conservation(initial_temperature, final_temperature, mask=None, rtol=1e-10, atol=1e-8)`

- Suma la temperatura sobre celdas libres en ambos campos.
- `absolute_error = |sum_final − sum_inicial|`.
- `relative_error = absolute_error / max(|sum_inicial|, eps)`.
- Criterio: `absolute_error <= atol + rtol · |sum_inicial|`.
- Claves: `passed, initial_sum, final_sum, absolute_error, relative_error,
  tolerance, message`.

### `check_temperature_bounds(temperature, initial_min, initial_max, mask=None, atol=1e-9)`

- Principio del máximo para difusión sin fuentes: la temperatura en celdas
  libres no debe salir del rango inicial.
- Criterio: `min_free >= initial_min − atol` y
  `max_free <= initial_max + atol`.
- Claves: `passed, minimum, maximum, initial_min, initial_max, message`.

### `check_obstacle_insulation(initial_temperature, final_temperature, mask, atol=1e-12)`

- Verifica que las celdas bloqueadas no cambian: cambio máximo
  `max |T_final[mask] − T_inicial[mask]| <= atol`.
- I2 debe ampliar la verificación para comprobar que no hay flujo a través de
  la interfaz libre-bloqueada (por ejemplo, comparando un paso del simulador
  con una implementación de referencia o con un campo constante en la frontera).
- Claves mínimas: `passed, blocked_cells, max_blocked_change, message`.

## 4. Convergencia (`convergence.py`)

Firma acordada:

```python
def run_convergence_study(configs, simulator_factory=None, times=None) -> dict
```

- `configs`: secuencia de configuraciones con el mismo dominio físico y
  distinto `dx`/`dt` (25³, 50³, 100³).
- `simulator_factory`: opcional; por defecto debe usar el simulador de I1
  (`HeatSimulator.from_config`). Nunca un segundo simulador.
- `times`: instantes físicos comunes de comparación; si es `None`, I2 define
  y documenta el criterio (por ejemplo, `max_time` común).
- Retorno esperado: resultados por resolución, errores frente a solución
  analítica o referencia refinada y orden de convergencia observado:

```text
p = log(e_coarse / e_fine) / log(h_coarse / h_fine)
```

I2 debe documentar las claves definitivas del diccionario retornado en este
archivo.

## 5. Criterios de aceptación de I2

1. `validate_config` acepta todas las configuraciones válidas del repositorio y
   rechaza las deliberadamente inválidas con mensajes claros y sin excepciones.
2. Las pruebas de energía, límites térmicos y aislamiento pasan para el caso
   base y para máscaras con obstáculos (incluida `barrier_mask`) usando el
   simulador real de I1.
3. La comparación con la solución analítica de modos coseno muestra error
   decreciente al refinar `dx` y `dt`.
4. El estudio de convergencia usa exclusivamente el simulador de I1.
5. Las pruebas pendientes de `tests/test_validation.py` se convierten en
   pruebas activas (sin `xfail`) y pasan.
6. Los resultados de validación se exportan a `results/validation/` con
   unidades y parámetros documentados.
