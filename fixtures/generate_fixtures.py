"""Generador reproducible de fixtures sinteticos.

Uso
---
Desde la raiz del repositorio::

    python fixtures/generate_fixtures.py
    python fixtures/generate_fixtures.py --output-dir /ruta/alternativa

Todos los datos generados son SINTETICOS y se usan solo para pruebas de
infraestructura, contratos y flujo provisional. No son resultados fisicos ni
evidencia de validez cientifica. La generacion es determinista: usa una semilla
fija y no depende de la fecha ni del entorno.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
FIXTURES_DIR = Path(__file__).resolve().parent
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from experimentation.exporter import SUMMARY_COLUMNS, TIMESERIES_COLUMNS  # noqa: E402
from experimentation.runner import expand_experiment_plan  # noqa: E402
from simulation.initial_conditions import central_hot_region  # noqa: E402

MASTER_SEED = 20261215
N_STEPS_SYNTHETIC = 2000  # t = 0 .. 2.0 s con dt = 0.001 s
# Precision acotada para que la serializacion de fixtures sinteticos sea estable
# entre versiones de Python/NumPy y no cambie por diferencias en el ultimo bit.
FIXTURE_FLOAT_PRECISION = 12


def _fmt(value: Any) -> str:
    """Formatea celdas CSV de fixtures (booleanos en minuscula, faltantes vacios)."""
    if value is None:
        return ""
    if isinstance(value, (bool, np.bool_)):
        return "true" if bool(value) else "false"
    if isinstance(value, (int, np.integer)) and not isinstance(value, bool):
        return str(int(value))
    if isinstance(value, (float, np.floating)):
        number = float(value)
        if math.isnan(number):
            return ""
        return format(number, f".{FIXTURE_FLOAT_PRECISION}g")
    return str(value)


def build_sample_fields() -> dict[str, np.ndarray]:
    """Construye los campos, mascaras y series pequenas de prueba."""
    arrays: dict[str, np.ndarray] = {}

    # --- Simulacion (I1): campos y mascaras conocidas -----------------------
    arrays["uniform_field"] = np.full((5, 5, 5), 20.0, dtype=np.float64)
    arrays["uniform_mask"] = np.zeros((5, 5, 5), dtype=bool)
    arrays["hot_region_field"] = central_hot_region(
        (9, 9, 9), 0.001, 20.0, 80.0, (0.003, 0.003, 0.003)
    )
    arrays["hot_region_mask"] = np.zeros((9, 9, 9), dtype=bool)
    arrays["free_mask"] = np.zeros((5, 5, 5), dtype=bool)

    isolated = np.zeros((5, 5, 5), dtype=bool)
    for index in ((0, 0, 0), (2, 2, 2), (4, 4, 4)):
        isolated[index] = True
    arrays["isolated_obstacles_mask"] = isolated

    barrier_mask = np.zeros((5, 5, 5), dtype=bool)
    barrier_mask[2, :, :] = True
    barrier_field = np.full((5, 5, 5), 20.0, dtype=np.float64)
    barrier_field[0:2, :, :] = 80.0
    barrier_field[2, :, :] = 999.0  # valor basura en celdas bloqueadas
    barrier_field[3:5, :, :] = 20.0
    arrays["barrier_mask"] = barrier_mask
    arrays["barrier_field"] = barrier_field

    arrays["reference_field"] = central_hot_region(
        (25, 25, 25), 0.001, 20.0, 80.0, (0.005, 0.005, 0.005)
    )
    arrays["reference_mask"] = np.zeros((25, 25, 25), dtype=bool)

    # Valores esperados de referencia (documentados en fixtures/README.md):
    # reference_field: 125 celdas a 80 C y 15500 a 20 C; media 20.48 C;
    # varianza poblacional 28.5696 K^2; gradiente inicial medio 200 K/m.

    # --- Metricas (I3): matrices pequenas verificables a mano ----------------
    arrays["metrics_uniform_field"] = np.full((3, 3, 3), 20.0, dtype=np.float64)
    arrays["metrics_uniform_mask"] = np.zeros((3, 3, 3), dtype=bool)

    two_level = np.full((3, 3, 3), 20.0, dtype=np.float64)
    two_level[2, :, :] = 80.0
    arrays["metrics_two_level_field"] = two_level
    arrays["metrics_two_level_mask"] = np.zeros((3, 3, 3), dtype=bool)
    # free: 18 celdas a 20 C y 9 a 80 C -> media 40, varianza 800 K^2.
    # 54 pares adyacentes, 9 con salto 60 K -> gradiente medio 10000 K/m (dx=0.001).

    obstacle_mask = np.zeros((3, 3, 3), dtype=bool)
    obstacle_mask[0, 0, 0] = True
    obstacle_mask[2, 2, 2] = True
    obstacle_field = two_level.copy()
    obstacle_field[obstacle_mask] = 1.0e6  # valores basura que deben ignorarse
    arrays["metrics_obstacle_field"] = obstacle_field
    arrays["metrics_obstacle_mask"] = obstacle_mask
    # free: 17 celdas a 20 C y 8 a 80 C -> media 39.2, varianza 783.36 K^2;
    # 48 pares libres, 8 con salto 60 K -> gradiente medio 10000 K/m.

    arrays["homogenization_series_times"] = np.array(
        [0.0, 1.0, 2.0, 3.0, 4.0, 5.0], dtype=np.float64
    )
    arrays["homogenization_series_variances"] = np.array(
        [10.0, 5.0, 2.0, 0.8, 0.3, 0.1], dtype=np.float64
    )
    arrays["homogenization_series_threshold"] = np.array(1.0, dtype=np.float64)
    arrays["homogenization_series_expected_time"] = np.array(3.0, dtype=np.float64)

    arrays["non_homogenization_series_times"] = np.array(
        [0.0, 1.0, 2.0, 3.0, 4.0, 5.0], dtype=np.float64
    )
    arrays["non_homogenization_series_variances"] = np.array(
        [10.0, 8.0, 7.0, 6.0, 5.0, 4.5], dtype=np.float64
    )
    arrays["non_homogenization_series_threshold"] = np.array(1.0, dtype=np.float64)

    arrays["synthetic_moment_times"] = np.array(
        [0.0, 0.5, 1.0, 1.5, 2.0], dtype=np.float64
    )
    arrays["synthetic_moment_values"] = np.array(
        [0.0001, 0.0007, 0.0013, 0.0019, 0.0025], dtype=np.float64
    )
    arrays["synthetic_moment_fit_window"] = np.array([0.0, 2.0], dtype=np.float64)
    arrays["synthetic_moment_expected_diffusivity"] = np.array(
        2.0e-4, dtype=np.float64
    )
    arrays["synthetic_moment_expected_r2"] = np.array(1.0, dtype=np.float64)
    # M2(t) = 0.0001 + 0.0012 * t -> pendiente 0.0012 m^2/s; D_eff = 0.0012/6 = 2e-4 m^2/s.

    return arrays


def _intended_homogenization(distribution: str, density: float, seed: Any) -> bool:
    """Decide de forma determinista que ejecuciones sinteticas se homogenizan."""
    if distribution == "none":
        return True
    if distribution == "ordered":
        return density <= 0.10 + 1e-12
    seeds = [42, 43, 44, 45, 46]
    rank = seeds.index(int(seed)) if seed in seeds else 0
    counts = {0.05: 4, 0.10: 3, 0.20: 2, 0.30: 1}
    n_homogenized = counts.get(round(float(density), 2), 2)
    return rank < n_homogenized


def _generate_synthetic_run(
    config: dict[str, Any], index: int
) -> tuple[dict[str, Any], dict[str, np.ndarray]]:
    """Genera resumen y series temporales sinteticas coherentes para una config."""
    rng = np.random.default_rng(MASTER_SEED + index)
    run_id = str(config["run_id"])
    distribution = str(config["obstacles"]["distribution"])
    density_requested = float(config["obstacles"]["density"])
    seed = config["obstacles"].get("seed")
    if seed is not None:
        seed = int(seed)

    domain = config["domain"]
    grid = [int(v) for v in domain["grid_shape"]]
    domain_size = [float(v) for v in domain["domain_size"]]
    dx = domain_size[0] / grid[0]
    dt = float(config["simulation"]["dt"])
    max_time = float(config["simulation"]["max_time"])
    D = float(config["physics"]["diffusivity"])
    initial = config["initial_conditions"]
    ambient = float(initial["ambient_temperature"])
    hot = float(initial["hot_temperature"])
    region_size = [float(v) for v in initial["hot_region_size"]]
    threshold = float(config["evaluation"]["homogenization_threshold"])

    if density_requested <= 0.0:
        density_actual = 0.0
    else:
        density_actual = round(
            density_requested * (1.0 - float(rng.uniform(0.01, 0.06))), 6
        )

    total_cells = int(np.prod(grid))
    hot_count = 1
    for n, size in zip(grid, region_size):
        hot_count *= max(1, min(n, int(round(size / dx))))
    fraction = hot_count / float(total_cells)
    initial_variance = fraction * (1.0 - fraction) * (hot - ambient) ** 2

    homogenized_intended = _intended_homogenization(
        distribution, density_requested, seed
    )
    if homogenized_intended:
        target_time = float(rng.uniform(0.45, 1.75))
        tau = target_time / (0.5 * math.log(initial_variance / threshold))
    else:
        tau = float(rng.uniform(0.75, 1.45))

    n_steps = int(round(max_time / dt))
    iterations = np.arange(0, n_steps + 1, dtype=np.int64)
    times = iterations.astype(np.float64) * dt
    decay = np.exp(-times / tau)
    variances = initial_variance * decay**2
    n_blocked = int(round(density_actual * total_cells))
    free_cells = total_cells - n_blocked
    mean_temperature = (
        hot_count * hot + (free_cells - hot_count) * ambient
    ) / float(free_cells)
    temperature_mean = np.full_like(times, mean_temperature, dtype=np.float64)
    temperature_min = mean_temperature - (mean_temperature - ambient) * decay
    temperature_max = mean_temperature + (hot - mean_temperature) * decay
    gradient_factor = 200.0 * (1.0 + 0.5 * density_actual)
    thermal_gradient = gradient_factor * decay
    msd_inf = 1.2e-4 * (1.0 - 0.3 * density_actual)
    msd = msd_inf * (1.0 - np.exp(-times / 0.4))

    crossing = np.flatnonzero(variances <= threshold)
    if homogenized_intended:
        if crossing.size == 0:
            raise RuntimeError(
                f"Inconsistencia sintetica: {run_id} deberia homogenizarse."
            )
        homogenization_time: float | None = float(times[int(crossing[0])])
        homogenized = True
    else:
        if crossing.size > 0:
            raise RuntimeError(
                f"Inconsistencia sintetica: {run_id} no deberia homogenizarse."
            )
        homogenization_time = None
        homogenized = False

    if distribution == "none":
        has_effective = True
    elif distribution == "ordered" and density_requested >= 0.20 - 1e-12:
        has_effective = False
    else:
        has_effective = bool(
            rng.random() > (0.15 + 0.55 * density_actual)
        )
    if has_effective:
        if distribution == "none":
            effective = D * float(rng.uniform(0.97, 1.03))
        else:
            effective = (
                D
                * (1.0 - 0.65 * density_actual)
                * float(rng.uniform(0.88, 1.12))
            )
        effective_r2: float | None = float(rng.uniform(0.93, 0.999))
    else:
        effective = None
        effective_r2 = None

    summary = {
        "run_id": run_id,
        "experiment_id": config["experiment_id"],
        "distribution": distribution,
        "density_requested": density_requested,
        "density_actual": density_actual,
        "seed": seed,
        "nx": grid[0],
        "ny": grid[1],
        "nz": grid[2],
        "dx": dx,
        "dt": dt,
        "diffusivity": D,
        "final_time": float(times[-1]),
        "homogenization_threshold": threshold,
        "homogenized": homogenized,
        "homogenization_time": homogenization_time,
        "effective_diffusivity": None if effective is None else float(effective),
        "effective_diffusivity_r2": effective_r2,
        "initial_variance": float(variances[0]),
        "final_variance": float(variances[-1]),
        "final_gradient": float(thermal_gradient[-1]),
        "status": "completed",
    }
    series = {
        "iterations": iterations,
        "times": times,
        "temperature_mean": temperature_mean,
        "temperature_min": temperature_min,
        "temperature_max": temperature_max,
        "temperature_variance": variances,
        "thermal_gradient": thermal_gradient,
        "mean_squared_displacement": msd,
    }
    return summary, series


def generate_all(output_dir: Path | str | None = None) -> Path:
    """Genera todos los fixtures en ``output_dir`` (por defecto ``fixtures/``)."""
    out = Path(output_dir) if output_dir is not None else FIXTURES_DIR
    out.mkdir(parents=True, exist_ok=True)

    # 1) Campos, mascaras y series pequenas.
    arrays = build_sample_fields()
    np.savez_compressed(out / "sample_fields.npz", **arrays)

    # 2) Configuraciones de las 45 ejecuciones sinteticas.
    plan = json.loads(
        (ROOT / "configs" / "experiment_plan.json").read_text(encoding="utf-8")
    )
    configs = expand_experiment_plan(plan)
    if len(configs) != 45:
        raise RuntimeError(
            f"El plan maestro debe expandirse a 45 configuraciones; se obtuvo {len(configs)}."
        )
    (out / "sample_configurations.json").write_text(
        json.dumps(configs, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    # 3) Resumen y series temporales sinteticas coherentes entre si.
    summary_rows: list[dict[str, Any]] = []
    timeseries_path = out / "sample_timeseries.csv"
    with timeseries_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(TIMESERIES_COLUMNS)
        for index, config in enumerate(configs):
            summary, series = _generate_synthetic_run(config, index)
            summary_rows.append(summary)
            run_id = summary["run_id"]
            for position in range(len(series["times"])):
                writer.writerow(
                    [
                        _fmt(run_id),
                        _fmt(int(series["iterations"][position])),
                        _fmt(float(series["times"][position])),
                        _fmt(float(series["temperature_mean"][position])),
                        _fmt(float(series["temperature_min"][position])),
                        _fmt(float(series["temperature_max"][position])),
                        _fmt(float(series["temperature_variance"][position])),
                        _fmt(float(series["thermal_gradient"][position])),
                        _fmt(float(series["mean_squared_displacement"][position])),
                    ]
                )

    summary_path = out / "sample_summary.csv"
    with summary_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(SUMMARY_COLUMNS)
        for row in summary_rows:
            writer.writerow([_fmt(row.get(column)) for column in SUMMARY_COLUMNS])

    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Genera fixtures sinteticos reproducibles para heat-diffusion."
    )
    parser.add_argument(
        "--output-dir",
        default=str(FIXTURES_DIR),
        help="Directorio de salida (por defecto: carpeta fixtures/).",
    )
    args = parser.parse_args(argv)
    out = generate_all(Path(args.output_dir))
    print(
        "Fixtures SINTETICOS generados en "
        f"{out}. No son resultados fisicos ni evidencia cientifica."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
