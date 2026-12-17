# Guía de demostración — Simulación de difusión térmica 3D con obstáculos

Esta guía permite ejecutar la aplicación final (I4 V0.9.2) con los módulos
científicos definitivos de I1 (simulador/obstáculos), I2 (validación), I3
(métricas) e I5 (análisis), sin dependencias provisionales. Los mocks de
`fixtures/` se conservan únicamente para pruebas de desarrollo y **no** se
seleccionan en la demostración.

## 1. Instalación

Requisitos: Python ≥ 3.10.

```bash
python -m venv .venv
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
# Linux/macOS: source .venv/bin/activate

# Infraestructura y pruebas (sin librerías gráficas)
python -m pip install -e ".[dev]"

# Aplicación gráfica (PySide6 + PyVista + PyVistaQt)
python -m pip install -e ".[gui]"

# Opcional: ambos extras
python -m pip install -e ".[dev,gui]"
```

Verificación rápida sin abrir ventana:

```bash
python -c "import simulation, validation, metrics, experimentation, analysis; print('OK')"
python -m pytest -q
```

La ejecución por terminal no requiere PySide6/PyVista/PyVistaQt.

## 2. Escenarios de demostración

Archivos en `configs/demo/` (mismas condiciones físicas y numéricas del plan
oficial `configs/experiment_plan.json`):

| Archivo | Distribución | Densidad | Semilla | `run_id` | Qué observar |
|---|---|---:|---:|---|---|
| `baseline.json` | `none` | 0 % | — | `demo_baseline` | Difusión de referencia desde la región caliente central. |
| `random.json` | `random` | 20 % | 42 | `demo_random_20_seed42` | Medio irregular: caminos térmicos tortuosos y obstáculos dispersos. |
| `ordered.json` | `ordered` | 20 % | — | `demo_ordered_20` | Red regular de obstáculos (determinista). |
| `clustered.json` | `grouped` | 20 % | 42 | `demo_clustered_20_seed42` | Cúmulos/barreras aislantes concentradas. |

Condiciones comunes: dominio `0.025³ m`, malla `25³`, `dx = 0.001 m`,
`dt = 0.001 s`, `max_time = 2.0 s` (2000 iteraciones), cobre
`D = 0.00011625 m²/s`, frontera adiabática, ambiente `20 °C`, región caliente
central `0.005³ m` a `80 °C`, métricas cada iteración, snapshots cada 50
iteraciones y `effective_diffusivity_fit_window = null` (por eso la difusividad
efectiva aparece como «No disponible»).

## 3. Lanzamiento

```bash
python app.py
```

Se abre la ventana **«Difusión térmica 3D — Simulación interactiva»** con el
tema oscuro V0.9.2. El caso base se prepara automáticamente al iniciar (sin
comenzar la evolución temporal) en modo **Térmico + Adaptativo**, y se muestran:

- panel izquierdo (~19 %, ocultable con `Ctrl+B` o el botón de barra lateral):
  configuración, secciones colapsables de malla y condiciones físicas, y un
  único botón **«Preparar simulación»**;
- panel central (~60 %): barra compacta con cámara, botones `3D/XY/XZ/YZ`,
  cuadrícula conmutable (`Ctrl+G`), visor tridimensional con ejes en `mm`,
  controles del modo activo/obstáculos y barra de reproducción debajo del visor;
- panel derecho (~21 %): métricas en tarjetas con tipografía sans-serif y
  gráficas de varianza/gradiente (colapsable con el botón de métricas o
  `Ctrl+M`);
- barra de estado compacta: estado, validación, procedencia de dependencias y
  botón **Registro** (`Ctrl+L`) para expandir/contraer el registro de mensajes.

En la barra de estado debe indicar `Dependencias reales (I1/I2/I3)` (el texto
completo está en el tooltip). Si apareciera un aviso de dependencias
provisionales, cierre la aplicación y ejecute `python app.py` sin inyectar
mocks.

## 4. Secuencia breve de demostración (≈ 5–8 minutos)

Sugerencia: usar velocidad `4×` para completar los 2 s físicos en unos
segundos y detenerse en los momentos de inspección.

### Paso 1 — Caso base sin obstáculos

1. **Archivo → Cargar configuración…** → `configs/demo/baseline.json` (o usar
   el caso base ya preparado al abrir la app).
2. Si hace falta, pulsar **«Preparar simulación»**. En modo **Térmico** debe
   verse la región caliente central (cubo de 5×5×5 celdas) a través del volumen,
   la barra de colores `Temperatura (°C)` fija entre 20 y 80 °C y los ejes en
   `mm` con sus marcas adaptadas al dominio. El selector de **Modo** permite
   alternar Sólido, Transparente y Térmico; en Térmico pueden compararse los
   comportamientos **Absoluto** y **Adaptativo** (predeterminado, con insignia
   resaltada) y ajustar la **Sensibilidad**. El botón de cuadrícula de la barra
   superior permite ocultar las líneas de referencia manteniendo el indicador
   XYZ.
