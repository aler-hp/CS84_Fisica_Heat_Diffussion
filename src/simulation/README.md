# Módulo de simulación (`src/simulation/`)

> **V0.9.3 — fuente térmica permanente opcional.** `HeatSimulator` acepta
> `fixed_temperature_mask` y `fixed_temperature` (keyword-only) y los aplica en
> cada iteración física mediante `update_temperature`. `from_config` activa la
> fuente solo si `initial_conditions.maintain_hot_temperature` es `true`,
> fijando las celdas libres de la región caliente inicial a
> `initial_conditions.hot_temperature`; las celdas bloqueadas nunca cambian y
> quedan fuera de la fuente. Ausente o `false` conserva el comportamiento
> clásico sin fuentes y la conservación de energía. Con fuente activa la suma
> térmica aumenta, la media puede cambiar y la región caliente se define con
> `hot_region_size` (metros) centrada por `central_hot_region`. `reset()`
> restaura el campo inicial y mantiene la fuente activa. — Responsable: I1

## Objetivo del módulo

Implementar el autómata celular térmico tridimensional: evolución síncrona de
un campo de temperatura en °C sobre una malla cúbica con fronteras adiabáticas y
obstáculos perfectamente aislantes, reutilizando y extendiendo el simulador de
la segunda entrega (`simulacion_difusion.py`).

## Núcleo de la simulación

El núcleo físico del programa son estos tres módulos de `src/simulation/`:

- **[`initial_conditions.py`](initial_conditions.py)**: define `T(0)` mediante
  `central_hot_region()` y `uniform_field()`.
- **[`obstacles.py`](obstacles.py)**: define la máscara de obstáculos con
  `generate_obstacles()` (`random`, `ordered`, `grouped`, reproducibilidad y
  `protected_region`).
- **[`simulator.py`](simulator.py)**: concentra la evolución del autómata con
  `update_temperature()` (actualización síncrona, seis vecinos, fronteras
  adiabáticas, obstáculos aislantes y fuente fija opcional) y `HeatSimulator`
  (`from_config`, `step`, getters y `reset`).

```text
initial_conditions.py → T(0)
obstacles.py          → máscara de obstáculos
simulator.py          → evolución T(0) → T(1) → ... → T(n)
```

Estos tres módulos bastan para entender cómo se mueve el calor en el modelo.
Para interpretar los resultados reportados (métricas, homogenización,
difusividad efectiva y snapshots) se requieren además
[`src/metrics/`](../metrics/tracker.py) y
[`src/experimentation/session.py`](../experimentation/session.py).

## Naturaleza del trabajo

Programación científica en Python/NumPy. Se reutiliza el núcleo vectorizado ya
existente (actualización con seis vecinos ortogonales y `np.pad(..., mode="edge")`)
y se extiende para soportar obstáculos, distribuciones reproducibles y una
interfaz incremental limpia. No es un trabajo de interfaz gráfica ni de análisis.

## Conocimientos necesarios

- Ecuación de difusión explícita y número de Fourier `r = D·dt/dx²`.
- Indexación y vectorización con NumPy (máscaras booleanas, slicing, `pad`).
- Condición de estabilidad `r <= 1/6` y principio del máximo.
- Generación pseudoaleatoria reproducible (`numpy.random.default_rng`).
- Pruebas unitarias con Pytest.

## Responsabilidades

- Mantener y extender `HeatSimulator` según `contracts/interfaces.md`.
- Implementar `generate_obstacles` para `random`, `ordered` y `grouped`.
- Implementar la actualización con celdas bloqueadas (intercambio solo entre
  celdas libres vecinas; celdas bloqueadas invariantes).
- Proteger la región caliente inicial cuando corresponda.
- Garantizar getters sin mutación accidental y `reset()` exacto.
- Probar reproducibilidad, estabilidad, conservación de energía, límites
  térmicos y aislamiento (en coordinación con I2, sin duplicar su validación).

## Alcance obligatorio

1. `HeatSimulator.__init__(initial_temperature, mask, dx, dt, D)`:
   - valida formas, tipos, parámetros positivos y `r <= 1/6`;
   - copia las entradas para no depender de referencias externas.
2. `HeatSimulator.from_config(config)`:
   - deriva `dx` de `domain_size / grid_shape` y exige celdas cúbicas;
   - construye la condición inicial y la máscara de obstáculos;
   - parsea `simulation`, `physics` e `initial_conditions`.
3. `step(n=1)`: avance incremental de `n` pasos síncronos.
4. `get_temperature()`, `get_obstacles()`, `get_time()`: retornan copias/valores
   inmutables hacia el exterior.
