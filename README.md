# Heat Diffusion Modular — Simulación de difusión térmica 3D con obstáculos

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

## 4. Estructura del repositorio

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

## 5. Dependencias entre componentes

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

## 6. Instalación local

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

## 8. Uso de datos sintéticos

- Todo lo generado por `fixtures/generate_fixtures.py` y por los mocks en
  `fixtures/` es **sintético** y sirve solo para pruebas de infraestructura,
  contratos y flujo de ejecución.
- Los mocks **no** resuelven la ecuación de difusión ni implementan las
  métricas reales; no deben usarse para justificar conclusiones científicas.
- Los mocks se seleccionan de forma explícita pasándolos a `run_experiment`;
  nunca se mezclan silenciosamente con la implementación real.
- Los resultados exportados con `origin="synthetic"` quedan marcados en
  `metadata.json` y deben almacenarse en un directorio separado de los reales.
- Para usar resultados reales en `analysis.load_results` basta apuntar a un
  directorio con `summary.csv`, `timeseries.csv`, `configurations.json` y
  `metadata.json`.

## 9. Ejecución de pruebas

```bash
python -m pytest
```

`python -m pytest` funciona siempre que el intérprete tenga Pytest instalado,
incluso si el directorio de scripts del usuario no está en el `PATH`.

Las pruebas de widgets de la GUI (`tests/test_gui.py`) requieren PySide6 y se
omiten automáticamente si no está instalado; las del controlador y la lógica
de configuración se ejecutan siempre. Las pruebas del visor
(`tests/test_visualization.py`) requieren además PyVista y PyVistaQt. Las
pruebas del controlador interactivo (`tests/test_controller.py`) no requieren
Qt. La integración y los escenarios demo se verifican en
`tests/test_final_integration.py` y con
`scripts/verify_final_integration.py`. En entornos sin pantalla se usa
`QT_QPA_PLATFORM=offscreen` y `PYVISTA_OFF_SCREEN=true`.

## 10. Flujo de experimentación

1. Cargar `configs/experiment_plan.json`.
2. `configs = expand_experiment_plan(plan)` → 45 configuraciones individuales.
3. Ejecutar con los componentes reales:

   ```python
   import json
   from pathlib import Path
   from experimentation import expand_experiment_plan, run_experiment_batch, export_results

   plan = json.loads(Path("configs/experiment_plan.json").read_text(encoding="utf-8"))
   configs = expand_experiment_plan(plan)
   print(len(configs), len({c["run_id"] for c in configs}))  # 45 45

   results = run_experiment_batch(plan)
   export_results(results, "results/experiments/real/factorial", origin="experimental")
   ```

   Para pruebas de infraestructura pueden inyectarse explícitamente los mocks de
   `fixtures/` como se documenta en [`fixtures/README.md`](fixtures/README.md).

4. También puede ejecutarse desde terminal:

   ```bash
   # Simulación individual
   python -m experimentation --config configs/baseline.json --output results/baseline

   # Lote oficial (requiere preflight READY)
   python -m experimentation --plan configs/experiment_plan.json \
       --output results/official --official
   ```

5. `export_results` escribe `summary.csv`, `timeseries.csv`,
   `configurations.json`, `metadata.json` y `snapshots/<run_id>.npz` según
   [`contracts/output_spec.md`](contracts/output_spec.md).

## 11. Flujo de análisis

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

## 12. GUI de configuración, visualización y simulación interactiva

```bash
python -m pip install -e ".[gui]"   # PySide6 + PyVista + PyVistaQt (opcional)
python app.py
```

La GUI utiliza PySide6, un visor PyVista/PyVistaQt y ejecución temporal no
bloqueante con `QTimer` en `src/gui/` (`controller.py`, `controls.py`,
`window.py`, `visualization.py`, `metrics_panel.py`); `app.py` y
`experimentation.gui.launch()` son puntos de entrada perezosos. Si PySide6 no
está instalado, `python app.py` muestra un mensaje con la instrucción de
instalación sin afectar a la ejecución por terminal. Si faltan
PyVista/PyVistaQt, la configuración y la ejecución interactiva siguen
disponibles con el panel central mostrando un aviso.

