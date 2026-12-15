# Módulo de validación (`src/validation/`) — Responsable: I2

## Objetivo del módulo

Validar matemática y numéricamente el simulador desarrollado por I1:
configuraciones, estabilidad, conservación de energía, límites térmicos,
aislamiento de obstáculos, comparación con soluciones analíticas y convergencia
espacial/temporal.

## Naturaleza del trabajo

Análisis numérico y verificación de software científico. **I2 valida el
simulador de I1 y no debe implementar un segundo simulador independiente.**
Puede usar `HeatSimulator` (o una fábrica inyectada con su interfaz) y datos
sintéticos de `fixtures/`.

## Conocimientos necesarios

- Ecuación de difusión, series de Fourier y condiciones de frontera de Neumann.
- Error cuadrático medio, orden de convergencia y refinamiento de malla.
- Conservación de energía y principio del máximo en métodos explícitos.
- NumPy y Pytest.

## Responsabilidades

- Mantener y ampliar `validate_config(config)`.
- Implementar `analytical_solution` (modos coseno) y `calculate_rmse`.
- Implementar `check_energy_conservation`, `check_temperature_bounds` y
  `check_obstacle_insulation`.
- Implementar `run_convergence_study` usando el simulador de I1.
- Validar los parámetros experimentales (25³, 50³, 100³) y documentar
  resultados en `results/validation/` y en el notebook.

## Alcance obligatorio

1. `validate_config` acepta configuraciones válidas y rechaza inválidas sin
   lanzar excepciones, devolviendo `valid`, `errors`, `warnings` y
   `derived_parameters` (`dx`, `dy`, `dz`, `r`).
2. Verificar celdas cúbicas, `r <= 1/6`, unidades/valores y coherencia de
   obstáculos, región caliente y evaluación (ver `contracts/validation_spec.md`).
3. Comprobar conservación de energía en celdas libres, límites térmicos y
   aislamiento de obstáculos sobre el simulador real de I1.
4. Comparar el simulador con `analytical_solution` y calcular RMSE.
5. Ejecutar convergencia con las configuraciones de 25³, 50³ y 100³
   (`configs/validation.json`), manteniendo el dominio físico.
6. Marcar claramente las limitaciones y no usar resultados sintéticos como
   evidencia de validez física.

## Funcionalidades opcionales

- Estudios de sensibilidad a `r` (cerca del límite 1/6).
- Validación adicional con solución manufacturada.
- Exportación de informes JSON/CSV de validación a `results/validation/`.
- Estimación de orden de convergencia temporal y espacial por separado.

## Archivos que debe desarrollar

- `src/validation/verification.py`: ampliar `validate_config`; implementar las
  tres comprobaciones físicas.
- `src/validation/analytical.py`: implementar solución analítica y RMSE.
- `src/validation/convergence.py`: implementar el estudio de refinamiento.
- `notebooks/validation.ipynb`: completar secciones TODO y presentar resultados.
- `tests/test_validation.py`: convertir los `xfail` en pruebas activas y
  añadir las necesarias.

## Interfaz que debe respetar

```python
def validate_config(config) -> dict: ...
def analytical_solution(grid_shape, domain_size, diffusivity, times,
                        modes, coefficients, ambient_temperature=0.0) -> np.ndarray: ...
def calculate_rmse(numerical, analytical, mask=None) -> float: ...
def check_energy_conservation(initial_temperature, final_temperature,
                              mask=None, rtol=1e-10, atol=1e-8) -> dict: ...
def check_temperature_bounds(temperature, initial_min, initial_max,
                             mask=None, atol=1e-9) -> dict: ...
def check_obstacle_insulation(initial_temperature, final_temperature,
                              mask, atol=1e-12) -> dict: ...
def run_convergence_study(configs, simulator_factory=None, times=None) -> dict: ...
```

Detalles y claves de retorno en `contracts/interfaces.md` y
`contracts/validation_spec.md`.

## Entradas y salidas

- **Entradas**: configuración individual (`Config`), campos `float64` 3D en °C,
  máscaras booleanas, `dx`, tolerancias, listas de configuraciones de
  convergencia y fábrica opcional de simulador.