5. `reset()`: restaura campo, máscara, tiempo e iteración iniciales.
6. `generate_obstacles(shape, density, distribution, seed=None, protected_region=None)`:
   - `True` = bloqueada; `density` es fracción `[0, 1]`;
   - `random`: reproducible con semilla;
   - `ordered`: determinista, independiente de la semilla;
   - `grouped`: reproducible con semilla, con cúmulos/regiones conexas;
   - celdas en `protected_region` siempre libres.
7. `central_hot_region(shape, dx, ambient, hot, region_size)`: ya implementado;
   mantener el comportamiento y añadir pruebas si se modifica.

## Funcionalidades opcionales

- Distribuciones de obstáculos adicionales (documentadas y validadas).
- Métrica de cuantificación de la diferencia entre `density` solicitada y
  `mask.mean()`.
- Propiedades de solo lectura (`r`, `dx`, `dt`, `D`).
- Cachés de vecinos o kernels para mejorar rendimiento sin cambiar el contrato.

## Archivos que debe desarrollar

- `src/simulation/simulator.py`: completar `update_temperature`, `step` y
  `from_config` para obstáculos; mantener la clase y el núcleo de referencia.
- `src/simulation/obstacles.py`: implementar `generate_obstacles`.
- `src/simulation/initial_conditions.py`: mantener/añadir condiciones iniciales.
- `notebooks/simulation_demo.ipynb`: ampliar con ejemplos de obstáculos.
- `tests/test_simulation.py`: convertir las pruebas `xfail` en pruebas activas
  y añadir las que correspondan.

## Interfaces que debe respetar

```python
class HeatSimulator:
    def __init__(self, initial_temperature, mask, dx, dt, D): ...
    @classmethod
    def from_config(cls, config): ...
    def step(self, n=1): ...
    def get_temperature(self): ...
    def get_obstacles(self): ...
    def get_time(self): ...
    def reset(self): ...

def generate_obstacles(shape, density, distribution, seed=None, protected_region=None): ...
def central_hot_region(shape, dx, ambient, hot, region_size): ...
```

Ver `contracts/interfaces.md` y `contracts/model_spec.md`. No cambiar firmas ni
unidades sin actualizar los contratos.

## Entradas y salidas

- **Entradas**: `initial_temperature` (`float64` 3D en °C), `mask` (`bool` 3D),
  `dx` (m), `dt` (s), `D` (m²/s), o una configuración JSON (`Config`).
- **Salidas**: campo actualizado 3D (`float64`), máscara booleana 3D y tiempo
  en segundos mediante métodos de acceso; máscara booleana en
  `generate_obstacles`; campo `float64` en `central_hot_region`.
- **Errores**: `ValueError`/`TypeError` por dimensiones, tipos, parámetros
  inválidos o inestabilidad (`r > 1/6`).

## Dependencias con otros módulos

- Solo depende de la biblioteca estándar y NumPy.
- **No** debe importar `validation`, `metrics`, `experimentation` ni
  `analysis` (evitar dependencias circulares).
- I2 valida el simulador; I3 mide sus campos; I4 lo orquesta. Este módulo no
  contiene visualización, estadísticas ni exportación.

## Datos de prueba disponibles

En `fixtures/sample_fields.npz` (ver `fixtures/README.md`):

- `uniform_field` / `uniform_mask`: campo uniforme.
- `hot_region_field` / `hot_region_mask`: región caliente central 3×3×3.
- `free_mask`: máscara completamente libre.
- `isolated_obstacles_mask`: obstáculos aislados.
- `barrier_mask` / `barrier_field`: barrera interna completa con valores basura.
- `reference_field` / `reference_mask`: configuración de referencia de la
  segunda entrega (25³, cubo central 5³).

Configuraciones: `configs/baseline.json` (caso base sin obstáculos),
`configs/pilot.json` (malla 9³ para pruebas rápidas),
`contracts/input_example.json` (con obstáculos aleatorios) y
`configs/experiment_plan.json` (plan de 45 ejecuciones).

## Ejemplo mínimo de uso

```python
import json
from pathlib import Path
import numpy as np
from simulation import HeatSimulator, central_hot_region

# Caso base sin obstáculos usando la configuración de referencia:
config = json.loads(Path("configs/baseline.json").read_text(encoding="utf-8"))
sim = HeatSimulator.from_config(config)
T0 = sim.get_temperature()
mask = sim.get_obstacles()
sim.step(10)
print(sim.get_time(), sim.get_temperature().max(), mask.sum())
assert np.isclose(sim.get_temperature().sum(), T0.sum())

# Campo y máscara personalizados:
field = central_hot_region((9, 9, 9), 0.001, 20.0, 80.0, (0.003, 0.003, 0.003))
mask = np.zeros((9, 9, 9), dtype=bool)
sim2 = HeatSimulator(field, mask, dx=0.001, dt=0.001, D=0.00011625)
sim2.step(5)
sim2.reset()
```

## Cómo reproducir el caso base y qué modifica I1

