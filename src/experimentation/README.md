# Módulo de experimentación y visualización (`src/experimentation/`) — Responsable: I4

## Objetivo del módulo

Expandir el plan experimental en 45 configuraciones individuales, ejecutar las
simulaciones usando el simulador de I1, la validación de I2 y las métricas de
I3, exportar resultados según los contratos y desarrollar la visualización y la
GUI definitiva (incluido `app.py`).

## Naturaleza del trabajo

Orquestación de software, manejo de archivos CSV/JSON/NPZ y visualización
científica. La GUI definitiva se desarrolla en una etapa posterior por I4; en
esta etapa solo existe una plantilla con mensaje explícito. **La GUI no es
necesaria para ejecutar las 45 simulaciones por lotes.**

## Conocimientos necesarios

- Python (context managers, `pathlib`, CSV, JSON, NumPy `savez_compressed`).
- Diseño factorial y expansión de configuraciones.
- Matplotlib (y la biblioteca gráfica que I4 elija para la GUI).
- Inyección de dependencias y pruebas con mocks.

## Responsabilidades

- Mantener `expand_experiment_plan` (45 configuraciones, 13 escenarios).
- Mantener/ampliar `run_experiment` y `run_experiment_batch`.
- Mantener/ampliar `export_results` según `contracts/output_spec.md`.
- Implementar `visualization.py` y la GUI definitiva en `gui.py`.
- Mantener `app.py` como punto de entrada.
- Usar mocks de `fixtures/` solo de forma explícita para pruebas provisionales.
- No ejecutar las 45 simulaciones físicas definitivas en la etapa base.

## Alcance obligatorio

1. `expand_experiment_plan(plan)`: caso base + 4 densidades × (5 `random` +
   1 `ordered` determinista + 5 `grouped`) = 45 configuraciones, `run_id`
   únicos, 13 escenarios. Estado base: implementado.
2. `run_experiment(config, *, simulator_cls=None, tracker_cls=None, validate_fn=None)`:
   valida, construye simulador y tracker, registra estado inicial, avanza
   incrementalmente, captura snapshots y retorna
   `{"config", "summary", "timeseries", "snapshots"}`. Estado base:
   implementado como orquestador; por defecto usa componentes reales.
3. `run_experiment_batch(plan, ...)`: expande y ejecuta cada configuración.
4. `export_results(results, output_dir, origin="experimental", metadata=None)`:
   escribe `summary.csv`, `timeseries.csv`, `configurations.json`,
   `metadata.json` y `snapshots/<run_id>.npz`. Estado base: implementado.
5. `gui.launch()`: mientras no exista GUI, mostrar mensaje explícito de
   plantilla pendiente. Estado base: implementado.
6. Visualización dinámica/GUI definitiva: pendiente de I4.

## Funcionalidades opcionales

- Ejecución paralela o reanudable de lotes.
- Barra de progreso/registro de logs.
- Exportación incremental por ejecución.
- Controles de reproducción (velocidad, pausa, paso a paso) en la GUI.

## Archivos que debe desarrollar

- `src/experimentation/runner.py`: mantener/ampliar orquestación.
- `src/experimentation/exporter.py`: mantener/ampliar exportación.
- `src/experimentation/visualization.py`: implementar visualización térmica.
- `src/experimentation/gui.py`: implementar GUI definitiva y `launch`.
- `app.py`: mantener punto de entrada.
- `notebooks/experimentation.ipynb`
- `tests/test_experimentation.py`

## Interfaces que debe respetar

```python
def expand_experiment_plan(plan): ...
def run_experiment(config, *, simulator_cls=None, tracker_cls=None, validate_fn=None): ...
def run_experiment_batch(plan, *, simulator_cls=None, tracker_cls=None, validate_fn=None): ...
def export_results(results, output_dir, origin="experimental", metadata=None): ...
def launch() -> None: ...
```

Componentes inyectables: `simulator_cls` (interfaz `HeatSimulator`),
`tracker_cls` (interfaz `MetricsTracker`), `validate_fn` (interfaz
`validate_config`). Ver `contracts/interfaces.md`.

## Cómo alternar explícitamente entre componentes provisionales y reales

- **Componentes reales (por defecto):** omitir los argumentos de inyección.
  Se importan perezosamente `simulation.simulator.HeatSimulator`,
  `metrics.tracker.MetricsTracker` y `validation.verification.validate_config`.
- **Componentes provisionales (mocks):** añadir `fixtures/` al `sys.path` e
  inyectar explícitamente:

  ```python
  import sys
  sys.path.insert(0, "fixtures")
  from mock_simulator import MockHeatSimulator
  from mock_metrics import MockMetricsTracker
  from mock_validation import mock_validate_config

  result = run_experiment(
      config,
      simulator_cls=MockHeatSimulator,
      tracker_cls=MockMetricsTracker,
      validate_fn=mock_validate_config,
  )
  ```

No existe cambio automático ni importación silenciosa de mocks desde `src/`.
Para volver a los componentes reales basta eliminar esas tres inyecciones. Si
solo falta un componente (por ejemplo I3 aún no terminó), se pueden inyectar
selectivamente los mocks necesarios.

## Entradas y salidas

- **Entradas**: plan maestro (`configs/experiment_plan.json`), configuración
  individual, componentes inyectables opcionales, lista de resultados y
  directorio de salida.
