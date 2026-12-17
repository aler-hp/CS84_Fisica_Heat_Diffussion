# Capturas de la revisión visual V0.9.1

Directorio independiente de resultados científicos. Las capturas se generaron
con `scripts/capture_gui_screenshots.py` usando los escenarios de
`configs/demo/` y el caso base con 140 iteraciones para la captura pausada.

## Antes (`before/`)

Interfaz V0.9 previa al rediseño (capturada desde el commit base con un
worktree temporal, sin modificar el repositorio):

| Archivo | Estado |
|---|---|
| `before_baseline_prepared.png` | Caso base preparado |
| `before_baseline_paused.png` | Caso base pausado tras 140 iteraciones |
| `before_random_prepared.png` | Distribución aleatoria 20 % preparada |
| `before_ordered_prepared.png` | Distribución ordenada 20 % preparada |
| `before_clustered_prepared.png` | Distribución agrupada 20 % preparada |

## Después (`after/`)

Interfaz V0.9.1 con tema oscuro y visualización térmica del volumen:

| Archivo | Estado |
|---|---|
| `after_baseline_prepared.png` | Caso base preparado (modo térmico absoluto, núcleo caliente visible) |
| `after_baseline_paused.png` | Caso base pausado a `t = 0.14 s`; comportamiento adaptativo identificado |
| `after_random_prepared.png` | Distribución aleatoria 20 % (obstáculos semitransparentes) |
| `after_ordered_prepared.png` | Distribución ordenada 20 % |
| `after_clustered_prepared.png` | Distribución agrupada 20 % |

## Benchmark

`benchmarks/gui_performance_v091_after.json` contiene el benchmark offscreen de
V0.9.1 (`25³`, `50³`, `25×50×25` y distribuciones de obstáculos). Resumen en
`docs/gui_redesign_v0_9_1.md`.