El caso base (sin obstáculos) se reproduce con `HeatSimulator.from_config`
sobre `configs/baseline.json`: malla 25³, `dx = dt = 0.001`, `D = 0.00011625`,
región central 5³ a 80 °C, fronteras adiabáticas y actualización síncrona. El
núcleo numérico es exactamente el de `simulacion_difusion.py` (vectorizado con
`np.pad(..., mode="edge")`).

**Modificaciones obligatorias de I1 respecto de la segunda entrega:**

1. Generalizar la actualización a obstáculos aislantes (sin intercambio
   libre-bloqueado ni bloqueado-bloqueado).
2. Implementar `generate_obstacles` con las tres distribuciones.
3. Integrar obstáculos y protección de la región caliente en `from_config`.
4. Mantener la interfaz incremental y el `reset` exacto con máscara.
5. Añadir pruebas de aislamiento, barreras y reproducibilidad de semillas.

## Algoritmos de distribución de obstáculos (implementación I1)

Todas las distribuciones bloquean un número objetivo
`n_target = round(density * N)` de celdas (acotado por las celdas no
protegidas), retornan una máscara `bool` y garantizan que
`protected_region` permanezca libre:

- `random`: muestreo uniforme sin reemplazo sobre las celdas no protegidas con
  `numpy.random.default_rng(seed)`. Reproducible con la misma semilla.
- `ordered`: red cúbica periódica determinista. Se asigna a cada celda la
  distancia cuadrática a su nodo más cercano de una red de espaciado
  `h = (N / n_target)^(1/3)` y se bloquean las `n_target` celdas con menor
  distancia (desempate por índice lineal). No usa `seed` y es completamente
  reproducible.
- `grouped`: cúmulos conexos (vecindad de seis caras). Desde semillas
  aleatorias se expande cada cúmulo por su frontera con
  `numpy.random.default_rng(seed)`, con tamaños acotados según la escala de la
  malla. Reproducible con la misma semilla.

Cuando la región protegida impide alcanzar la densidad solicitada, la densidad
efectiva `mask.mean()` es menor que `density` y se documenta como
`density_actual` en los resultados experimentales.

## Instrucciones para ejecutar sus pruebas

```bash
pytest tests/test_simulation.py -q
pytest -q
```

Las pruebas pendientes actuales están marcadas con `xfail(strict=True)`. Al
completar una funcionalidad, eliminar el `xfail` y verificar que la prueba pasa.

## Criterios de aceptación

1. `HeatSimulator` cumple todas las firmas de `contracts/interfaces.md`.
2. Caso base reproduce el núcleo de la segunda entrega y conserva la suma de
   temperaturas con error relativo menor que `1e-10` durante al menos 1000 pasos.
3. Se cumplen `r <= 1/6`, principio del máximo (`min` no disminuye, `max` no
   aumenta) y conservación de energía en celdas libres.
4. Una barrera interna completa impide todo intercambio entre las regiones que
   separa (la energía de cada lado se conserva por separado).
5. `generate_obstacles` es reproducible con la misma semilla, `ordered` es
   determinista y la región protegida nunca se bloquea.
6. `get_temperature`, `get_obstacles` no permiten mutar el estado interno;
   `reset` restaura exactamente campo, máscara y tiempo.
7. No existe lógica de visualización, métricas ni exportación en el módulo.

## Productos que debe entregar

- Código implementado y documentado en `src/simulation/`.
- Pruebas activas en `tests/test_simulation.py` (sin `xfail` pendientes de I1).
- `notebooks/simulation_demo.ipynb` actualizado con la demostración completa.
- Breve nota en `src/simulation/README.md` con los algoritmos de distribución
  elegidos y sus propiedades.

## Actividades que quedan fuera de su responsabilidad

- Validación matemática formal, solución analítica y convergencia (I2).
- Cálculo de métricas, homogenización y difusividad efectiva (I3).
- Orquestación de experimentos, exportación y GUI (I4).
- Estadísticas, tablas y gráficas de análisis (I5).
- Elegir biblioteca gráfica definitiva.

## Checklist de implementación

- [x] Revisar `contracts/model_spec.md` y `contracts/interfaces.md`.
- [x] Generalizar `update_temperature` a máscaras con celdas bloqueadas.
- [x] Implementar `random` reproducible y probar semillas.
- [x] Implementar `ordered` determinista.
- [x] Implementar `grouped` reproducible y con cúmulos.
- [x] Respetar `protected_region` en todas las distribuciones.
- [x] Integrar obstáculos en `from_config` (protección de región caliente).
- [x] Verificar getters inmutables y `reset` exacto con máscara.
- [x] Añadir pruebas de barrera aislante, energía y límites térmicos.
- [x] Convertir los `xfail` de `tests/test_simulation.py` en pruebas activas.
- [x] Actualizar `notebooks/simulation_demo.ipynb` y el README.
