# Especificación del modelo físico y numérico

## 1. Ecuación y dominio

Se simula la difusión térmica tridimensional en un medio con obstáculos
perfectamente aislantes mediante un autómata celular síncrono sobre una malla
cúbica uniforme:

```text
∂T/∂t = D ∇²T      en celdas libres
```

- Dominio físico inicial: cubo de cobre de `0.025 × 0.025 × 0.025 m`.
- Malla inicial: `25 × 25 × 25` celdas, con `dx = dy = dz = 0.001 m`.
- La implementación actual **exige celdas cúbicas**:
  `domain_size[i] / grid_shape[i]` debe ser igual en x, y, z.
- Vecindario: seis vecinos ortogonales (`±x, ±y, ±z`).
- Actualización **síncrona**: todas las celdas se actualizan con el estado del
  paso anterior.
- Fronteras externas **adiabáticas** (flujo nulo): se implementan replicando
  la capa límite (`np.pad(..., mode="edge")`, equivalente a vecino fantasma
  igual a la celda frontera).
- Obstáculos **perfectamente aislantes**: una celda bloqueada no intercambia
  calor con sus vecinas y no modifica su propio valor durante la simulación.
- Por defecto, sin fuentes continuas de calor
  (`initial_conditions.maintain_hot_temperature` ausente o `false`).
- Modo opcional avanzado (V0.9.3): si
  `initial_conditions.maintain_hot_temperature` es `true`, las celdas libres
  de la región caliente inicial se mantienen a `initial_conditions.hot_temperature`
  en cada iteración física como única fuente térmica permanente, fija e
  inmóvil. No se admiten fuentes múltiples, móviles o variables en el tiempo.
  La región caliente se define con `hot_region_size` (metros, derivado de
  `celdas · dx`) y se centra con el generador `central_hot_region`.

## 2. Convenciones de datos y unidades

| Magnitud | Tipo / unidad |
|---|---|
| Campo térmico `T` | `numpy.ndarray` tridimensional `float64`, °C |
| Máscara de obstáculos `mask` | `numpy.ndarray` tridimensional `bool`, misma forma que `T` |
| Paso espacial `dx` | metros (m) |
| Paso temporal `dt` | segundos (s) |
| Tiempo `t` | segundos (s) |
| Difusividad `D` | m²/s |
| Varianza térmica | K² (equivalente numérico a °C² en diferencias) |
| Gradiente térmico | K/m |
| Segundo momento espacial | m² |

Convenciones de la máscara:

- `True` → celda bloqueada (obstáculo).
- `False` → celda libre.
- Las temperaturas almacenadas en celdas bloqueadas **no tienen significado
  físico** y deben excluirse de métricas y validaciones.
- `T` y `mask` deben tener exactamente la misma forma tridimensional.

## 3. Regla de actualización

En el caso sin obstáculos, con `r = D · dt / dx²`, la actualización explícita es:

```text
T_i^{n+1} = T_i^n + r · (Σ_{j∈N(i)} T_j^n − 6 · T_i^n)
```

donde `N(i)` son los seis vecinos ortogonales, usando el criterio adiabático en
las fronteras externas. Esta regla es la reutilizada de la segunda entrega
(`simulacion_difusion.py`) para el caso base.

Con obstáculos, la regla debe considerar **únicamente el intercambio entre
celdas libres vecinas**:

```text
T_i^{n+1} = T_i^n + r · Σ_{j∈N(i), j libre} (T_j^n − T_i^n)      si i es libre
T_i^{n+1} = T_i^n                                                 si i está bloqueada
```

Propiedades exigidas:

- Conservación de la energía térmica en celdas libres (suma de temperaturas
  sobre celdas libres invariante salvo error de redondeo) en el modo sin
  fuente permanente.
- Con `maintain_hot_temperature = true`, la suma de temperaturas de celdas
  libres aumenta al introducir energía la fuente fija; la conservación de
  energía deja de ser un criterio aplicable y la temperatura media puede
  cambiar. Las celdas bloqueadas siguen siendo invariantes (si un obstáculo
  coincide con la región caliente cuando `protect_hot_region = false`, la celda
  bloqueada no se fija).
- Las celdas bloqueadas no cambian su valor.
- Una barrera interna completa divide el dominio en regiones térmicamente
  independientes.

### Condición de estabilidad

El modelo explícito es estable solo si:

```text
r = D · dt / dx² <= 1/6
```

Configuraciones con `r > 1/6` deben ser rechazadas por `validate_config` y por
el constructor de `HeatSimulator`. La frontera `r = 1/6` es el límite teórico;
`validate_config` emite una advertencia si `r > 0.99/6`.

## 4. Condición inicial

`central_hot_region(shape, dx, ambient, hot, region_size)`:

