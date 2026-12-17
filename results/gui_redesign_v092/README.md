# Capturas y evaluación visual V0.9.2

Directorio independiente de resultados científicos. Las capturas `before/` son
la interfaz V0.9.1 previa a esta iteración; `after/` es la interfaz V0.9.2 con
ejes en milímetros, nueva paleta térmica, controles compactos y transparencia
adaptativa por defecto.

## Antes (`before/`)

| Archivo | Estado |
|---|---|
| `before_baseline_absolute_t0.000.png` | Caso base preparado |
| `before_baseline_absolute_t0.050.png` | Difusión intermedia (`0.050 s`) |
| `before_baseline_absolute_t0.200.png` | Difusión avanzada (`0.200 s`) |

## Después (`after/`)

| Archivo | Estado |
|---|---|
| `after_baseline_adaptive_t0.000.png` | Caso base preparado (térmico adaptativo por defecto) |
| `after_baseline_absolute_t0.050.png` | `0.050 s`, transparencia absoluta |
| `after_baseline_adaptive_t0.050.png` | `0.050 s`, transparencia adaptativa |
| `after_baseline_absolute_t0.200.png` | `0.200 s`, transparencia absoluta |
| `after_baseline_adaptive_t0.200.png` | `0.200 s`, transparencia adaptativa |

## Evaluación con campos reales (`evaluation/`)

Generada por `scripts/evaluate_visual_diffusion.py` con I1/I2/I3 reales:

- `contact_baseline.png`, `contact_random_20.png`, `contact_random_30.png`,
  `contact_ordered_20.png`, `contact_ordered_30.png`,
  `contact_clustered_20.png`, `contact_clustered_30.png`: 6 tiempos
  (`0.000–0.350 s`) en fila superior absoluta y fila inferior adaptativa.
- `contact_baseline_slices_t0.050.png`: cortes XY, XZ y YZ.
- `evaluation.json`: temperaturas reales, opacidades, luminancia de captura y
  conservación de cámara.

## Benchmark

`benchmarks/gui_performance_v092_after.json` contiene las mediciones offscreen
de V0.9.2. Detalles y decisiones en `docs/gui_refinement_v0_9_2.md`.
