# Benchmark de la GUI interactiva (I4 V0.8)

Esta carpeta contiene mediciones de rendimiento de la GUI **separadas de los
resultados científicos** del proyecto (`results/validation/`,
`results/experiments/`). Se generan con:

```bash
python benchmarks/benchmark_gui.py --label before
python benchmarks/benchmark_gui.py --label after --include-stress
```

Archivos:

- `gui_performance_before.json`: medición previa a las optimizaciones de V0.8.
- `gui_performance_after.json`: medición posterior (incluye la matriz de estrés
  `100 × 100 × 100`).

## Metodología

- Ejecución offscreen (`QT_QPA_PLATFORM=offscreen`, `PYVISTA_OFF_SCREEN=true`)
  con Qt 6 / PySide6, PyVista/PyVistaQt y componentes reales de I1–I3.
- Matrices: `25³` (15 625 celdas), `50³` (125 000), `25×50×25` (31 250) y
  `100³` (1 000 000, estrés opcional). Las tres distribuciones de obstáculos
  se miden además sobre `25³` con densidad 0.10.
- `prepare_gui_ms`: creación de sesión + visualización + panel de métricas
  (incluye el primer dibujo de ejes; es un coste único por preparación).
- `scientific_step_ms`: un paso de `SimulationSession` (I1 + métricas I3), sin
  renderizado.
- `temperature_fetch_ms`: copia del campo actual desde el simulador.
- `render_cycle_ms`: copia/actualización del visor + métricas + estado en
  `MainWindow._render_simulation`, seguido de `processEvents` offscreen.
- `viewer_scene_ms`: construcción de mallas y actores del visor.
- Memoria: RSS del proceso (`psutil`), antes de preparar y pico observado.
- Gráficas: actualización de una serie temporal de 2000 puntos en el panel de
  métricas (blitting) y redibujado completo de referencia.

Los tiempos de `render_cycle_ms` en modo offscreen incluyen el procesamiento de
eventos de pintado de Qt/VTK y presentan variabilidad; se reportan junto con
`temperature_fetch_ms`, `viewer_scene_ms` y las mediciones de gráficas, que son
más estables. En una pantalla real los costes OpenGL pueden variar.

## Resultados principales (antes → después)

| Matriz | `prepare_gui_ms` | `scientific_step_ms` | `temperature_fetch_ms` | `render_cycle_ms` | Memoria tras preparar |
|---|---:|---:|---:|---:|---:|
| 25³ | 147.7 → 162.5 ms* | 1.06 → 1.05 ms | 0.034 → 0.015 ms | 25.2 → 46.7 ms* | 246.5 → 249.6 MB |
| 50³ | 186.0 → 227.7 ms* | 15.04 → 15.98 ms | 0.336 → 0.093 ms | 46.8 → 47.3 ms | 276.7 → 278.7 MB |
| 25×50×25 | 181.4 → 177.2 ms | 2.20 → 2.12 ms | 0.047 → 0.031 ms | 51.7 → 123.6 ms* | 287.3 → 277.7 MB |
| 100³ | 655.3 → 759.6 ms* | 206.0 → 175.2 ms | 5.82 → 2.36 ms | 91.7 → 60.8 ms | 451.8 → 447.0 MB |

\* Valores dominados por el pintado inicial de ejes Qt/Matplotlib y por el
procesamiento de eventos offscreen; el primer dibujo de gráficas se realiza
ahora de forma síncrona durante la preparación (antes quedaba diferido). La
preparación de la escena `100³` medida por separado es ~307–391 ms y el pico
de memoria ~558 MB. En `100³` el coste científico por paso (~0.17–0.21 s) es
el cuello de botella dominante, no el visor.

### Gráficas dinámicas (2000 puntos)

| Métrica | Antes | Después |
|---|---:|---:|
| Actualización completa (antes `draw_idle` + repintado) | ~313 ms | — |
| Actualización con blitting (solo líneas) | — | ~29–37 ms |
| Redibujado completo de referencia (solo cambio de escala/resize) | — | ~129–132 ms |

El blitting evita el redibujado completo de ejes/leyendas en cada actualización;
solo se redibuja el fondo cuando cambian las escalas o al redimensionar. La
frecuencia de actualización gráfica sigue limitada a `graph_interval_s`
(0.25 s por defecto).

### Distribuciones de obstáculos sobre 25³ (después)

| Distribución | Preparación GUI | Paso científico | Fetch | Render | Memoria tras preparar |
|---|---:|---:|---:|---:|---:|
| `random` | 230.5 ms | 1.80 ms | 0.02 ms | 108.9 ms | 333.4 MB |
| `ordered` | 254.4 ms | 2.49 ms | 0.02 ms | 92.5 ms | 344.4 MB |
| `grouped` | 220.2 ms | 1.68 ms | 0.01 ms | 84.9 ms | 354.8 MB |

(El pico de RSS incluye la matriz `100³` medida antes en el mismo proceso; las
cifras de memoria tras preparar son las comparables entre configuraciones.)

## Optimizaciones aplicadas

1. **Menos copias de matrices:** se eliminó la copia redundante en
   `GuiController.get_current_temperature` (`HeatSimulator` ya devuelve una
   copia); el visor acepta `copy=False` en las rutas internas de la GUI y usa
   índices aplanados orden C precalculados para extraer solo las celdas libres
   (`~60 %` menos tiempo de fetch en `100³`).
2. **Estado sin escaneos redundantes:** `metrics_snapshot` incluye forma de
   malla y métricas estáticas de obstáculos; `_update_status` ya no llama a
   `session_info()` ni copia/recorre todo el campo en cada render.
3. **Visor:** umbral de bordes por celda (`EDGE_CELL_LIMIT = 150 000`, justificado
   por el coste de malla/aristas en la prueba de estrés), barra de colores
   vertical y leyenda textual de obstáculos.
4. **Respuesta durante la ejecución:** bloques de cálculo con presupuesto de
   tiempo (`20 ms`) en `QTimer`; para matrices grandes (`>= 250 000` celdas) se
   usa un `QThread` opcional que ejecuta únicamente el bloque de pasos y avisa
   al hilo principal. El intervalo de render se adapta si un fotograma tarda
   más que el intervalo base.
5. **Gráficas:** blitting de Matplotlib para actualizaciones de líneas y
   redibujado completo solo ante cambios de escala/resize.
6. **Presentación y limpieza:** panel de métricas compacto en cuadrícula con
   tipografía monoespaciada, panel de métricas colapsable (`Ctrl+M` o botón
   «Métricas»), estilos consistentes, aviso de malla grande, liberación de
   referencias al cerrar y bloqueo/reanudación segura de hilos.

## Respuesta observada (100³, prueba de estrés)

Con un `QTimer` síncrono el bloque de 4 pasos tardaba ~720 ms y bloqueaba el
bucle de eventos. Con el presupuesto de tiempo + `QThread`:
- p95 de latencia del latido de interfaz (~10 ms): **~14 ms** frente a
  **~366 ms** en modo síncrono;
- un paso individual de `100³` sigue tardando ~0.17–0.21 s, por lo que el
  bloqueo máximo observado (~0.34 s) corresponde a un paso en curso;
- para uso interactivo se recomienda hasta `50³` (~15–17 ms/paso) o usar
  cortes/reducir resolución; `100³` consume ~558 MB de pico y es una prueba de
  estrés, no un tamaño recomendado para tiempo real.
