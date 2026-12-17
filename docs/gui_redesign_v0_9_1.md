# I4 — V0.9.1: rediseño visual y visualización térmica

Este documento registra las decisiones de diseño, la implementación de los
modos de transparencia, las mediciones de rendimiento y las limitaciones de la
iteración V0.9.1 de la GUI. No se modificaron algoritmos científicos, métricas,
condiciones experimentales ni resultados oficiales.

## 1. Tema visual y recursos

- Paleta centralizada en `src/gui/theme.py` (`PALETTE`) y hoja QSS global
  construida por `build_stylesheet()`.
- Colores base: fondo `#191D24`, paneles `#232932`, visor `#10151D`, controles
  `#303844`, bordes `#38414D`, texto `#E1E7EF`, texto secundario `#A5B0BF`,
  acento `#79ADF0` y acción principal `#376EB5`.
- El QSS cubre menús, sliders, campos numéricos, combos, tooltips, botones,
  scrollbars, progressbar, splitter y tarjetas de métricas. En `launch()` se
  selecciona el estilo Fusion para evitar la apariencia nativa de Windows.
- Iconos SVG embebidos en `src/gui/icons.py` (renderizados con `QSvgRenderer` y
  recoloreables) y recursos SVG para flechas/check en `src/gui/assets/`
  (incluidos como package-data en `pyproject.toml`).
- Matplotlib usa la misma paleta (`graph_colors()`), con fondo oscuro, rejilla
  sutil, colores diferenciados para varianza/gradiente y estado vacío
  «Sin datos» cuando no hay historial.

## 2. Distribución y jerarquía

- `QSplitter` horizontal con tres paneles redimensionables: configuración
  (~23 %), visor + reproducción (~55 %) y métricas (~22 %). Las proporciones se
  mantienen al redimensionar gracias a los factores de estiramiento y a que la
  barra de controles visuales no impone un ancho mínimo dominante.
- Panel izquierdo: parámetros principales, secciones colapsables «Opciones
  avanzadas (malla)» y «Condiciones físicas» cerradas por defecto, y un único
  botón principal «Preparar simulación» que valida con I2 y prepara la sesión.
- Panel central: barra superior compacta con cámara (rotar, zoom, vista
  inicial), selección 3D/XY/XZ/YZ y slider de corte (visible solo en cortes);
  barra de apariencia con modo (Sólido/Transparente/Térmico), opacidad,
  obstáculos y su opacidad; fila térmica con comportamiento, sensibilidad e
  indicador de comportamiento adaptativo; visor oscuro; barra de reproducción
  debajo.
- Panel derecho: tarjetas numéricas compactas (temperatura media, mínima,
  máxima, varianza, gradiente medio, homogenización, tiempo de homogenización
  y difusividad efectiva) con el valor destacado sobre la etiqueta, y gráficas
  integradas. El panel puede ocultarse con el botón de métricas o `Ctrl+M`.
- Barra de reproducción: `[Reiniciar] [Play/Pausa dinámico] [Avanzar paso]
  [Velocidad]` y exportación compacta; debajo, barra de progreso y fila
  tiempo actual / tiempo máximo e iteración. El botón dinámico cambia icono,
  tooltip y comportamiento según el estado (`Preparada`, `En ejecución`,
  `Pausada`). La exportación permanece en **Archivo → Exportar resultados…**
  (`Ctrl+E`) y en el botón compacto de la barra.
- Estado: se retiró el panel inferior permanente. Una barra de estado compacta
  muestra estado de simulación, estado de validación, procedencia de
  dependencias y acceso al registro. El registro (`messages_view`) se expande o
  contrae con el botón «Registro» o `Ctrl+L`. Los errores críticos se muestran
  en una banda de alerta persistente fuera del registro.
- Estado inicial: `launch()` prepara automáticamente el caso base al abrir la
  aplicación, sin iniciar la evolución temporal. Si se usa `MainWindow` sin
  sesión preparada, el visor muestra un mensaje integrado sobre fondo oscuro y
  las gráficas muestran «Sin datos» en lugar de curvas o valores ficticios.

## 3. Modos de visualización y transparencia térmica

### Modos

- **Sólido:** representación convencional sobre la superficie exterior de las
  celdas libres, opacidad uniforme 1.0.
- **Transparente:** opacidad global ajustable mediante slider; el campo usa la
  malla discreta de volumen para poder observar celdas internas.
- **Térmico:** función de transferencia de opacidad dependiente de la
  temperatura, actualizada conforme evoluciona el campo; la escala de colores
  (`clim`) permanece absoluta y fija en el intervalo inicial de celdas libres.

### Malla de volumen discreta

- En los modos transparente y térmico se construye una única vez por sesión una
  `pv.PolyData` con cubos discretos por celda libre (6 caras por celda, pequeño
  hueco de 1.2 % para evitar caras coincidentes). Las celdas bloqueadas quedan
  excluidas de la malla; los obstáculos mantienen su malla y actor propios.
- Se reutiliza el mismo `field_actor` y la misma escala/barra de colores: al
  cambiar de modo se intercambia la entrada del mapper entre la superficie
  exterior y la malla de volumen, sin reconstruir geometría ni mover la cámara.
- Se evaluó el renderizado volumétrico de PyVista (`add_volume`) y se descartó
  como modo principal porque la interpolación y el solapamiento con la máscara
  de obstáculos no conservaban de forma exacta la geometría discreta. La malla
  de caras de celda respeta la máscara y la discreción del autómata.