3. Seleccionar velocidad `4×` y pulsar el botón dinámico **Play**.
4. Observar cómo el color caliente se difunde desde el centro hacia los bordes
   adiabáticos; la barra de reproducción actualiza progreso, tiempo e iteración,
   y el panel derecho actualiza las tarjetas de temperaturas, varianza,
   gradiente, homogenización y las gráficas.
5. A mitad de la evolución pulsar el botón dinámico **Pausar**:
   - verificar que tiempo e iteración se detienen;
   - arrastrar con el ratón para rotar y usar la rueda para zoom;
   - en **Modo Transparente**, mover el slider de **Opacidad** para ver el
     interior; la opacidad y visibilidad de **Obstáculos** son independientes;
   - en **Modo Térmico**, probar **Adaptativo** en etapas avanzadas para
     inspeccionar el contraste térmico restante sin alterar la escala absoluta;
   - pulsar los botones compactos `XY`, `XZ` y `YZ` y mover el selector de
     posición para inspeccionar planos internos (el selector solo aparece en
     cortes y se adapta a la dimensión del eje: Z para XY, Y para XZ, X para
     YZ);
   - usar **Avanzar paso** para comprobar que avanza exactamente una iteración.
6. Pulsar el botón dinámico **Reanudar** y dejar finalizar. Comprobar que el
   estado cambia a **Finalizada** y que **Exportar** (botón compacto o
   **Archivo → Exportar resultados…**) se habilita.
7. Opcional: **Archivo → Exportar resultados…**, elegir una carpeta nueva
   (por ejemplo `results/experiments/real/demo_baseline`) y revisar
   `metadata.json` (`execution_mode: "interactive"`, `interactive: true`,
   `origin: "experimental"`, `uses_provisional: false`). No reutilizar un
   directorio con resultados previos: la exportación no sobrescribe.

### Paso 2 — Inspección y reinicio

1. Con la simulación finalizada o pausada, pulsar **«Reiniciar»**: debe
   recuperarse exactamente la región caliente inicial y la misma máscara de
   obstáculos (sin generar una distribución nueva). El estado vuelve a
   **Preparada** y las métricas a `t = 0`.
2. Comprobar que cámara/cortes no se rompen y que el panel de métricas vuelve a
   mostrar el estado inicial.

### Paso 3 — Medio irregular (aleatorio 20 %)

1. **Archivo → Cargar configuración…** → `configs/demo/random.json`.
2. **Preparar simulación**. Observar los obstáculos gris neutro dispersos, con
   la región caliente protegida. El color neutro y el tooltip del control
   indican que corresponden a regiones sin temperatura física; su opacidad y
   visibilidad se ajustan de forma independiente.
3. Iniciar a `4×`, pausar a mitad y alternar entre modo Térmico, modo
   Transparente, opacidad de campo/obstáculos y cortes internos: los frentes
   térmicos rodean obstáculos y aparecen zonas con distinta velocidad de
   difusión.
4. Reanudar hasta finalizar y comparar cualitativamente las gráficas de
   varianza/gradiente con el caso base (el obstáculo aislante modifica el
   camino efectivo de difusión).

### Paso 4 — Distribución regular y agrupada

Repetir el flujo breve con:

- `configs/demo/ordered.json`: se aprecia una red regular de celdas
  bloqueadas; la difusión sigue patrones repetitivos.
- `configs/demo/clustered.json`: aparecen cúmulos/barreras más compactas que
  separan regiones y obligan a la energía a rodearlas.

En cada escenario se puede usar **Descartar sesión** para limpiar visor y
métricas antes de cargar el siguiente archivo, o simplemente cargar la nueva
configuración (la sesión anterior se invalida).

### Paso 5 — Métricas y exportación

- En la barra de reproducción observar tiempo actual/máximo, iteración y
  progreso; en el panel derecho (tipografía sans-serif con cifras tabulares),
  T media, T mínima, T máxima, varianza espacial, gradiente térmico medio,
  estado/tiempo de homogenización y difusividad efectiva. Los valores muy
  pequeños se muestran en notación científica.
- En los escenarios de demostración `effective_diffusivity_fit_window` es
  `null`, por lo que la difusividad efectiva se muestra como «No disponible»
  (no como cero). Si se carga una configuración con ventana de ajuste válida,
  I3 la reporta cuando existe ajuste.
- Las gráficas de varianza y gradiente se actualizan con frecuencia limitada
  (0.25 s), usan blitting para no bloquear la interfaz y muestran «Sin datos»
  cuando todavía no hay historial.
- El registro de mensajes se abre o cierra desde el botón **Registro** de la
  barra de estado (`Ctrl+L`); los errores críticos permanecen visibles en la
  banda de alerta aunque el registro esté contraído.

Compatibilidad con I5 sobre un directorio exportado:

```python
from analysis import (
    load_results,
    calculate_statistics,
    generate_comparison_tables,
    generate_comparison_plots,
)

data = load_results("results/experiments/real/demo_baseline")
print(data["summary"][["run_id", "distribution", "density_requested", "final_variance"]])
stats = calculate_statistics(data["summary"])
tables = generate_comparison_tables(data["summary"])
# generate_comparison_plots(data["summary"], data["timeseries"], output_dir="...")
```

## 5. Rendimiento y recomendaciones

Mediciones de referencia (offscreen, `results/gui_benchmarks/README.md`):

- `25³` (15 625 celdas): paso científico ≈ 1 ms; escena ≈ 40 ms.
- `25×50×25` (31 250): paso ≈ 2 ms.
- `50³` (125 000): paso ≈ 15–17 ms; recomendado como límite práctico para
  interacción fluida.
- `100³` (1 000 000): prueba de estrés; paso ≈ 0.17–0.21 s, pico ≈ 0.56 GB.
  El worker `QThread` mantiene la interfaz mayormente responsiva, pero cada
  paso supera el presupuesto de 20 ms. Para la demostración se recomienda
  mantenerse en `25³` o `25×50×25`; si se muestra `100³`, usar velocidad `1×`
  o pausar con frecuencia.

Los avisos de malla grande en **Opciones avanzadas** son informativos y no
bloquean la configuración.

## 6. Solución de problemas

- **PySide6 no instalado:** `pip install -e ".[gui]"`. La CLI sigue
  funcionando sin GUI.
- **Faltan PyVista/PyVistaQt:** la configuración y ejecución siguen disponibles
  con un aviso en el panel central; instalar con `[gui]`.
- **Configuración inválida:** el panel inferior muestra los errores de I2 y el
  estado pasa a **Error**; corregir el JSON o los controles y preparar de nuevo.
- **JSON incorrecto:** el mensaje de error aparece en el panel inferior sin
  modificar la configuración vigente.
- **Exportación rechazada:** el directorio ya contiene resultados; elegir una
  carpeta nueva (no se sobrescribe).
- **Simulación lenta:** reducir `Nx/Ny/Nz`, usar cortes o velocidad mayor solo
  en mallas pequeñas.

## 7. Comprobación manual sugerida antes de exponer

Las pruebas automatizadas se ejecutan en modo offscreen. Antes de la
presentación se recomienda una comprobación visual humana de 2–3 minutos:

1. Abrir `python app.py` en la pantalla de presentación.
2. Preparar `baseline.json`, iniciar a `4×`, pausar y rotar/zoom.
3. Probar un corte XY y la opacidad.
4. Preparar `random.json` y confirmar que se distinguen obstáculos y campo.
5. Colapsar/restaurar el panel de métricas (`Ctrl+M`) y finalizar/exportar a
   una carpeta temporal.
6. Cerrar la ventana y confirmar que no quedan procesos ni errores en consola.

## 8. Nota sobre el lote oficial de 45 simulaciones

El plan oficial se valida con el preflight (`python -m experimentation --plan
configs/experiment_plan.json --check-only`). Las 45 ejecuciones definitivas no
se lanzan automáticamente desde la GUI ni desde esta guía; se ejecutan desde la
CLI cuando el equipo lo autorice (`--plan ... --output ... --official`). Los
resultados piloto reales existentes (`results/pilot_real/`) se verifican contra
los módulos actuales y son compatibles con I5. El detalle de la revisión final
está en `results/readiness/final_integration_report.json` y puede regenerarse
con:

```bash
python scripts/verify_final_integration.py \
    --output results/readiness/final_integration_report.json \
    --run-tests --check-clean-env
```

La opción `--check-clean-env` crea un entorno virtual temporal, instala
`.[dev,gui]` y verifica importaciones, CLI e I5 sin modificar los resultados
existentes.

## V0.9.3 — Región caliente avanzada y fuente térmica permanente

- `initial_conditions.hot_region_size` sigue almacenando dimensiones físicas
  (m); la GUI permite editar la región en celdas (X/Y/Z, 5×5×5 por defecto) y
  deriva el tamaño físico con `dx`. Se garantiza región centrada, entera,
  positiva y contenida en la malla; al reducir la malla se recorta si excede.
- `initial_conditions.maintain_hot_temperature` (booleano opcional, ausente =
  `false`) activa una única fuente térmica permanente fija: I1 impone
  `hot_temperature` en las celdas libres de la región caliente en cada paso
  físico. Sin fuentes múltiples, móviles o variables.
- I2 emite advertencias de no aplicabilidad (conservación de energía,
  difusividad efectiva y diseño oficial); `check_energy_conservation` admite
  `maintain_hot_temperature=True` y retorna `applicable=False, passed=None`.
- I3 sigue registrando varianza, gradiente y homogenización; con fuente activa
  `effective_diffusivity` y `effective_diffusivity_r2` se reportan como `None`.
- Las 45 configuraciones oficiales y `configs/experiment_plan.json` no se
  modificaron; las configuraciones antiguas conservan su comportamiento exacto.