- **Salida de `run_experiment`**:

  ```python
  {
      "config": {},
      "summary": {},       # columnas de summary.csv
      "timeseries": [],    # columnas de timeseries.csv
      "snapshots": None,   # o dict con temperature, mask, times, iterations
  }
  ```

- **Salida de exportación**: `summary.csv`, `timeseries.csv`,
  `configurations.json`, `metadata.json`, `snapshots/<run_id>.npz`.
- **Datos sintéticos vs reales**: usar `origin="synthetic"` o
  `origin="experimental"` y directorios separados (por ejemplo
  `results/experiments/synthetic/` y `results/experiments/real/`).

## Dependencias con otros módulos

- Importa perezosamente `simulation.HeatSimulator` (I1),
  `validation.validate_config` (I2) y `metrics.MetricsTracker` (I3) como
  componentes por defecto.
- No es importado por `simulation`, `validation`, `metrics` ni `analysis`
  (evita ciclos). `exporter.py` y `runner.py` son independientes entre sí salvo
  constantes de columnas.
- Los mocks viven en `fixtures/` y no se importan desde `src/`.

## Datos de prueba disponibles

- `configs/experiment_plan.json`: plan maestro de 45 ejecuciones.
- `configs/pilot.json`: configuración reducida (9³, 50 pasos) para pruebas
  rápidas de integración.
- `configs/baseline.json`: caso base sin obstáculos.
- `fixtures/mock_simulator.py`, `mock_metrics.py`, `mock_validation.py`.
- `fixtures/sample_summary.csv`, `sample_timeseries.csv`,
  `sample_configurations.json`: ejemplo del formato de salida (sintético).

## Ejemplo mínimo de uso

```python
import json
import sys
from pathlib import Path

sys.path.insert(0, "fixtures")
from mock_simulator import MockHeatSimulator
from mock_metrics import MockMetricsTracker
from mock_validation import mock_validate_config
from experimentation import run_experiment, export_results, expand_experiment_plan

plan = json.loads(Path("configs/experiment_plan.json").read_text(encoding="utf-8"))
configs = expand_experiment_plan(plan)
print(len(configs), len({c["run_id"] for c in configs}))  # 45 45

pilot = json.loads(Path("configs/pilot.json").read_text(encoding="utf-8"))
result = run_experiment(
    pilot,
    simulator_cls=MockHeatSimulator,
    tracker_cls=MockMetricsTracker,
    validate_fn=mock_validate_config,
)
print(result["summary"]["status"])
export_results(result, "results/experiments/synthetic/demo", origin="synthetic")

# Flujo con componentes reales (cuando I1-I3 esten completos):
# results = run_experiment_batch(plan)
# export_results(results, "results/experiments/real/factorial", origin="experimental")
```

## Instrucciones para ejecutar sus pruebas

```bash
pytest tests/test_experimentation.py -q
pytest tests/test_integration.py -q
python app.py   # debe mostrar el mensaje de plantilla pendiente
```

## Criterios de aceptación

1. `expand_experiment_plan` genera exactamente 45 configuraciones con 45
   `run_id` únicos y 13 escenarios para el plan maestro, sin mutar el plan.
2. El flujo provisional con mocks se ejecuta de extremo a extremo y exporta
   archivos compatibles con `contracts/output_spec.md` (cabeceras, booleanos
   `true`/`false`, faltantes vacíos, NPZ con formas correctas).
3. `run_experiment` registra el estado inicial y snapshots según la
   configuración; `status` es `completed` o `failed`.
4. La exportación rechaza `run_id` duplicados/inseguros y separa origen
   sintético/real mediante `metadata.json`.
5. La GUI definitiva permite seleccionar densidad/distribución,
   iniciar/pausar/reiniciar, avanzar, visualizar campo y métricas y controlar la
   velocidad; hasta entonces `launch()` informa claramente que está pendiente.
6. Las 45 simulaciones pueden ejecutarse por lotes sin abrir la GUI.

## Productos que debe entregar

- Módulo `src/experimentation/` completo y documentado.
- `app.py` funcional con la GUI definitiva (o mensaje pendiente mientras tanto).
- `notebooks/experimentation.ipynb` actualizado.
- Pruebas activas en `tests/test_experimentation.py`.
- Resultados reales exportados en `results/experiments/real/...` (solo cuando
  I1–I3 estén validados; no en la etapa base).

## Actividades que quedan fuera de su responsabilidad

- Implementar física, obstáculos o actualización (I1).
- Implementar validación, solución analítica o convergencia (I2).
- Definir fórmulas de métricas o `MetricsTracker` (I3).
- Estadísticas, tablas y gráficas de análisis (I5).
- Ejecutar las 45 simulaciones físicas definitivas en la etapa base.

## Checklist de implementación

- [ ] Revisar `contracts/interfaces.md` y `contracts/output_spec.md`.
- [ ] Mantener/verificar `expand_experiment_plan` (45 configuraciones).
- [ ] Probar el flujo provisional con mocks y exportación.
- [ ] Integrar componentes reales cuando I1–I3 estén listos.
- [ ] Implementar `visualization.py`.
- [ ] Implementar la GUI definitiva en `gui.py` y `app.py`.
- [ ] Actualizar `notebooks/experimentation.ipynb` y el README.
- [ ] Añadir pruebas de visualización/GUI cuando existan.