- Campo `float64` inicializado en `ambient` (°C).
- Región central cúbica con valor `hot` (°C).
- Número de celdas calientes por eje: `max(1, round(region_size[eje] / dx))`.
- Ventana centrada con `start = (n − count) // 2`.
- Si la región excede el dominio en algún eje se lanza `ValueError`.

Caso base: `ambient = 20 °C`, `hot = 80 °C`,
`region_size = (0.005, 0.005, 0.005) m`, `dx = 0.001 m` → `5×5×5 = 125`
celdas calientes centradas (índices 10..14 en cada eje de la malla 25³).

## 5. Obstáculos

Interfaz: `generate_obstacles(shape, density, distribution, seed=None, protected_region=None)`.

- `density` es una **fracción** en `[0, 1]` (no porcentaje).
- Retorna una máscara booleana de forma `shape`.
- `protected_region`: máscara booleana opcional; las celdas `True` deben
  permanecer libres. Si `protect_hot_region` es `true` en la configuración, la
  región caliente inicial se pasa como región protegida.
- La densidad efectiva (`density_actual`) es la fracción de celdas bloqueadas
  de la máscara resultante: `mask.mean()`. Puede diferir de `density_requested`
  por redondeo o por la protección de la región caliente.

Distribuciones exigidas (implementación definitiva: I1):

| Nombre | Propiedades contractuales |
|---|---|
| `random` | Estocástica, reproducible con `seed` entera. |
| `ordered` | Determinista, no depende de la semilla (`seed = null` permitido). |
| `grouped` | Estocástica, reproducible con `seed`, con obstáculos formando cúmulos o regiones conexas. |
| `none` | Sin obstáculos (`density = 0`, `seed = null`); usado por el caso base. No se pasa a `generate_obstacles`: el configurador crea una máscara vacía. |

I1 debe documentar en `src/simulation/README.md` el algoritmo concreto de cada
distribución y comprobar reproducibilidad con la misma semilla.

## 6. Parámetros experimentales iniciales

| Parámetro | Valor |
|---|---|
| Material | Cobre |
| Dimensiones físicas | `0.025 × 0.025 × 0.025 m` |
| Resolución | `25 × 25 × 25` |
| Paso espacial | `0.001 m` |
| Paso temporal | `0.001 s` |
| Difusividad | `0.00011625 m²/s` |
| Temperatura ambiental | `20 °C` |
| Temperatura central | `80 °C` |
| Tamaño de región caliente | `0.005 × 0.005 × 0.005 m` |
| Tiempo máximo | `2.0 s` |
| Umbral de varianza | `0.01 K²` |
| Umbral de rango térmico | `0.5 °C` |
| Registro de métricas | cada iteración (`metric_interval_steps = 1`) |
| Capturas del campo térmico | cada 50 iteraciones (`snapshot_interval_steps = 50`) |
| Difusividad de referencia | `401 / (8960 · 385) ≈ 0.00011625 m²/s` |

El horizonte temporal, los umbrales y la resolución están sujetos a validación
posterior por I2 e I3.

## 7. Diseño experimental

El plan maestro (`configs/experiment_plan.json`) se expande a **45
configuraciones individuales** correspondientes a **13 escenarios distintos**:

| Escenario | Repeticiones | Semillas |
|---|---:|---|
| Base sin obstáculos (`none`, densidad 0) | 1 | — |
| Cada una de 4 densidades × `random` | 5 | 42, 43, 44, 45, 46 |
| Cada una de 4 densidades × `ordered` | 1 | determinista (`null`) |
| Cada una de 4 densidades × `grouped` | 5 | 42, 43, 44, 45, 46 |

- Densidades: `0.05`, `0.10`, `0.20`, `0.30` (fracciones).
- Total: `1 + 4 · (5 + 1 + 5) = 45`.
- Escenarios: `1 + 4 · 3 = 13`.
- Convención de `run_id`:
  - base: `baseline`;
  - estocásticas: `<distribución>_<porcentaje 2 dígitos>_seed<semilla>`
    (ejemplo: `random_20_seed42`);
  - ordenada: `ordered_<porcentaje 2 dígitos>` (ejemplo: `ordered_20`).
- Las pruebas de validación y convergencia (`configs/validation.json`) **no**
  forman parte de estas 45 ejecuciones.

## 8. Resoluciones de validación

`configs/validation.json` propone, manteniendo el dominio físico de `0.025 m`:

| Resolución | `dx` (m) | `dt` inicial (s) | `r` |
|---|---|---|---|
| 25³ | 0.001 | 0.001 | 0.11625 |
| 50³ | 0.0005 | 0.00025 | 0.11625 |
| 100³ | 0.00025 | 0.0000625 | 0.11625 |

El horizonte de estas configuraciones es una propuesta inicial ajustable por I2.
