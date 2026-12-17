# Heat Diffusion Modular — Simulación de difusión térmica 3D con obstáculos

## 1. Objetivo del proyecto

Desarrollar, en el marco de Física Computacional, una simulación modular de
difusión térmica mediante autómatas celulares tridimensionales en medios con
obstáculos aislantes. El proyecto separa el simulador (I1), la validación
matemático-numérica (I2), las métricas y el diseño experimental (I3), la
ejecución/visualización (I4) y el análisis estadístico (I5), con interfaces y
datos de prueba acordados para permitir trabajo paralelo y asíncrono.

## 2. Estado de la implementación (integración definitiva V0.9)

Los cinco módulos científicos y de aplicación están implementados y
verificados con componentes reales; los mocks de `fixtures/` permanecen solo
como herramientas de desarrollo/pruebas y no se usan en la demostración.

| Componente | Estado actual |
|---|---|
| `src/simulation` (I1) | Implementado: `HeatSimulator` con obstáculos aislantes, `generate_obstacles` (`random`, `ordered`, `grouped`), `central_hot_region`, actualización síncrona e `reset` exacto. |
| `src/validation` (I2) | Implementado: `validate_config`, referencia analítica, RMSE, conservación, límites, aislamiento y convergencia. Evidencia real en `results/validation/`. |
| `src/metrics` (I3) | Implementado: métricas espaciales/temporales sobre celdas libres, homogenización, difusividad efectiva por ventana de ajuste y `MetricsTracker`. |
| `src/experimentation` (I4) | Implementado: `expand_experiment_plan` (45 configuraciones), `SimulationSession`, `run_experiment`/`run_experiment_batch`, exportador CSV/JSON/NPZ, preflight/CLI y verificación final de integración. |
| `src/gui` (I4) | GUI V0.9.3 con tema oscuro, tres paneles (izquierdo ocultable), barra de reproducción dinámica, ejes en mm con cuadrícula conmutable, modos sólido/transparente/térmico con volumen discreto y transparencia adaptativa suavizada, métricas sans-serif, región caliente en celdas y fuente térmica permanente opcional, y exportación interactiva sin sobrescritura. **Pendiente:** ejecución gráfica de lotes (permanece en CLI). |
| `src/analysis` (I5) | Implementado: `load_results`, `calculate_statistics`, `generate_comparison_tables` y `generate_comparison_plots`; evidencia y compatibilidad verificadas con `results/pilot_real/` y resultados exportados desde la GUI. |
| `configs/demo/` | Cuatro configuraciones reproducibles para la presentación (`baseline`, `random`, `ordered`, `clustered`) con las condiciones del plan oficial. |
| `docs/demonstration.md` | Secuencia de demostración, instalación, recomendaciones de rendimiento y comprobación manual. |
| `results/readiness/final_integration_report.json` | Informe de integración final V0.9 con decisión `READY` y evidencias. |
| `fixtures/` | Datos **sintéticos** reproducibles, mocks explícitos de I1/I2/I3 y 45 ejecuciones sintéticas coherentes (no evidencia física). |
| `notebooks/` | Cinco notebooks iniciales válidos con ejemplos mínimos. |

El código original de la segunda entrega (`simulacion_difusion.py`) se conserva
en la raíz como referencia histórica; el núcleo numérico sin obstáculos fue
reutilizado en `src/simulation/simulator.py`.

## 3. Modelo físico utilizado

- Campo térmico `T`: `numpy.ndarray` tridimensional `float64` en °C.
- Máscara de obstáculos `mask`: `numpy.ndarray` booleano de la misma forma;
  `True` = celda bloqueada, `False` = celda libre. Las temperaturas en celdas
  bloqueadas no tienen significado físico.
- Unidades: temperatura °C, distancia m, tiempo s, difusividad m²/s.
- Actualización síncrona, seis vecinos ortogonales, fronteras externas
  adiabáticas, obstáculos perfectamente aislantes, sin fuentes continuas.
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

