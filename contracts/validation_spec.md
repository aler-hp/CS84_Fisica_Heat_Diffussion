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

### Implementación de I2

`src/validation/verification.py::validate_config` ya comprueba:

1. `schema_version == "1.0"`, `experiment_id` y `run_id` no vacíos.
2. `domain_size` y `grid_shape` tridimensionales positivos; **celdas cúbicas**
   (`dx = dy = dz`, tolerancia relativa `1e-9`).
3. `diffusivity > 0`, `boundary_condition == "adiabatic"`.
4. `dt > 0`, `max_time > 0`, `stop_on_homogenization` booleano.
5. Estabilidad `r = D · dt / dx² <= 1/6` (error si se supera; advertencia si
   `r > 0.99/6`).
6. Condición inicial `central_hot_region`: temperaturas finitas con
   `hot > ambient`, `hot_region_size` positivo, contenido en el dominio y sin
   exceder las celdas de la malla; `maintain_hot_temperature` opcional debe ser
   booleano (ausente equivale a `false`).
7. Obstáculos: distribución en `{none, random, ordered, grouped}`, densidad
   como fracción en `[0, 1]`, semilla entera para `random`/`grouped`
   (`ordered` admite `null`), `none` exige densidad `0`, y
   `protect_hot_region` booleano.
8. Evaluación: umbrales positivos, `metric_interval_steps >= 1`,
   `snapshot_interval_steps >= 1` o `null`, y ventana de difusividad `null` o
   `[t0, t1]` con `0 <= t0 < t1 <= max_time`.

Reglas adicionales: semilla entera no negativa; error si no queda ninguna celda libre; advertencia si la región caliente necesita redondeo, si la densidad se reduce por protección o si no cabe un paso temporal completo. Se conserva la densidad efectiva que produce I1.

Con `maintain_hot_temperature = true` la validación acepta la configuración
pero emite advertencias explícitas: la conservación de energía térmica no es
aplicable, la difusividad efectiva basada en el segundo momento no debe
interpretarse como difusión libre y la simulación no forma parte del diseño
experimental oficial de 45 ejecuciones.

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
claves indicadas. Las funciones están implementadas y las entradas incompatibles producen `ValueError`.

### `check_energy_conservation(initial_temperature, final_temperature, mask=None, rtol=1e-10, atol=1e-8)`

- Suma la temperatura sobre celdas libres en ambos campos.
- `absolute_error = |sum_final − sum_inicial|`.
- `relative_error = absolute_error / max(|sum_inicial|, eps)`.
- Criterio: `absolute_error <= atol + rtol · |sum_inicial|`.
- Claves: `passed, applicable, initial_sum, final_sum, absolute_error,
  relative_error, tolerance, message`.
- Con `maintain_hot_temperature=True` retorna `applicable=False`,
  `passed=None` y mensaje de no aplicabilidad (la fuente introduce energía).

### `check_temperature_bounds(temperature, initial_min, initial_max, mask=None, atol=1e-9)`

- Principio del máximo para difusión sin fuentes: la temperatura en celdas
  libres no debe salir del rango inicial.
- Criterio: `min_free >= initial_min − atol` y
  `max_free <= initial_max + atol`.
- Claves: `passed, minimum, maximum, initial_min, initial_max, message`.

### `check_obstacle_insulation(initial_temperature, final_temperature, mask, atol=1e-12)`

- Verifica que las celdas bloqueadas no cambian: cambio máximo
  `max |T_final[mask] − T_inicial[mask]| <= atol`.
- La invariancia no demuestra por sí sola flujo nulo. `scenarios.isolation_study` ejecuta una barrera completa en cada eje, con dos regiones uniformes a distinta temperatura, compara dos valores distintos en las celdas bloqueadas y usa un control sin barrera.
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

Implementación: la referencia es la serie de cosenos de la caja caliente
continua (producto de tres expansiones 1D); `simulator_factory(config)` usa
por defecto `HeatSimulator.from_config`. Se exige caja alineada y centrada
exactamente, mismo dominio, D y condición inicial, sin obstáculos. Los tiempos
son múltiplos de todos los dt; por defecto se usa el menor max_time común.
El tiempo cero no se usa para calcular órdenes. Retorno:

- `reference`: identificador de referencia continua.
- `times_s`: tiempos de comparación en segundos.
- `resolutions`: filas con `run_id`, `grid_shape`, `dx` (m), `dt` (s), `r`,
  `time_s`, `steps`, `rmse` (°C).
- `orders`: lista de `{time_s, orders}` con órdenes de los pares consecutivos
  de mallas gruesa a fina; `observed_orders`: órdenes del último tiempo.

Ensayos adicionales: `smooth_mode_study` compara con un modo coseno suave;
`scenarios.temporal_study` mantiene dx fijo y compara con la solución exacta
del sistema semidiscreto para aislar el error temporal. `physical_study`
comprueba todos los pasos de cuatro geometrías; `validation.report` exporta
CSV, JSON y PNG reales. No se ejecutan las 45 simulaciones experimentales.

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