- Se probó *depth peeling* para superficies translúcidas; en esta configuración
  ocultaba las celdas internas y se desactivó. Las celdas de volumen son cubos
  disjuntos, por lo que el ordenamiento estándar de VTK funciona correctamente.
- Límite de seguridad: por encima de `VOLUME_CELL_LIMIT = 150 000` celdas
  libres no se construye la malla de volumen (6 caras por celda) y se conserva
  la superficie exterior para evitar agotar memoria/GPU; en ese caso se
  recomienda usar cortes internos XY/XZ/YZ.

### Función de opacidad térmica

- Opacidad base `floor = 0.01`, exponente `gamma = 1.35`.
- Sensibilidad `sens` (25 %–400 %, 100 % por defecto): factor
  `scale = 0.5 + 0.5 · sens`.
- **Absoluto:** referencia = intervalo térmico inicial `(T_min0, T_max0)` y
  desplazamiento = temperatura ambiente inicial; `ratio = clip((T - ambiente) /
  (span0 / scale), 0, 1)`.
- **Adaptativo:** referencia = contraste térmico actual `(min_actual, max_actual)`
  de las celdas libres; `ratio = clip((T - min_actual) / (contraste / scale),
  0, 1)`. Umbral de ruido `max(1e-6, 1e-4 · span0)` (0.006 °C para el caso
  base 20–80 °C): si el contraste actual está por debajo del umbral, todas las
  celdas reciben la opacidad uniforme baja `floor` y no se representan regiones
  calientes artificiales. Cuando se selecciona, la interfaz lo identifica con
  la insignia destacada «Adaptativo».
- La curva se muestrea en 64 puntos y se aplica a la lookup table del actor
  (`apply_opacity`) sin alterar los escalares, el rango de color ni la barra de
  colores. En modo adaptativo la curva se recalcula en cada actualización de
  temperatura; en modo absoluto el cambio de opacidad por celda surge del mapeo
  de los escalares actualizados.
- El modo transparente compensa la superposición de caras para que el slider
  represente una opacidad global perceptible; la propiedad de opacidad del
  actor conserva el valor solicitado para compatibilidad de API.

### Obstáculos

- Malla y actor independientes, color neutro `#7B8494` con bordes oscuros y
  opacidad independiente (`set_obstacle_opacity`); visibilidad independiente
  (`set_obstacles_visible`). Ningún control de opacidad del campo modifica los
  obstáculos y viceversa. Se excluyen siempre de la temperatura física.

## 4. Rendimiento y verificaciones

- Benchmark reproducible: `python benchmarks/benchmark_gui.py --label v091_after
  --output-dir results/gui_redesign/benchmarks` (offscreen). Resultados
  principales del JSON `gui_performance_v091_after.json`:
  - `25³`: preparación GUI 221.5 ms, escena 56.5 ms, ciclo de render 61.3 ms,
    RSS pico 263.5 MB; paso científico 1.39 ms.
  - `25×50×25`: preparación 235.1 ms, escena 67.2 ms, render 65.1 ms.
  - `50³`: preparación 378.0 ms, escena 185.3 ms, render 60.0 ms, RSS pico
    384.2 MB; paso científico 17.1 ms.
- La actualización de temperatura no reconstruye mallas ni actores: actualiza
  los escalares de las celdas libres y la curva de opacidad; se mantiene el
  render adaptativo y el blitting de las gráficas de V0.8.
- Pruebas añadidas/actualizadas en `tests/test_visualization.py` y
  `tests/test_gui.py`: tema y QSS, proporciones de paneles, secciones
  colapsables, botón dinámico, preparación automática, barra de estado,
  registro/alertas, estado vacío de gráficas, malla de volumen, modos,
  opacidades térmicas absoluta/adaptativa, sensibilidad, campo uniforme,
  independencia de obstáculos y conservación de cámara.
- Suite completa ejecutada: `237 passed`.

## 5. Capturas de pantalla

Las imágenes están en `results/gui_redesign/` (ver su `README.md`):

- `before/`: interfaz V0.9 previa al rediseño (tema claro, panel inferior
  permanente, botones separados, sin interior visible).
- `after/`: interfaz V0.9.1 con tema oscuro, tres paneles, barra de reproducción,
  estado compacto y visualización térmica del volumen; incluye caso base
  preparado y pausado (con comportamiento adaptativo) y las distribuciones
  `random`, `ordered` y `clustered`.
- Script reproducible: `scripts/capture_gui_screenshots.py` (con `--src` se
  puede capturar la versión anterior desde un worktree).

## 6. Limitaciones encontradas

- La malla de volumen discreta (6 caras por celda) está limitada a 150 000
  celdas libres para proteger memoria/GPU; por encima se usa la superficie
  exterior en los modos transparente/térmico y los cortes internos siguen
  disponibles para inspeccionar el interior.
- El comportamiento adaptativo usa el contraste global mínimo/máximo actual:
  no amplifica ruido por debajo del umbral, pero en campos con un único valor
  atípico extremo puede marcar más contraste que un estimador por percentiles.
- La captura automática de pantalla se realizó en Windows con pantalla real;
  la verificación visual OpenGL final sigue recomendándose de forma manual antes
  de exponer, como en V0.9.
- La edición de parámetros internos (`dx`, `dt`, difusividad, temperaturas,
  umbrales) continúa en los JSON; no se añadió ejecución gráfica de lotes ni
  desplazamiento temporal retrospectivo.
- No se ejecutaron las 45 simulaciones oficiales ni se modificaron resultados
  científicos.