### Núcleo de la simulación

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
│   ├── simulation/           # I1: HeatSimulator, obstáculos, condiciones iniciales
│   ├── validation/           # I2: validate_config, analítica, verificación, convergencia
│   ├── metrics/              # I3: métricas espaciales, temporales y tracker
│   ├── experimentation/      # I4: runner, exporter, preflight, CLI, visualization
│   ├── gui/                  # I4: GUI PySide6 + visor PyVista + simulación interactiva
│   └── analysis/             # I5: load_results, statistics, plots, tables
├── contracts/                # especificaciones e interfaces (fuente de verdad)
├── configs/                  # baseline, pilot, experiment_plan, validation, demo/
├── docs/                     # demonstration.md (guía de demostración)
├── scripts/                  # verify_final_integration.py
├── fixtures/                 # datos sintéticos, generador y mocks
├── notebooks/                # 5 notebooks iniciales
├── tests/                    # pruebas de infraestructura e integración
└── results/                  # validation/, experiments/, pilot_real/, analysis/,
                              # readiness/, gui_benchmarks/, benchmarks/
```

Cada paquete de `src/` incluye un `README.md` autónomo dirigido a su
responsable.

## 5. Responsabilidades de I1 a I5

| Integrante | Módulo | Responsabilidad principal |
|---|---|---|
| **I1** | `src/simulation/` | Extender el simulador de la segunda entrega con obstáculos aislantes y distribuciones `random`, `ordered`, `grouped`; actualización incremental, condiciones iniciales/máscaras personalizadas, reset exacto y getters seguros. |
| **I2** | `src/validation/` | Validar el simulador de I1: `validate_config`, solución analítica, RMSE, estabilidad, conservación de energía, límites térmicos, aislamiento de obstáculos y convergencia espacial/temporal. No crea un segundo simulador. |
| **I3** | `src/metrics/` | Implementar métricas sobre celdas libres, criterios de homogenización, difusividad efectiva mediante ventana de ajuste válida, `MetricsTracker` incremental y mantener el diseño experimental de 45 ejecuciones. |
| **I4** | `src/experimentation/`, `src/gui/` | Expandir el plan, ejecutar simulaciones con I1+I2+I3, exportar CSV/JSON/NPZ, mantener `app.py`, GUI interactiva V0.5–V0.9, escenarios demo y verificación de integración final. |
| **I5** | `src/analysis/` | Cargar resultados, calcular estadísticas descriptivas, generar tablas y gráficas comparativas e interpretar resultados sin confundir repeticiones con muestras temporales. |

## 6. Dependencias entre componentes

```mermaid
flowchart TD
    CFG["Configuración JSON"] --> VAL["I2: Validación de parámetros"]
    VAL --> SIM["I1: Simulador térmico"]
    SIM --> MET["I3: Registro de métricas"]
    MET --> EXP["I4: Experimentación y visualización"]
    EXP --> OUT["Resultados CSV / NPZ / JSON"]
    OUT --> ANA["I5: Análisis estadístico"]

    VAL -. "pruebas sobre el simulador de I1" .-> SIM
    SIM -. "implementación validada" .-> VAL
    SYN["Campos térmicos sintéticos (fixtures)"] -. "trabajo independiente" .-> MET
    MOCK["Mocks explícitos (fixtures/)"] -. "flujo provisional" .-> EXP
```

- **I2 depende de I1** para ejecutar sus pruebas, pero puede avanzar con su
  solución analítica y validación de configuraciones desde el inicio.
- **I3 es independiente** de I1/I2: puede implementar y probar sus métricas con
  los campos sintéticos de `fixtures/sample_fields.npz` y el `MetricsTracker`
  con un mock de simulador.
- **I4 integra** I2 (validación), I1 (simulador) e I3 (métricas), pero dispone
  de mocks explícitos para probar ejecución y exportación sin esperar a que
  terminen los demás.
- **I5 solo depende del contrato de salida**, no de los módulos de I1–I4; puede
  trabajar con `fixtures/sample_*.csv` y luego cambiar a resultados reales sin
  modificar su código.

No existen dependencias circulares: `analysis` no importa módulos de
simulación; `simulation` no importa validación, métricas ni visualización.

## 7. Instalación local

Requisitos: Python 3.10 o superior.

```bash
python -m venv .venv
# Windows (PowerShell): .\.venv\Scripts\Activate.ps1
# Linux/macOS: source .venv/bin/activate
python -m pip install -e ".[dev]"     # incluye Pytest y Jupyter para notebooks
# GUI opcional (PySide6); no es necesaria para la ejecución por terminal:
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