Incluye:

- configuración de obstáculos, malla rectangular y condiciones físicas;
  menú de cargar/guardar/restablecer; validación con `validation` y preparación
  de `SimulationSession`;
- visor 3D de celdas discretas con campo térmico, obstáculos independientes,
  ejes, opacidad, visibilidad, cámara y cortes XY/XZ/YZ, con ejes en
  milímetros y cuadrícula conmutable;
- modos de visualización sólido, transparente y térmico con volumen discreto,
  paleta azul-cian-amarillo-rojo y transparencia adaptativa;
- barra de reproducción con Play/Pausa, **Avanzar paso**, **Reiniciar** y
  velocidades ajustables (modifica iteraciones por actualización de cálculo,
  nunca `dt`), más exportación de la simulación finalizada;
- estados explícitos **Sin preparar / Preparada / En ejecución / Pausada /
  Finalizada / Error**, bloqueo de parámetros físicos/geométricos durante la
  ejecución o pausa y recuperación exacta del estado inicial al reiniciar;
- ejecución no bloqueante con temporizadores separados para cálculo y
  renderizado; el visor reutiliza mallas/actores y conserva cámara, cortes y
  opacidad durante la ejecución;
- panel compacto de métricas (tiempo, iteración, progreso, T mín/máx/media,
  varianza, gradiente, homogenización, tiempo de homogenización y difusividad
  efectiva) y gráficas temporales de varianza/gradiente con frecuencia
  limitada;
- exportación individual mediante el exportador CSV/JSON/NPZ, con metadatos que
  identifican `execution_mode="interactive"` y sin sobrescritura por defecto;
- panel de métricas colapsable (`Ctrl+M`), modo de cálculo con presupuesto de
  tiempo y worker `QThread` opcional para matrices grandes (`>= 250 000`
  celdas), render adaptativo, gráficas con blitting y avisos para mallas
  grandes;
- tema oscuro con iconos SVG, tres paneles redimensionables, secciones
  colapsables, panel izquierdo ocultable (`Ctrl+B`), barra de estado con
  registro desplegable (`Ctrl+L`), vistas 3D/XY/XZ/YZ y preparación automática
  del caso base al abrir;
- condiciones térmicas avanzadas: región caliente configurable en celdas
  (X/Y/Z) y fuente térmica permanente opcional
  (`initial_conditions.maintain_hot_temperature`) aplicada en cada paso físico;
  con fuente activa, `validation` advierte la no aplicabilidad de conservación
  de energía/difusividad y `metrics` reporta `effective_diffusivity=None`.

La GUI no incluye ejecución gráfica de lotes ni nuevas métricas científicas y
**no** es necesaria para ejecutar las 45 simulaciones por lotes. Las mediciones
de rendimiento están separadas en `results/gui_benchmarks/`. El detalle de
controles, estados y recomendaciones de rendimiento está en
[`src/gui/README.md`](src/gui/README.md).

## 13. Verificación de integración y demostración

- Escenarios demo: `configs/demo/{baseline,random,ordered,clustered}.json`
  (mismas condiciones del plan oficial, 20 % para los casos con obstáculos;
  semillas 42 y `ordered` determinista).
- Secuencia de presentación: [`docs/demonstration.md`](docs/demonstration.md).
- Verificación reproducible de componentes reales, demo, flujo
  GUI → exportación → análisis, consistencia de `results/pilot_real`, preflight
  oficial y aislamiento de terminal:

  ```bash
  python scripts/verify_final_integration.py \
      --output results/readiness/final_integration_report.json --run-tests
  ```

- El resultado de esa verificación se registra en
  `results/readiness/final_integration_report.json`.

## 14. Convenciones de código y datos

- Usar anotaciones de tipos y docstrings en español.
- Mantener `contracts/` como fuente de verdad para interfaces, columnas,
  unidades y semántica.
- Mantener mocks y fixtures separados de la implementación real; no importar
  `fixtures/` desde `src/`.
- No introducir dependencias circulares ni bibliotecas no acordadas.
- No usar datos sintéticos como evidencia de validez física.
- Ejecutar `pytest` antes de integrar cambios.
