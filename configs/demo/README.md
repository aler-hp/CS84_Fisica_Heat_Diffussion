# Configuraciones de demostración (I4 V0.9)

Escenarios reproducibles para la presentación, con las mismas condiciones
físicas y numéricas del diseño experimental oficial (`configs/experiment_plan.json`):
dominio `0.025³ m`, malla `25³`, `dx = 0.001 m`, `dt = 0.001 s`,
`max_time = 2.0 s`, cobre (`D = 0.00011625 m²/s`), frontera adiabática,
región caliente `0.005³ m` a `80 °C` sobre ambiente `20 °C`, métricas cada
iteración y snapshots cada 50 iteraciones.

| Archivo | Distribución | Densidad | Semilla | `run_id` | Propósito |
|---|---|---:|---:|---|---|
| `baseline.json` | `none` | 0 % | — | `demo_baseline` | Comportamiento de referencia sin obstáculos. |
| `random.json` | `random` | 20 % | 42 | `demo_random_20_seed42` | Difusión en medio irregular. |
| `ordered.json` | `ordered` | 20 % | — (determinista) | `demo_ordered_20` | Efecto de una distribución regular. |
| `clustered.json` | `grouped` | 20 % | 42 | `demo_clustered_20_seed42` | Efecto de barreras concentradas. |

Todas usan componentes reales de I1–I3 y pueden cargarse directamente desde la
GUI (**Archivo → Cargar configuración…**). La guía paso a paso está en
[`docs/demonstration.md`](../../docs/demonstration.md).