## 8. Ejecución desde Google Colab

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

## 9. Uso de datos sintéticos

- Todo lo generado por `fixtures/generate_fixtures.py` y por los mocks en
  `fixtures/` es **sintético** y sirve solo para pruebas de infraestructura,
  contratos y flujo provisional.
- Los mocks **no** resuelven la ecuación de difusión ni implementan las
  métricas reales; no deben usarse para justificar conclusiones científicas.
- Los mocks se seleccionan de forma explícita pasándolos a `run_experiment`;
  nunca se mezclan silenciosamente con la implementación definitiva.
- Los resultados exportados con `origin="synthetic"` quedan marcados en
  `metadata.json` y deben almacenarse en un directorio separado de los reales.
- Para sustituir fixtures por resultados reales en I5 basta apuntar
  `analysis.load_results` a un directorio con `summary.csv`, `timeseries.csv`,
  `configurations.json` y `metadata.json`; el código de carga es el mismo.

## 10. Ejecución de pruebas

```bash
python -m pytest
```

`python -m pytest` funciona siempre que el intérprete tenga Pytest instalado,
incluso si el directorio de scripts del usuario no está en el `PATH`.

Las pruebas de funcionalidades pendientes están marcadas con
`@pytest.mark.xfail(strict=True, raises=NotImplementedError, ...)`; cuando el
integrante correspondiente implemente la funcionalidad, esas pruebas pasarán a
`XPASS` (fallo estricto) y deberán convertirse en pruebas normales. No hay
pruebas que simulan validar funcionalidades inexistentes.

Las pruebas de widgets de la GUI (`tests/test_gui.py`) requieren PySide6 y se
omiten automáticamente si no está instalado; las del controlador y la lógica
de configuración se ejecutan siempre. Las pruebas del visor
(`tests/test_visualization.py`) requieren además PyVista y PyVistaQt. Las
pruebas del controlador interactivo (`tests/test_controller.py`) no requieren
Qt. La integración definitiva y los escenarios demo se verifican en
`tests/test_final_integration.py` y con
`scripts/verify_final_integration.py`. En entornos sin pantalla se usa
`QT_QPA_PLATFORM=offscreen` y `PYVISTA_OFF_SCREEN=true`.

## 11. Flujo de experimentación

1. Cargar `configs/experiment_plan.json`.
2. `configs = expand_experiment_plan(plan)` → 45 configuraciones individuales.
3. Ejecutar con componentes reales (cuando I1–I3 estén listos) o con mocks
   explícitos para probar el flujo:

   ```python
   import json, sys
   from pathlib import Path
   sys.path.insert(0, "fixtures")
   from experimentation import (
       expand_experiment_plan, run_experiment, run_experiment_batch, export_results,
   )
   from mock_simulator import MockHeatSimulator
   from mock_metrics import MockMetricsTracker
   from mock_validation import mock_validate_config

   plan = json.loads(Path("configs/experiment_plan.json").read_text())
   configs = expand_experiment_plan(plan)
   print(len(configs), len({c["run_id"] for c in configs}))  # 45 45

   pilot = json.loads(Path("configs/pilot.json").read_text())
   result = run_experiment(
       pilot,
       simulator_cls=MockHeatSimulator,
       tracker_cls=MockMetricsTracker,
       validate_fn=mock_validate_config,
   )
   export_results(result, "results/experiments/synthetic/demo", origin="synthetic")
   ```

