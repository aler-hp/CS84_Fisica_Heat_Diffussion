# GUI de configuración e inicialización (`src/gui/`) — Responsable: I4

## Objetivo

Primera versión de la interfaz gráfica (I4 V0.5) con **PySide6**, centrada en
la configuración, validación e inicialización de simulaciones individuales.
No incluye todavía renderizado tridimensional, animación térmica, controles de
reproducción, gráficas dinámicas ni ejecución gráfica de lotes.

PySide6 es una **dependencia opcional**: la ejecución experimental desde
terminal (`python -m experimentation`, runner, exportador, análisis) no
requiere bibliotecas gráficas.

## Estructura

```text
src/gui/
├── __init__.py      # launch() con importación diferida de PySide6 y GuiController
├── controller.py    # lógica sin Qt: configuración, validación I2 y SimulationSession
├── controls.py      # widgets de parámetros, sección colapsable y resumen físico
├── window.py        # ventana principal de tres regiones redimensionables
└── README.md
app.py               # punto de entrada python app.py
tests/test_gui.py    # pruebas de controlador y de widgets (omite widgets sin PySide6)
```

`src/experimentation/gui.py` conserva el punto de entrada histórico
`experimentation.launch()` como envoltorio perezoso de `gui.launch()`.

## Instalación

```bash
python -m pip install -e ".[dev]"        # infraestructura y pruebas sin GUI
python -m pip install -e ".[gui]"        # instala PySide6 (opcional)
# o ambos extras:
python -m pip install -e ".[dev,gui]"
```

## Ejecución

```bash
python app.py
```

Si PySide6 no está instalado, `app.py` muestra un mensaje con la instrucción
de instalación y termina con código distinto de cero, sin afectar a los flujos
de terminal.

## Interfaz

- **Panel izquierdo**: controles de configuración.
  - Distribución de obstáculos: `none` (ninguna), `random` (aleatoria),
    `ordered` (ordenada) y `grouped` (agrupada). Los controles se habilitan o
    deshabilitan según la distribución: sin obstáculos la densidad se fija en
    cero; en `ordered` (determinista) la semilla se deshabilita y se guarda
    como `null`.
  - Densidad: slider y entrada numérica sincronizados (0–100 % ↔ fracción
    `[0, 1]`).
  - Semilla de generación y tiempo máximo (`simulation.max_time`).
  - **Opciones avanzadas (malla)**: sección colapsable cerrada por defecto con
    `Nx`, `Ny`, `Nz` independientes. Al cambiar la malla se conserva el `dx`
    de la configuración cargada y se recalculan las dimensiones físicas del
    dominio (`domain_size[i] = N_i · dx`). Muestra el total de celdas y las
    dimensiones resultantes en solo lectura.
  - **Condiciones físicas (solo lectura)**: resumen compacto del material,
    difusividad, frontera, `dt`, temperaturas y tamaño de la región caliente.
    No existen controles editables para `dx`, `dt`, difusividad, temperaturas
    ambiente/caliente ni tamaño de la región caliente: esos parámetros se
    conservan intactos al cargar, modificar y guardar, y siguen editándose en
    los JSON.
- **Panel central**: espacio reservado para la visualización 3D futura con
  PyVista/PyVistaQt. No contiene controles sin funcionalidad.
- **Panel inferior**: estado de la sesión, resultado de la validación,
  identificación de dependencias reales/provisionales y registro de mensajes.
- **Menú**: cargar configuración JSON, guardar configuración JSON,
  restablecer los valores predeterminados (`configs/baseline.json`), validar y
  preparar la simulación.

## Flujo funcional

1. Al abrir la ventana se carga una copia de `configs/baseline.json`.
2. Cada cambio en los controles actualiza la configuración mediante
   `GuiController` y **invalida la sesión preparada** (si existía).
3. «Validar configuración» delega en I2 (`validation.validate_config` a través
   de `experimentation.validate_configuration`) y muestra errores y
   advertencias en lenguaje comprensible.
4. «Preparar simulación» valida e inicializa `SimulationSession` sin avanzar
   pasos (`iteration == 0`, `time == 0.0`). Si la validación falla no se crea
   sesión. La vista muestra dimensiones del campo inicial, número de celdas
   bloqueadas, rango térmico en celdas libres y origen de dependencias.
5. El controlador expone `get_initial_temperature()` y `get_obstacle_mask()`
   para consultar copias del campo térmico inicial y de la máscara de
   obstáculos; la ventana los reexpone como `initial_temperature()` y
   `obstacle_mask()`.
6. Cargar y guardar preservan todas las secciones de la configuración,
   incluidas las que no tienen controles en la GUI.

### Validación interactiva vs. preflight oficial

La validación de la GUI es interactiva: aplica las reglas de I2 sobre una
configuración individual y permite advertir sin bloquear. **No** ejecuta
`experimentation.run_preflight`, no exige el plan oficial de 45 ejecuciones ni
bloquea el uso de mocks inyectados explícitamente. El preflight estricto de
las ejecuciones experimentales oficiales sigue siendo responsabilidad de la
CLI (`python -m experimentation --official`).

### Dependencias reales y provisionales

Por defecto la GUI usa los componentes reales de I1 (`HeatSimulator`), I2
(`validate_config`) e I3 (`MetricsTracker`). En pruebas o desarrollo pueden
inyectarse explícitamente `dependencies` (por ejemplo los mocks de
`fixtures/`) en `GuiController`, `MainWindow` o `gui.launch`; la ventana
identifica de forma visible las dependencias provisionales y advierte que no
constituyen evidencia física. No se importan mocks silenciosamente desde
`src/`.

## Pruebas

```bash
python -m pytest tests/test_gui.py -q
python -m pytest -q
```

Las pruebas de widgets requieren PySide6 y se omiten automáticamente
(`pytest.importorskip`) si no está instalado; las pruebas del controlador y de
la lógica de configuración se ejecutan siempre. En entornos sin pantalla las
pruebas usan `QT_QPA_PLATFORM=offscreen`.

## Limitaciones y siguiente iteración

- Sin renderizado 3D ni animación: el panel central es un marcador de posición
  preparado para PyVista/PyVistaQt.
- Sin controles de reproducción (`step`, pausa, velocidad) ni métricas
  dinámicas; la sesión preparada aún no se avanza desde la GUI.
- Sin ejecución gráfica de lotes experimentales ni exportación desde la GUI.
- La edición de parámetros internos (`dx`, `dt`, difusividad, temperaturas,
  tamaño de región caliente, umbrales de evaluación) se realiza editando el
  JSON, tal como exige esta iteración.