- **Salidas**: diccionario de validación con `valid/errors/warnings/derived_parameters`;
  campos analíticos `(n_times, nx, ny, nz)`; RMSE escalar; diccionarios con
  `passed`, métricas y `message`; diccionario con resultados de convergencia.
- **Errores**: `ValueError` por entradas incoherentes en funciones numéricas;
  `validate_config` nunca lanza por contenido inválido.

## Dependencias con otros módulos

- Depende de **I1** (`simulation.HeatSimulator`) para ejecutar las pruebas de
  verificación y convergencia. No debe reimplementar el autómata.
- No depende de I3, I4 ni I5.
- I4 llama a `validate_config` antes de cada ejecución.

## Datos de prueba disponibles

- `configs/validation.json`: `configs.stable`, `configs.unstable` y
  `configs.convergence` (25³/`dt=0.001`, 50³/`dt=0.00025`,
  100³/`dt=0.0000625`, mismo dominio `0.025 m`).
- `configs/baseline.json`, `configs/pilot.json`,
  `contracts/input_example.json`.
- `fixtures/sample_fields.npz`: `uniform_field`, `hot_region_field`,
  `reference_field`, `barrier_field`/`barrier_mask`,
  `metrics_two_level_field` con valores verificables a mano.
- `fixtures/mock_validation.py`: mock solo para pruebas de I4; **no** usarlo
  como validación real.

## Ejemplo mínimo de uso

```python
import json
from pathlib import Path
from validation import validate_config

bundle = json.loads(Path("configs/validation.json").read_text(encoding="utf-8"))
print(validate_config(bundle["configs"]["stable"]))
print(validate_config(bundle["configs"]["unstable"]))
# {'valid': True, ..., 'derived_parameters': {'dx': 0.001, ..., 'r': 0.11625}}
# {'valid': False, 'errors': ['Configuracion inestable: ...'], ...}
```

Cuando I2 implemente las comprobaciones:

```python
import numpy as np
from validation import check_energy_conservation, check_obstacle_insulation

with np.load("fixtures/sample_fields.npz") as data:
    T0 = data["reference_field"]
    barrier = data["barrier_field"]
    barrier_mask = data["barrier_mask"]

print(check_energy_conservation(T0, T0))
print(check_obstacle_insulation(barrier, barrier, barrier_mask))
```

## Instrucciones para ejecutar sus pruebas

```bash
pytest tests/test_validation.py -q
pytest -q
```

## Criterios de aceptación

1. `validate_config` acepta los casos válidos y rechaza los inválidos con
   mensajes claros.
2. Las comprobaciones de energía, límites y aislamiento pasan para el caso base
   y para máscaras con obstáculos del simulador de I1.
3. La solución analítica y el RMSE están implementados y la convergencia usa
   únicamente el simulador de I1.
4. Las pruebas `xfail` de `tests/test_validation.py` se convierten en pruebas
   activas y pasan.
5. Resultados de validación documentados y reproducibles.

## Productos que debe entregar

- Código en `src/validation/`.
- Pruebas activas en `tests/test_validation.py`.
- `notebooks/validation.ipynb` con resultados.
- Informe/archivos de validación en `results/validation/`.
- Actualización de `contracts/validation_spec.md` si se añaden reglas o claves.

## Actividades que quedan fuera de su responsabilidad

- Implementar o modificar el simulador (I1).
- Definir métricas de homogenización o difusividad efectiva (I3).
- Ejecutar las 45 simulaciones experimentales (I4).
- Análisis estadístico comparativo (I5).
- Desarrollar interfaz gráfica.

## Checklist de implementación

- [ ] Revisar `contracts/validation_spec.md`, `contracts/model_spec.md` e
      `contracts/interfaces.md`.
- [ ] Ampliar y probar `validate_config` con todos los configs.
- [ ] Implementar `analytical_solution` y `calculate_rmse`.
- [ ] Implementar `check_energy_conservation`.
- [ ] Implementar `check_temperature_bounds`.
- [ ] Implementar `check_obstacle_insulation` (incluida interfaz libre-bloqueada).
- [ ] Implementar `run_convergence_study` usando `HeatSimulator`.
- [ ] Ejecutar validación con 25³, 50³ y 100³ y documentar resultados.
- [ ] Convertir los `xfail` de `tests/test_validation.py` en pruebas activas.
- [ ] Actualizar `notebooks/validation.ipynb` y el README.