4. Con componentes reales se omiten los tres argumentos de inyección:

   ```python
   results = run_experiment_batch(plan)  # usa I2, I1 e I3 reales
   export_results(results, "results/experiments/real/factorial", origin="experimental")
   ```

5. `export_results` escribe `summary.csv`, `timeseries.csv`,
   `configurations.json`, `metadata.json` y `snapshots/<run_id>.npz` según
   `contracts/output_spec.md`.

Las 45 simulaciones físicas definitivas **no** se ejecutan en esta etapa.

## 12. Flujo de análisis

```python
from analysis import load_results

# Datos sinteticos de prueba (fixtures):
data = load_results("fixtures")
# Datos reales exportados por I4 (mismo codigo):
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
- Las funciones `calculate_statistics`, `generate_comparison_tables` y
  `generate_comparison_plots` están pendientes de implementación por I5.

## 13. GUI de configuración, visualización y simulación interactiva (I4 V0.9.3)

```bash
python -m pip install -e ".[gui]"   # PySide6 + PyVista + PyVistaQt (opcional)
python app.py
```

La GUI V0.7 utiliza PySide6, un visor PyVista/PyVistaQt y ejecución temporal
no bloqueante con `QTimer` en `src/gui/` (`controller.py`, `controls.py`,
`window.py`, `visualization.py`, `metrics_panel.py`); `app.py` y
`experimentation.gui.launch()` son puntos de entrada perezosos. Si PySide6 no
está instalado, `python app.py` muestra un mensaje con la instrucción de
instalación sin afectar a la ejecución por terminal. Si faltan
PyVista/PyVistaQt, la configuración y la ejecución interactiva siguen
disponibles con el panel central mostrando un aviso.

Incluye:

- configuración de obstáculos, malla rectangular y condiciones físicas de
  solo lectura; menú de cargar/guardar/restablecer; validación I2 y preparación
  de `SimulationSession`;
- visor 3D de celdas discretas con campo térmico en escala fija, obstáculos
  independientes, ejes, opacidad, visibilidad, cámara y cortes XY/XZ/YZ;
- barra de reproducción bajo el visor con botón dinámico Play/Pausa,
  **Avanzar paso**, **Reiniciar**, velocidad `0.25×/0.5×/1×/2×/4×` (modifica
  iteraciones por actualización de cálculo, nunca `dt`) y exportación compacta;
- estados explícitos **Sin preparar / Preparada / En ejecución / Pausada /
  Finalizada / Error**, con bloqueo de parámetros físicos/geométricos durante
  ejecución o pausa y recuperación exacta del estado inicial al reiniciar;
- ejecución no bloqueante con temporizadores separados para cálculo y
  renderizado; el visor se actualiza reutilizando mallas/actores y conservando
  cámara, cortes y opacidad durante la ejecución;
- panel compacto de métricas (tiempo, iteración, progreso, T mín/máx/media,
  varianza, gradiente, homogenización, tiempo de homogenización y difusividad
  efectiva cuando I3 los reporta) y gráficas temporales de varianza/gradiente
  con frecuencia limitada;
- exportación de una simulación finalizada mediante el exportador V0.3, con
  metadatos que identifican `execution_mode="interactive"` y sin
  sobrescritura por defecto;
- refinamientos V0.8: panel de métricas compacto y colapsable (`Ctrl+M`),
  bloques de cálculo con presupuesto de tiempo y worker `QThread` opcional para
  matrices grandes (`>= 250 000` celdas), render adaptativo, gráficas con
  blitting, avisos de mallas grandes y liberación de recursos al cerrar;
- rediseño V0.9.1: tema oscuro centralizado (`theme.py`, iconos SVG), tres
  paneles redimensionables (~23/55/22 %), secciones colapsables, barra de
  estado compacta con registro desplegable (`Ctrl+L`) y alertas persistentes,
  preparación automática del caso base al abrir, modos de visualización
  sólido/transparente/térmico con volumen discreto, opacidad absoluta/adaptativa
  con sensibilidad, obstáculos con opacidad independiente y estado vacío en
  gráficas. Detalles en [`docs/gui_redesign_v0_9_1.md`](docs/gui_redesign_v0_9_1.md)
  y capturas en [`results/gui_redesign/`](results/gui_redesign/);
- refinamiento V0.9.2: ejes en milímetros con precisión adaptativa y cuadrícula
  conmutable (`Ctrl+G`), paleta azul–cian–amarillo–rojo, térmico adaptativo
  suavizado por defecto, controles compactos con vistas `3D/XY/XZ/YZ`, panel
  izquierdo ocultable (`Ctrl+B`), obstáculos deshabilitados sin obstáculos y
  métricas sans-serif con cifras tabulares y notación científica. Detalles en
  [`docs/gui_refinement_v0_9_2.md`](docs/gui_refinement_v0_9_2.md) y evaluación
  visual en [`results/gui_redesign_v092/`](results/gui_redesign_v092/);
- condiciones térmicas avanzadas V0.9.3: región caliente configurable en celdas
  (X/Y/Z, 5×5×5 por defecto) y fuente térmica permanente opcional
  (`initial_conditions.maintain_hot_temperature`) aplicada por I1 en cada paso
  físico; I2 advierte la no aplicabilidad de energía/difusividad y I3 reporta
  `effective_diffusivity=None` con fuente activa. Las configuraciones oficiales
  permanecen sin cambios.

No incluye ejecución gráfica de lotes ni nuevas métricas científicas. La GUI
**no** es necesaria para ejecutar las 45 simulaciones por lotes. Las mediciones
de rendimiento están separadas en `results/gui_benchmarks/` y las
recomendaciones para matrices mayores (preferir hasta `50³` para uso
interactivo; `100³` es prueba de estrés) y comprobaciones manuales están en
[`src/gui/README.md`](src/gui/README.md).

### Integración final y demostración (V0.9)

- Escenarios demo: `configs/demo/{baseline,random,ordered,clustered}.json`
  (mismas condiciones del plan oficial, 20 % para los tres casos con
  obstáculos; semillas verificadas 42/42; `ordered` determinista).
- Secuencia de presentación: [`docs/demonstration.md`](docs/demonstration.md).
- Verificación reproducible (componentes reales, demo, flujo GUI→exportación→I5,
  consistencia de `results/pilot_real`, preflight oficial y aislamiento de
  terminal):

  ```bash
  python scripts/verify_final_integration.py \
      --output results/readiness/final_integration_report.json --run-tests
  ```

- Decisión actual: **READY** en
  `results/readiness/final_integration_report.json`. El lote oficial de 45
  ejecuciones no se ejecuta automáticamente en esta etapa: el plan y el piloto
  real existente son consistentes con los módulos actuales y el preflight del
  plan oficial es `READY`. La comprobación visual manual en pantalla real queda
  documentada como paso previo a la presentación.

## 14. Convenciones de desarrollo colaborativo

- Leer `contracts/` y el `README.md` del módulo antes de modificar código.
- No cambiar interfaces públicas, nombres de columnas ni unidades sin
  actualizar los contratos y avisar al equipo.
- No modificar módulos de otros integrantes sin justificación; si se requiere
  un cambio de interfaz, acordarlo y documentarlo.
- Usar anotaciones de tipos y docstrings; marcar lo pendiente con `TODO` y
  `NotImplementedError`; no dejar código a medias silencioso.
- Mantener mocks y fixtures separados de la implementación real; no importar
  `fixtures/` desde `src/`.
- No introducir dependencias circulares ni bibliotecas no acordadas.
- No usar datos sintéticos como evidencia de validez física.
- Ejecutar `pytest` antes de integrar cambios y actualizar las pruebas `xfail`
  cuando se implemente la funcionalidad correspondiente.
- Ramas/PR pequeñas por módulo, con descripción de cambios y contratos
  afectados. No hacer commits ni publicar en remoto sin autorización.

Guía breve para agentes: [`AGENTS.md`](AGENTS.md).
