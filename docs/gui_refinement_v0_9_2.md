# I4 — V0.9.2: refinamiento de la visualización y acabado final

Esta iteración refina la GUI V0.9.1 sin cambiar el modelo científico, las
métricas, los parámetros experimentales ni los resultados oficiales. El
rediseño oscuro de tres paneles se conserva; los cambios se concentran en el
visor tridimensional, la transparencia, la barra de controles y la legibilidad
del panel de métricas.

## 1. Revisión inicial

Se ejecutó el caso base con campos reales de I1/I2/I3 y se identificaron:

- ejes en metros con etiquetas repetidas `0.0` en un dominio de `25 mm`;
- líneas de referencia blancas demasiado intensas/gruesas;
- selector ancho de vista y barra de visualización de tres filas;
- panel izquierdo de ~23 % y sin posibilidad de ocultarlo;
- controles de obstáculos siempre habilitados aunque no hubiera obstáculos;
- métricas con tipografía monoespaciada y ligero desbordamiento horizontal al
  aumentar el tamaño;
- en modo térmico absoluto el campo casi desaparecía en etapas avanzadas
  (`t ≥ 0.20 s`) al acercarse al equilibrio;
- el modo adaptativo no suavizaba la referencia entre actualizaciones.

## 2. Visor tridimensional

### Ejes y cuadrícula

- La conversión visual es **m → mm** (`DISPLAY_UNIT_SCALE = 1000`): se aplica
  una escala uniforme a los actores del visor y los límites de cámara/ejes se
  expresan en mm. Las mallas, `dx`, los campos y las métricas internas siguen en
  las unidades originales del simulador.
- Títulos de ejes: `x (mm)`, `y (mm)`, `z (mm)`.
- Formato de marcas adaptativo según la dimensión real del dominio: por ejemplo
  `%.0f` para el dominio `25×25×25 mm` (marcas 0, 6, 12, 18, 25) y `%.1f`
  para dominios sub-milimétricos; se evita la repetición de `0.0`.
- Líneas de ejes con opacidad 0.68 y cuadrícula con opacidad 0.22, ambas de
  grosor 1 px.
- Botón compacto de **cuadrícula** en la barra superior y acción
  **Ver → Mostrar cuadrícula** (`Ctrl+G`). Al ocultarla se conservan los ejes,
  las etiquetas y el indicador de orientación XYZ.

### Paleta térmica

Se evaluaron `inferno`, `turbo` y una paleta azul–cian–amarillo–rojo sobre el
fondo `#10151D`, considerando celdas frías con baja opacidad, obstáculos grises
y etapas avanzadas de difusión:

| Paleta | Color frío aprox. | Contraste aprox. frío/fondo | Observación |
|---|---|---:|---|
| `inferno` | `(0, 0, 4)` | 1.14 | El extremo frío se confunde con el fondo oscuro y pierde la difusión tardía. |
| `turbo` | `(48, 18, 59)` | 1.12 | Muy saturada; el azul/púrpura frío también queda oscuro sobre el fondo y su luminancia no es monótona. |
| Azul–cian–amarillo–rojo | `#2563EB` | 3.54 | Frío visible sobre el fondo oscuro; cian/amarillo/rojo diferenciados; el gris neutro de obstáculos mantiene contraste de croma. |

Seleccionada: **azul–cian–amarillo–rojo** (`#2563EB → #22D3EE → #FDE047 →
#F97316 → #DC2626`), sin selector en la interfaz y con la escala absoluta fija
durante cada simulación. La barra de colores mantiene `Temperatura (°C)` y el
rango inicial de celdas libres.

## 3. Transparencia y obstáculos

- **Absoluto:** mantiene la referencia del intervalo térmico inicial. En el caso
  base, la opacidad en el máximo actual cae de `1.0` en `t=0` a `0.258` en
  `t=0.025 s`, `0.096` en `0.050 s`, `0.035` en `0.100 s`, `0.016` en
  `0.200 s` y `0.011` en `0.350 s`; el campo se desvanece de forma coherente con
  la escala fija.
- **Adaptativo:** normaliza la opacidad con el contraste actual de las celdas
  libres. En los mismos tiempos la opacidad máxima es `1.0` y la intermedia
  `0.411`, de modo que la región caliente y su expansión siguen siendo visibles
  incluso con contraste de ~`0.4 °C`. La referencia se suaviza con factor
  `0.25` entre actualizaciones para evitar saltos bruscos; los cambios grandes o
  un reinicio de sesión reinician la referencia. Si el contraste actual cae por
  debajo del umbral de ruido (`max(1e-6, 1e-4 · span0)`; `0.006 °C` en el caso
  base), todas las celdas reciben la opacidad uniforme baja (`0.008`) y no se
  amplifica ruido numérico.
