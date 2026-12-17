# GUI de configuración y visualización 3D (`src/gui/`) — Responsable: I4

## Objetivo

Interfaz gráfica V0.6 con **PySide6**, **PyVista** y **PyVistaQt** para
configurar, validar e inicializar simulaciones individuales y visualizar el
campo térmico tridimensional y los obstáculos. Incluye la interfaz incremental
necesaria para la simulación interactiva de V0.7.

No incluye todavía reproducción continua, inicio/pausa/reanudación, control de
velocidad, gráficas dinámicas de métricas ni ejecución gráfica de lotes.

PySide6, PyVista y PyVistaQt son **dependencias opcionales** (`extra` `gui`):
la ejecución experimental desde terminal (`python -m experimentation`, runner,
exportador, análisis) no requiere bibliotecas gráficas.

## Estructura

```text
src/gui/
├── __init__.py        # launch() con importación diferida y GuiController
├── controller.py      # lógica sin Qt: configuración, validación I2 y SimulationSession
├── controls.py        # widgets de parámetros y controles de visualización
├── window.py          # ventana principal de tres regiones redimensionables
├── visualization.py   # visor PyVista/PyVistaQt y panel central
└── README.md
app.py                 # punto de entrada python app.py
tests/test_gui.py      # pruebas de V0.5 (controlador y widgets)
tests/test_visualization.py  # pruebas del visor y de la integración 3D
```

`src/experimentation/gui.py` conserva el punto de entrada histórico
`experimentation.launch()` como envoltorio perezoso de `gui.launch()`.

## Instalación

```bash
python -m pip install -e ".[dev]"        # infraestructura y pruebas sin GUI
python -m pip install -e ".[gui]"        # PySide6 + PyVista + PyVistaQt
# o ambos extras:
python -m pip install -e ".[dev,gui]"
```

## Ejecución

```bash
python app.py
```

- Si falta PySide6, `app.py` muestra un mensaje con la instrucción de
  instalación y termina con código distinto de cero.
- Si PySide6 está instalado pero faltan PyVista/PyVistaQt, la ventana de
  configuración sigue abriéndose y el panel central muestra un aviso de
  dependencias faltantes; el resto de funciones de V0.5 siguen disponibles.
- Los flujos de terminal no importan PySide6, PyVista ni PyVistaQt.

## Panel de configuración (izquierdo)

- Distribución de obstáculos: `none`, `random`, `ordered` y `grouped`. Sin
  obstáculos la densidad se fija en cero; en `ordered` la semilla se
  deshabilita y se guarda como `null`.
- Densidad: slider y entrada numérica sincronizados (0–100 % ↔ fracción
  `[0, 1]`).
- Semilla y tiempo máximo (`simulation.max_time`).
- **Opciones avanzadas (malla)**: sección colapsable cerrada por defecto con
  `Nx`, `Ny`, `Nz` independientes. Conserva `dx` y recalcula `domain_size`;
  muestra celdas totales y dimensiones físicas en solo lectura.
- **Condiciones físicas (solo lectura)**: material, difusividad, frontera,
  `dt`, temperaturas y tamaño de la región caliente. No hay controles
  editables para parámetros internos; se conservan al cargar, modificar y
  guardar JSON.
- Menú: cargar configuración, guardar configuración, restablecer
  (`configs/baseline.json`), validar y preparar simulación.

## Visor tridimensional (panel central)

Al pulsar «Preparar simulación»:

1. Se valida la configuración mediante I2 y se inicializa `SimulationSession`
   sin avanzar pasos.
2. Se obtienen el campo térmico inicial y la máscara de obstáculos.
3. El visor construye o reemplaza la escena con la malla de celdas libres y la
   malla independiente de obstáculos.
4. El panel inferior muestra el estado y el visor queda habilitado para sus
   controles.

Representación:

- **Campo térmico**: una única malla de celdas libres coloreada por
  temperatura con `coolwarm`, bordes discretos y barra de colores titulada
  `Temperatura (°C)`. La escala `(T_min, T_max)` se fija a partir de las
  celdas libres del estado inicial de cada simulación y no se reajusta en
  actualizaciones posteriores.
