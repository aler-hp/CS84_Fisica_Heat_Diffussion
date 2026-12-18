# Heat Diffusion Modular — Simulación de difusión térmica 3D con obstáculos

<p align="center">
  <img src="docs/gui_simulation.gif" alt="Captura animada de la simulaci?n interactiva en la GUI" width="900">
</p>

## 1. Objetivo del proyecto

Simulación modular de difusión térmica mediante autómatas celulares
tridimensionales en medios con obstáculos aislantes. El proyecto se organiza en
módulos con interfaces y contratos definidos en `contracts/`:

- `src/simulation`: simulador térmico, condiciones iniciales y obstáculos.
- `src/validation`: validación matemática y numérica.
- `src/metrics`: métricas espaciales/temporales y registro incremental.
- `src/experimentation`: configuración, ejecución, exportación, preflight, CLI
  y visualización.
- `src/gui`: GUI PySide6 con visor PyVista/PyVistaQt y simulación interactiva.
- `src/analysis`: carga de resultados, estadísticas, tablas y gráficas.

Los datos de `fixtures/` son sintéticos y se usan para pruebas de contrato e
infraestructura.

## 2. Núcleo de la simulación

El núcleo físico del programa está formado por tres módulos de
`src/simulation/`; con ellos queda determinado cómo evoluciona el campo
térmico:

| Archivo | Responsabilidad en el núcleo |
|---|---|
| [`initial_conditions.py`](src/simulation/initial_conditions.py) | Construye `T(0)` con `central_hot_region()` (ambiente + región caliente cúbica centrada) y `uniform_field()`. |
| [`obstacles.py`](src/simulation/obstacles.py) | Construye la máscara booleana de obstáculos con `generate_obstacles()` (`random`, `ordered`, `grouped`, semillas reproducibles) y respeta `protected_region`. |
| [`simulator.py`](src/simulation/simulator.py) | Evoluciona el autómata: `update_temperature()` aplica un paso síncrono con seis vecinos, fronteras adiabáticas, obstáculos aislantes y fuente de temperatura fija opcional; `HeatSimulator` mantiene el estado y `from_config()`, `step()`, getters y `reset()`. |

```text
initial_conditions.py  →  T(0)
obstacles.py           →  máscara de obstáculos
simulator.py           →  T(1), T(2), ..., T(n)  (update_temperature / step)
```

Con esos tres módulos y una configuración concreta (`domain`, `physics`,
`simulation`, `initial_conditions`, `obstacles`) se puede reproducir el
comportamiento físico del autómata. Los parámetros `maintain_hot_temperature`
activan en [`simulator.py`](src/simulation/simulator.py) una fuente térmica
fija opcional.

Para entender **los resultados reportados** (series temporales, homogenización,
difusividad efectiva, snapshots y resúmenes) hay que añadir
[`src/metrics/`](src/metrics/spatial.py)
([`spatial.py`](src/metrics/spatial.py),
[`temporal.py`](src/metrics/temporal.py),
[`tracker.py`](src/metrics/tracker.py)) para calcular las métricas y
[`src/experimentation/session.py`](src/experimentation/session.py) para decidir
cada cuántos pasos se registran, cuándo se detiene la simulación y cómo se
ensamblan los resultados. La validación
([`src/validation/`](src/validation/verification.py)), la orquestación por
lotes/CLI/exportación ([`runner.py`](src/experimentation/runner.py),
[`exporter.py`](src/experimentation/exporter.py),
[`preflight.py`](src/experimentation/preflight.py)) y la GUI/visualización
([`src/gui/`](src/gui/window.py)) están fuera del núcleo de evolución.

## 3. Modelo físico utilizado

- Campo térmico `T`: `numpy.ndarray` tridimensional `float64` en °C.
- Máscara de obstáculos `mask`: `numpy.ndarray` booleano de la misma forma;
  `True` = celda bloqueada, `False` = celda libre. Las temperaturas en celdas
  bloqueadas no tienen significado físico.
- Unidades: temperatura °C, distancia m, tiempo s, difusividad m²/s.
- Actualización síncrona, seis vecinos ortogonales, fronteras externas
  adiabáticas y obstáculos perfectamente aislantes. Opcionalmente puede
  activarse una fuente térmica fija (`initial_conditions.maintain_hot_temperature`).
- Regla de actualización explícita con intercambio térmico **solo entre celdas
  libres vecinas**.
- Condición de estabilidad: `r = D · dt / dx² <= 1/6`.
- Dominio inicial: cobre, `0.025 m` de lado, malla `25³`, `dx = 0.001 m`,
  `dt = 0.001 s`, `D = 0.00011625 m²/s`, ambiente `20 °C`, región caliente
  central `0.005³ m` a `80 °C`, `t_max = 2 s`.
- Umbrales iniciales: varianza `0.01 K²`, rango térmico `0.5 °C`; métricas
  cada iteración, snapshots cada 50 iteraciones.
- Generación reproducible de obstáculos con semilla; la región caliente inicial
  se protege cuando `protect_hot_region = true`.

Especificación completa: [`contracts/model_spec.md`](contracts/model_spec.md).