- El modo **Térmico + Adaptativo** queda como opción predeterminada de la
  demostración, con la insignia «Adaptativo» destacada. La escala de colores, los
  valores físicos y la barra de colores no cambian al adaptar la transparencia.
- **Obstáculos:** color neutro `#8B95A5`, opacidad por defecto `55 %` y control
  independiente de visibilidad/opacidad. Los controles se deshabilitan cuando
  la configuración no contiene obstáculos o cuando están ocultos. En las
  distribuciones al 20 % y 30 % el núcleo caliente en `t=0` y la difusión
  adaptativa posterior siguen siendo observables a través de los obstáculos.
- Cuando las celdas libres son casi transparentes se conserva el contorno
  discreto del dominio mediante los ejes/aristas y el indicador XYZ.

## 4. Evaluación visual con campos reales

Script reproducible:
`python scripts/evaluate_visual_diffusion.py --output-dir results/gui_redesign_v092/evaluation`.

- Escenarios: `baseline`, `random` 20/30 %, `ordered` 20/30 % y `clustered`
  20/30 %; tiempos `0.000, 0.025, 0.050, 0.100, 0.200, 0.350 s`; comparación
  absoluto/adaptativo en cada estado.
- Resultados: `contact_<escenario>.png` (6 tiempos × 2 comportamientos) y
  `contact_baseline_slices_t0.050.png` (cortes XY, XZ, YZ), más
  `evaluation.json` con temperaturas reales, opacidades, luminancia de la
  captura y comprobación de cámara.
- La cámara se conservó en todas las actualizaciones y escenarios
  (`camera_preserved=true`); los cortes XY/XZ/YZ se generaron correctamente en
  el caso base a `t=0.050 s`.
- La evaluación automática cubre visibilidad/contraste y conservación de
  cámara; la apreciación subjetiva final de legibilidad y posibles artefactos
  OpenGL en una pantalla física concreta sigue siendo una comprobación manual
  recomendada.

## 5. Interfaz refinada

- Panel izquierdo inicial ≈19 % (`stretch 19/60/21`), ocultable con el botón de
  la barra superior o **Ver → Mostrar panel de configuración** (`Ctrl+B`).
- Barra de visualización en dos filas compactas:
  - acciones de cámara agrupadas y botones compactos de vista `3D`, `XY`, `XZ`,
    `YZ` (se conserva un combo oculto por compatibilidad de API);
  - selector de posición `Z/Y/X: n / N` visible únicamente en cortes;
  - controles de transparencia mostrados solo para el modo activo
    (Transparente: opacidad; Térmico: comportamiento, sensibilidad e insignia);
  - botones de cuadrícula, panel de configuración y métricas con iconos y
    tooltips; controles de obstáculos deshabilitados sin obstáculos.
- Métricas: fuente sans-serif, valores de 15 px, cifras tabulares mediante
  `QFont.Tag("tnum")`, formateo científico para varianza/gradiente `< 1e-3`,
  tiempo de homogenización `< 1e-4` y notación compacta para difusividades muy
  pequeñas; se conservan unidades, estados no disponibles y el contenido de las
  gráficas. Se corrigió el desbordamiento horizontal del panel derecho.
- Se conservan la barra de reproducción, la barra de estado y el registro
  desplegable de V0.9.1.

## 6. Pruebas y rendimiento

- Suite completa: **242 passed**.
- Pruebas nuevas: ejes mm/precisión/cuadrícula/dominio rectangular, paleta,
  suavizado adaptativo, campo uniforme, botones de vista, selector de corte,
  ocultado del panel izquierdo, controles de obstáculos deshabilitados,
  propiedades sans-serif/tabulares y notación científica.
- Benchmark V0.9.2 en `results/gui_redesign_v092/benchmarks/`:
  - `25³`: preparación GUI 201.5 ms, escena 54.8 ms, RSS pico 262.8 MB;
  - `25×50×25`: preparación 223.4 ms, escena 68.3 ms;
  - `50³`: preparación 351.7 ms, escena 175.1 ms, RSS pico 384.2 MB.
  - El ciclo de render offscreen es ruidoso (~100 ms en esta ejecución);
    cálculo y render siguen separados y el presupuesto por tick no cambió.

## 7. Limitaciones pendientes

- La malla de volumen discreta mantiene el límite de 150 000 celdas libres; por
  encima se usa la superficie exterior en transparente/térmico y se recomiendan
  los cortes internos.
- El comportamiento adaptativo usa el mínimo/máximo global suavizado; un valor
  atípico extremo puede dominar el contraste.
- La comprobación visual final en pantalla física y la ausencia de artefactos
  OpenGL específicos del equipo siguen siendo una verificación manual.
- No se ejecutaron las 45 simulaciones oficiales ni se modificaron resultados
  científicos.