- **Obstáculos**: malla y actor independientes de color gris oscuro, sin
  escalares de temperatura ni participación en la barra de colores. Los
  valores térmicos almacenados en celdas bloqueadas se ignoran.
- **Ejes**: tríada de orientación X/Y/Z y ejes de dominio con coordenadas
  físicas en metros.
- **Correspondencia NumPy–PyVista**: `temperature[i, j, k]` ocupa la celda
  `[i·dx,(i+1)·dx] × [j·dx,(j+1)·dx] × [k·dx,(k+1)·dx]`, con centro
  `((i+0.5)·dx, (j+0.5)·dx, (k+0.5)·dx)`. La malla `ImageData` usa
  dimensiones `(Nx+1, Ny+1, Nz+1)` y los arreglos se asignan con
  `ravel(order="F")` para respetar el orden X-rápido de VTK. No se crea un
  objeto por celda ni se transpone el campo.

### Controles de visualización

Están separados de los parámetros físicos: modificarlos no invalida la sesión
ni cambia la configuración.

- Botones de rotación (`⟲`, `⟳`), acercar/alejar (`＋`, `－`) y «Vista
  inicial» para restablecer la cámara. También funciona la interacción de
  ratón de PyVistaQt (arrastrar para rotar, rueda para zoom).
- Opacidad del campo térmico (slider 0–100 %), aplicada al campo completo y al
  corte activo. Los obstáculos mantienen su propia opacidad.
- Casilla para mostrar/ocultar obstáculos.
- Selector de vista: vista 3D o cortes internos `XY`, `XZ` y `YZ`.
  - `XY` corta en Z (`0..Nz-1`).
  - `XZ` corta en Y (`0..Ny-1`).
  - `YZ` corta en X (`0..Nx-1`).
- Slider de posición del corte; sus límites se adaptan automáticamente a la
  dimensión del eje normal y se deshabilita en la vista 3D.

### Visualización desactualizada

Si se modifica la configuración después de preparar una simulación, la sesión
se invalida y el visor conserva la escena anterior con un aviso visible de
«Visualización desactualizada» hasta preparar una nueva simulación.

### Dependencias reales y provisionales

Por defecto se usan I1 (`HeatSimulator`), I2 (`validate_config`) e I3
(`MetricsTracker`). En pruebas o desarrollo pueden inyectarse explícitamente
`dependencies` (por ejemplo los mocks de `fixtures/`) en `GuiController`,
`MainWindow` o `gui.launch`. La GUI identifica las dependencias provisionales
y advierte que no constituyen evidencia física; no importa mocks
silenciosamente desde `src/`.

### Validación interactiva vs. preflight oficial

«Validar configuración» delega en I2 mediante
`experimentation.validate_configuration` y muestra errores/advertencias. No
ejecuta `experimentation.run_preflight` ni exige el plan oficial de 45
simulaciones. El preflight estricto sigue siendo responsabilidad de la CLI
(`python -m experimentation --official`).

## Interfaz del visor preparada para V0.7

`ThermalVisualizationWidget` (y su envoltorio `VisualizationPanel`) exponen:

```python
initialize_field(temperature, mask, dx) -> None
update_temperature(temperature) -> None
set_opacity(value) -> None              # 0.0..1.0
set_obstacles_visible(visible) -> None
set_slice(axis, index) -> None          # "XY" | "XZ" | "YZ"
show_full_domain() -> None
reset_camera() -> None
clear() -> None
# auxiliares de cámara: rotate_camera(angle), zoom_camera(factor)
```

- `initialize_field` copia las entradas, valida formas/tipos y fija la escala
  térmica inicial. Llamadas repetidas limpian la escena anterior, por lo que no
  acumulan actores ni barras de colores.