## 4. Instalación local

Requisitos: Python 3.10 o superior.

```bash
python -m venv .venv
# Windows (PowerShell): .\.venv\Scripts\Activate.ps1
# Linux/macOS: source .venv/bin/activate
python -m pip install -e ".[dev]"     # incluye Pytest y Jupyter para notebooks
# GUI opcional (PySide6 + PyVista + PyVistaQt):
python -m pip install -e ".[gui]"
# Alternativa: python -m pip install -e . && python -m pip install -r requirements.txt
```

PySide6, PyVista y PyVistaQt se mantienen como **dependencias opcionales**
(`extra` `gui`): instalar o ejecutar el proyecto desde terminal no requiere
bibliotecas gráficas.

Verificar la instalación:

```bash
python -c "import simulation, validation, metrics, experimentation, analysis; print('OK')"
python fixtures/generate_fixtures.py
python -m pytest
python app.py
```

## 5. Estructura del repositorio

```text
heat-diffusion/
├── README.md                 # este archivo
├── AGENTS.md                 # guía breve para agentes de programación
├── pyproject.toml            # empaquetado e instalación editable
├── requirements.txt
├── .gitignore
├── .gitattributes            # normalización de finales de línea
├── app.py                    # punto de entrada de la GUI (PySide6 opcional)
├── simulacion_difusion.py    # código original de la segunda entrega (referencia)
├── src/
│   ├── simulation/           # HeatSimulator, obstáculos, condiciones iniciales
│   ├── validation/           # validate_config, analítica, verificación, convergencia
│   ├── metrics/              # métricas espaciales, temporales y tracker
│   ├── experimentation/      # runner, exporter, preflight, CLI, visualization
│   ├── gui/                  # GUI PySide6 + visor PyVista + simulación interactiva
│   └── analysis/             # load_results, statistics, plots, tables
├── contracts/                # especificaciones e interfaces (fuente de verdad)
├── configs/                  # baseline, pilot, experiment_plan, validation, demo/
├── docs/                     # demonstration.md (guía de demostración)
├── scripts/                  # verify_final_integration.py
├── fixtures/                 # datos sintéticos, generador y mocks
├── notebooks/                # notebooks de ejemplo
├── tests/                    # pruebas de infraestructura e integración
└── results/                  # validation/, experiments/, pilot_real/, analysis/,
                              # readiness/, gui_benchmarks/, benchmarks/
```

Cada paquete de `src/` incluye un `README.md` con su documentación técnica.

## 6. Dependencias entre componentes

```mermaid
flowchart TD
    CFG["Configuración JSON"] --> VAL["Validación de parámetros"]
    VAL --> SIM["Simulador térmico"]
    SIM --> MET["Registro de métricas"]
    MET --> EXP["Experimentación y visualización"]
    EXP --> OUT["Resultados CSV / NPZ / JSON"]
    OUT --> ANA["Análisis estadístico"]

    VAL -. "pruebas sobre el simulador" .-> SIM
    SIM -. "implementación validada" .-> VAL
    SYN["Campos térmicos sintéticos (fixtures)"] -. "pruebas independientes" .-> MET
    MOCK["Mocks explícitos (fixtures/)"] -. "flujo de pruebas" .-> EXP
```

- **`validation` valida `simulation`** mediante la solución analítica, RMSE,
  conservación de energía, límites térmicos, aislamiento y convergencia.
- **`metrics` es independiente** del simulador y la validación: calcula
  métricas sobre campos térmicos y puede probarse con `fixtures/sample_fields.npz`.
- **`experimentation` integra** validación, simulador y métricas, y permite
  usar mocks explícitos para pruebas de ejecución y exportación.
- **`gui`** reutiliza `experimentation` y `simulation` para la ejecución
  interactiva y la visualización.
- **`analysis` solo depende del contrato de salida** (`summary.csv`,
  `timeseries.csv`, `configurations.json`, `metadata.json`), por lo que puede
  analizar tanto fixtures sintéticos como resultados reales.

No existen dependencias circulares: `analysis` no importa módulos de
simulación; `simulation` no importa validación, métricas ni visualización.

## 7. Ejecución desde Google Colab

1. Subir o clonar el repositorio en Colab (o montar Google Drive con la
   carpeta del proyecto) y entrar en la carpeta raíz.
2. Instalar el proyecto en modo editable:

   ```python
   %pip install -e .
   ```

3. Si se ejecuta desde una carpeta distinta, añadir `src/` al `sys.path`:

   ```python
   import sys
   sys.path.insert(0, "/content/heat-diffusion/src")
   ```

4. Los notebooks de `notebooks/` incluyen una celda de instalación con
   instrucciones para local y Colab y localizan la raíz del repositorio.
5. Para regenerar fixtures en Colab: `!python fixtures/generate_fixtures.py`.

## 8. Ejecuci?n de pruebas

```bash
python -m pytest
```

Las dependencias gr?ficas opcionales se omiten si no est?n instaladas.
En entornos sin pantalla: `QT_QPA_PLATFORM=offscreen` y `PYVISTA_OFF_SCREEN=true`.