- `update_temperature` valida la forma, ignora celdas bloqueadas, actualiza
  `cell_data` de las mallas existentes (completa y de corte) sin recrear
  actores/geometría, sin cambiar la escala térmica fija y sin mover la cámara.
- `clear()` elimina todos los objetos gráficos y reinicia el estado; conserva
  las preferencias de opacidad y visibilidad de obstáculos.
- Métodos auxiliares de consulta: `is_initialized`, `shape`, `dx`,
  `temperature_range`/`initial_temperature_range`, `opacity`,
  `obstacles_visible`, `mode`, `slice_axis`, `slice_index`,
  `slice_dimension_for(axis)`, `geometry_revision`, `temperature_update_count`,
  `field_mesh`, `obstacle_mesh`, `slice_field_mesh`, `slice_obstacle_mesh` y
  actores asociados.

## Pruebas

```bash
python -m pytest tests/test_visualization.py -q
python -m pytest tests/test_gui.py -q
python -m pytest -q
```

Las pruebas de widgets requieren PySide6; las del visor requieren además
PyVista y PyVistaQt, y se omiten con `pytest.importorskip` si faltan. En
entornos sin pantalla se usan `QT_QPA_PLATFORM=offscreen` y
`PYVISTA_OFF_SCREEN=true`.

Cobertura automatizada destacada:

- caso base sin obstáculos y región caliente inicial;
- distribuciones `random`, `ordered` y `grouped`;
- correspondencia de índices con geometría visual mediante dominios
  rectangulares y campos/máscaras asimétricos;
- opacidad, visibilidad de obstáculos y controles de cámara;
- cortes XY/XZ/YZ, celdas del plano y límites del slider;
- conservación de la escala térmica al actualizar temperaturas;
- reutilización de mallas/actores y cámara sin reconstrucción en
  `update_temperature`;
- inicialización repetida y `clear()` sin acumulación de actores;
- no mutación de los arreglos de entrada;
- integración con «Preparar simulación», aviso de visualización
  desactualizada y controles que no invalidan la sesión;
- ejecución por terminal sin importar bibliotecas gráficas.

## Comprobaciones manuales recomendadas

Las pruebas automatizadas cubren mallas, actores, escala, cortes y estado, pero
la apariencia final y la interacción de OpenGL requieren revisión visual
manual:

1. Ejecutar `python app.py` y comprobar que la ventana muestra el panel de
   configuración, el visor central y el panel inferior.
2. Pulsar «Preparar simulación» con `baseline` y verificar la región caliente
   centrada, la barra de colores 20–80 °C y los ejes de orientación/dominio.
3. Arrastrar con el ratón para rotar, usar la rueda para zoom y comprobar que
   «Vista inicial» restablece la perspectiva.
4. Probar el slider de opacidad y la casilla de obstáculos; comprobar que los
   obstáculos no aparecen coloreados por temperatura.
5. Seleccionar `random`, `ordered` y `grouped`, preparar cada caso y revisar
   que los obstáculos sean distinguibles y coherentes con la máscara.
6. Cambiar `Nx`, `Ny`, `Nz` a un dominio rectangular (por ejemplo 9×12×15),
   preparar y comprobar proporciones y orientación de ejes.
7. Alternar vista 3D y cortes XY/XZ/YZ; mover el slider y verificar que los
   planos muestran las celdas esperadas y que los límites cambian con el eje.
8. Modificar un parámetro tras preparar y comprobar el aviso de visualización
   desactualizada; preparar de nuevo y verificar que desaparece sin objetos
   duplicados.

## Limitaciones y siguiente iteración (V0.7)

- Sin reproducción continua, avanzar paso a paso, pausa/reanudación, reinicio
  ni control de velocidad.
- Sin gráficas dinámicas de métricas ni ejecución gráfica de lotes.
- La visualización muestra el estado preparado y permite actualizarlo mediante
  `update_temperature`, pero la GUI todavía no avanza la sesión.
- La edición de parámetros internos (`dx`, `dt`, difusividad, temperaturas,
  tamaño de región caliente, umbrales) se realiza editando el JSON.
