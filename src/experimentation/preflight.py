"""Preflight de preparacion experimental (I4 V0.4).

Verifica el estado real de I1, I2, I3 e I5, la configuracion del plan oficial,
la geometria/inicializacion de las mascaras, las condiciones numericas sobre
una simulacion real de humo y la integridad de archivos exportados. Reutiliza
las funciones existentes de los modulos cientificos; no introduce formulas
nuevas ni tolerancias arbitrarias.

Estados de comprobacion:
- PASS: superada.
- WARNING: observacion que no impide la ejecucion.
- FAIL: incumplimiento que requiere correccion.
- NOT_CHECKED: no pudo realizarse (por ejemplo, funcion cientifica pendiente).
"""

from __future__ import annotations

import copy
import json
import math
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import zipfile
from collections import deque
from collections.abc import Mapping
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
CONFIGS_DIR = ROOT / "configs"
FIXTURES_DIR = ROOT / "fixtures"
CONTRACTS_DIR = ROOT / "contracts"

PASS = "PASS"
WARNING = "WARNING"
FAIL = "FAIL"
NOT_CHECKED = "NOT_CHECKED"
STATUSES = (PASS, WARNING, FAIL, NOT_CHECKED)


class _ReportBuilder:
    def __init__(self, mode: str) -> None:
        self.mode = mode
        self.checks: list[dict[str, Any]] = []

    def add(
        self,
        check_id: str,
        category: str,
        description: str,
        status: str,
        evidence: Any,
        responsible: str,
        *,
        critical: bool = True,
    ) -> None:
        if status not in STATUSES:
            raise ValueError(f"Estado de preflight no valido: {status!r}")
        if not isinstance(evidence, str):
            evidence = json.dumps(evidence, ensure_ascii=False, default=str)
        self.checks.append(
            {
                "id": check_id,
                "category": category,
                "description": description,
                "status": status,
                "evidence": evidence,
                "responsible": responsible,
                "critical": bool(critical),
            }
        )

    def run_check(
        self,
        check_id: str,
        category: str,
        description: str,
        responsible: str,
        func,
        *,
        critical: bool = True,
    ) -> Any:
        try:
            return func()
        except NotImplementedError as exc:
            self.add(
                check_id,
                category,
                description,
                FAIL,
                f"NotImplementedError: {exc}",
                responsible,
                critical=critical,
            )
            return None
        except Exception as exc:  # noqa: BLE001 - se registra como evidencia
            self.add(
                check_id,
                category,
                description,
                FAIL,
                f"{type(exc).__name__}: {exc}",
                responsible,
                critical=critical,
            )
            return None


def _load_json(path: Path) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _resolve_input(value: Any, default_path: Path | None = None) -> Any:
    if value is None:
        if default_path is None:
            return None
        return _load_json(default_path)
    if isinstance(value, (str, Path)):
        return _load_json(Path(value))
    return copy.deepcopy(value)


def _resolve_dependencies_for_preflight(
    dependencies: Any,
    *,
    use_mocks: bool,
) -> tuple[Any, dict[str, Any]]:
    from .dependencies import ExperimentDependencies, resolve_dependencies

    if dependencies is not None:
        resolved = resolve_dependencies(dependencies)
        return resolved, resolved.describe()
    if use_mocks:
        if str(FIXTURES_DIR) not in sys.path:
            sys.path.insert(0, str(FIXTURES_DIR))
        from mock_metrics import MockMetricsTracker
        from mock_simulator import MockHeatSimulator
        from mock_validation import mock_validate_config

        resolved = resolve_dependencies(
            ExperimentDependencies(
                simulator_cls=MockHeatSimulator,
                tracker_cls=MockMetricsTracker,
                validate_fn=mock_validate_config,
            )
        )
        return resolved, resolved.describe()
    resolved = resolve_dependencies(None)
    return resolved, resolved.describe()


def _code_version() -> dict[str, Any]:
    info: dict[str, Any] = {
        "source": "git",
        "commit": None,
        "short_commit": None,
        "dirty": None,
        "changed_files_count": None,
    }
    try:
        commit = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        if commit.returncode == 0:
            info["commit"] = commit.stdout.strip()
            info["short_commit"] = info["commit"][:12]
        status = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        if status.returncode == 0:
            lines = [line for line in status.stdout.splitlines() if line.strip()]
            info["dirty"] = bool(lines)
            info["changed_files_count"] = len(lines)
    except Exception as exc:  # noqa: BLE001
        info["source"] = "unavailable"
        info["error"] = f"{type(exc).__name__}: {exc}"
    return info


def _load_fixture_fields() -> dict[str, np.ndarray]:
    with np.load(FIXTURES_DIR / "sample_fields.npz") as data:
        return {key: data[key].copy() for key in data.files}


def _count_free_components(mask: np.ndarray) -> int:
    free = ~np.asarray(mask, dtype=bool)
    if not np.any(free):
        return 0
    nx, ny, nz = free.shape
    visited = np.zeros(free.shape, dtype=bool)
    components = 0
    for start in np.argwhere(free):
        sx, sy, sz = int(start[0]), int(start[1]), int(start[2])
        if visited[sx, sy, sz]:
            continue
        components += 1
        visited[sx, sy, sz] = True
        queue: deque[tuple[int, int, int]] = deque([(sx, sy, sz)])
        while queue:
            i, j, k = queue.popleft()
            for ni, nj, nk in (
                (i - 1, j, k),
                (i + 1, j, k),
                (i, j - 1, k),
                (i, j + 1, k),
                (i, j, k - 1),
                (i, j, k + 1),
            ):
                if (
                    0 <= ni < nx
                    and 0 <= nj < ny
                    and 0 <= nk < nz
                    and free[ni, nj, nk]
                    and not visited[ni, nj, nk]
                ):
                    visited[ni, nj, nk] = True
                    queue.append((ni, nj, nk))
    return components


def _build_smoke_config() -> dict[str, Any]:
    from .configuration import get_default_config, set_resolution

    config = set_resolution(get_default_config("baseline"), 5, 6, 7, dx=0.001)
    config["run_id"] = "preflight_smoke"
    config["experiment_id"] = "preflight"
    config["domain"]["domain_size"] = [0.005, 0.006, 0.007]
    config["simulation"]["max_time"] = 0.003
    config["initial_conditions"]["hot_region_size"] = [0.002, 0.002, 0.002]
    config["obstacles"] = {
        "distribution": "random",
        "density": 0.10,
        "seed": 42,
        "protect_hot_region": True,
    }
    config["evaluation"]["metric_interval_steps"] = 2
    config["evaluation"]["snapshot_interval_steps"] = 2
    config["evaluation"]["effective_diffusivity_fit_window"] = None
    return config


def _check_i1(builder: _ReportBuilder) -> None:
    category = "dependencias_cientificas"

    # Simulador real
    def check_simulator() -> bool:
        from simulation import HeatSimulator, central_hot_region, update_temperature

        fixture = _load_fixture_fields()
        field = central_hot_region(
            (25, 25, 25), 0.001, 20.0, 80.0, (0.005, 0.005, 0.005)
        )
        np.testing.assert_array_equal(field, fixture["reference_field"])
        smoke_field = central_hot_region(
            (5, 6, 7), 0.001, 20.0, 80.0, (0.002, 0.002, 0.002)
        )
        mask = np.zeros_like(smoke_field, dtype=bool)
        mask[0, 0, 0] = True
        updated = update_temperature(smoke_field, mask, 0.11625)
        assert updated.shape == smoke_field.shape
        assert updated[0, 0, 0] == smoke_field[0, 0, 0]
        sim = HeatSimulator(smoke_field, mask, 0.001, 0.001, 0.00011625)
        sim.step(1)
        assert sim.get_time() == 0.001
        assert np.all(np.isfinite(sim.get_temperature()))
        builder.add(
            "dep.i1.simulator",
            category,
            "I1: simulador y actualizacion funcionales (sin obstaculos y con obstaculos)",
            PASS,
            "central_hot_region coincide con fixture reference_field; update_temperature conserva celda bloqueada; HeatSimulator.step avanza tiempo y mantiene valores finitos.",
            "I1",
        )
        return True

    try:
        check_simulator()
    except Exception as exc:  # noqa: BLE001
        builder.add(
            "dep.i1.simulator",
            category,
            "I1: simulador y actualizacion funcionales",
            FAIL,
            f"{type(exc).__name__}: {exc}",
            "I1",
        )

    def check_obstacles() -> None:
        from simulation import generate_obstacles

        shape = (6, 7, 8)
        protected = np.zeros(shape, dtype=bool)
        protected[2, 2, 2] = True
        for distribution in ("random", "ordered", "grouped"):
            a = generate_obstacles(
                shape, 0.20, distribution, seed=42, protected_region=protected
            )
            b = generate_obstacles(
                shape, 0.20, distribution, seed=42, protected_region=protected
            )
            assert a.shape == shape and a.dtype == np.bool_
            np.testing.assert_array_equal(a, b)
            assert not a[protected].any()
        c = generate_obstacles(shape, 0.20, "ordered", seed=None)
        d = generate_obstacles(shape, 0.20, "ordered", seed=42)
        np.testing.assert_array_equal(c, d)
        builder.add(
            "dep.i1.obstacles",
            category,
            "I1: generadores de obstaculos reproducibles y proteccion de region",
            PASS,
            "random/grouped reproducen con semilla 42; ordered es determinista e ignora semilla; protected_region permanece libre.",
            "I1",
        )

    try:
        check_obstacles()
    except Exception as exc:  # noqa: BLE001
        builder.add(
            "dep.i1.obstacles",
            category,
            "I1: generadores de obstaculos reproducibles",
            FAIL,
            f"{type(exc).__name__}: {exc}",
            "I1",
        )


def _check_i2(builder: _ReportBuilder) -> None:
    category = "dependencias_cientificas"
    fixtures = _load_fixture_fields()

    def check_validate_config() -> None:
        from validation import validate_config

        input_example = _load_json(CONTRACTS_DIR / "input_example.json")
        stable = _load_json(CONFIGS_DIR / "validation.json")["configs"]["stable"]
        unstable = _load_json(CONFIGS_DIR / "validation.json")["configs"]["unstable"]
        noncubic = copy.deepcopy(input_example)
        noncubic["domain"]["grid_shape"] = [25, 25, 20]
        assert validate_config(input_example)["valid"] is True
        assert validate_config(stable)["valid"] is True
        assert validate_config(unstable)["valid"] is False
        assert validate_config(noncubic)["valid"] is False
        builder.add(
            "dep.i2.validate_config",
            category,
            "I2: validate_config acepta validas y rechaza inestables/no cubicas",
            PASS,
            "input_example y stable validos; unstable (r=0.2325>1/6) y celdas no cubicas rechazados sin excepciones.",
            "I2",
        )

    try:
        check_validate_config()
    except Exception as exc:  # noqa: BLE001
        builder.add(
            "dep.i2.validate_config",
            category,
            "I2: validate_config funcional",
            FAIL,
            f"{type(exc).__name__}: {exc}",
            "I2",
        )

    def check_analytical() -> None:
        from validation import analytical_solution

        result = analytical_solution(
            (8, 8, 8),
            (0.008, 0.008, 0.008),
            0.00011625,
            [0.0, 0.01],
            [(1, 0, 0)],
            [10.0],
            20.0,
        )
        assert result.shape == (2, 8, 8, 8)
        assert result.dtype == np.float64
        assert np.all(np.isfinite(result))
        builder.add(
            "dep.i2.analytical_solution",
            category,
            "I2: solucion analitica de modos coseno disponible y funcional",
            PASS,
            "analytical_solution retorna forma (2,8,8,8) float64 finita.",
            "I2",
        )

    try:
        check_analytical()
    except NotImplementedError as exc:
        builder.add(
            "dep.i2.analytical_solution",
            category,
            "I2: solucion analitica de modos coseno disponible y funcional",
            FAIL,
            f"NotImplementedError: {exc}",
            "I2",
        )
    except Exception as exc:  # noqa: BLE001
        builder.add(
            "dep.i2.analytical_solution",
            category,
            "I2: solucion analitica de modos coseno disponible y funcional",
            FAIL,
            f"{type(exc).__name__}: {exc}",
            "I2",
        )

    def check_rmse() -> None:
        from validation import calculate_rmse

        value = calculate_rmse(
            fixtures["metrics_uniform_field"], fixtures["metrics_uniform_field"]
        )
        assert math.isclose(float(value), 0.0, abs_tol=1e-12)
        builder.add(
            "dep.i2.calculate_rmse",
            category,
            "I2: calculate_rmse funcional sobre celdas libres",
            PASS,
            "calculate_rmse(campo uniforme, si mismo) = 0.0.",
            "I2",
        )

    try:
        check_rmse()
    except NotImplementedError as exc:
        builder.add(
            "dep.i2.calculate_rmse",
            category,
            "I2: calculate_rmse funcional sobre celdas libres",
            FAIL,
            f"NotImplementedError: {exc}",
            "I2",
        )
    except Exception as exc:  # noqa: BLE001
        builder.add(
            "dep.i2.calculate_rmse",
            category,
            "I2: calculate_rmse funcional sobre celdas libres",
            FAIL,
            f"{type(exc).__name__}: {exc}",
            "I2",
        )

    def check_energy() -> None:
        from validation import check_energy_conservation

        result = check_energy_conservation(
            fixtures["hot_region_field"], fixtures["hot_region_field"]
        )
        assert result["passed"] is True
        builder.add(
            "dep.i2.check_energy_conservation",
            category,
            "I2: conservacion de energia disponible y funcional",
            PASS,
            f"check_energy_conservation(campo, mismo campo)={result.get('passed')}.",
            "I2",
        )

    try:
        check_energy()
    except NotImplementedError as exc:
        builder.add(
            "dep.i2.check_energy_conservation",
            category,
            "I2: conservacion de energia disponible y funcional",
            FAIL,
            f"NotImplementedError: {exc}",
            "I2",
        )
    except Exception as exc:  # noqa: BLE001
        builder.add(
            "dep.i2.check_energy_conservation",
            category,
            "I2: conservacion de energia disponible y funcional",
            FAIL,
            f"{type(exc).__name__}: {exc}",
            "I2",
        )

    def check_bounds() -> None:
        from validation import check_temperature_bounds

        field = fixtures["hot_region_field"]
        result = check_temperature_bounds(field, 20.0, 80.0)
        assert result["passed"] is True
        builder.add(
            "dep.i2.check_temperature_bounds",
            category,
            "I2: limites termicos disponibles y funcionales",
            PASS,
            f"check_temperature_bounds(campo,20,80)={result.get('passed')}.",
            "I2",
        )

    try:
        check_bounds()
    except NotImplementedError as exc:
        builder.add(
            "dep.i2.check_temperature_bounds",
            category,
            "I2: limites termicos disponibles y funcionales",
            FAIL,
            f"NotImplementedError: {exc}",
            "I2",
        )
    except Exception as exc:  # noqa: BLE001
        builder.add(
            "dep.i2.check_temperature_bounds",
            category,
            "I2: limites termicos disponibles y funcionales",
            FAIL,
            f"{type(exc).__name__}: {exc}",
            "I2",
        )

    def check_insulation() -> None:
        from validation import check_obstacle_insulation

        result = check_obstacle_insulation(
            fixtures["barrier_field"],
            fixtures["barrier_field"],
            fixtures["barrier_mask"],
        )
        assert result["passed"] is True
        builder.add(
            "dep.i2.check_obstacle_insulation",
            category,
            "I2: aislamiento de obstaculos disponible y funcional",
            PASS,
            f"check_obstacle_insulation(barrier,barrier)={result.get('passed')}.",
            "I2",
        )

    try:
        check_insulation()
    except NotImplementedError as exc:
        builder.add(
            "dep.i2.check_obstacle_insulation",
            category,
            "I2: aislamiento de obstaculos disponible y funcional",
            FAIL,
            f"NotImplementedError: {exc}",
            "I2",
        )
    except Exception as exc:  # noqa: BLE001
        builder.add(
            "dep.i2.check_obstacle_insulation",
            category,
            "I2: aislamiento de obstaculos disponible y funcional",
            FAIL,
            f"{type(exc).__name__}: {exc}",
            "I2",
        )

    def check_convergence() -> None:
        from validation import run_convergence_study
        from .configuration import get_default_config, update_config

        # Mismo dominio fisico (0.01^3 m) con refinamiento dx/dt y caja
        # caliente alineada/centrada: 5^3 (dx=0.002), 10^3 (0.001), 20^3 (0.0005).
        base = get_default_config("baseline")
        configs = []
        for n, dt in ((5, 0.002), (10, 0.0005), (20, 0.000125)):
            cfg = update_config(
                base,
                {
                    "run_id": f"preflight_convergence_{n}",
                    "domain": {
                        "domain_size": [0.01, 0.01, 0.01],
                        "grid_shape": [n, n, n],
                    },
                    "simulation.dt": dt,
                    "simulation.max_time": 0.01,
                    "initial_conditions.hot_region_size": [0.002, 0.002, 0.002],
                    "evaluation.snapshot_interval_steps": None,
                },
            )
            configs.append(cfg)
        result = run_convergence_study(configs, times=[0.01])
        assert isinstance(result, dict) and result
        resolutions = result.get("resolutions")
        orders = result.get("observed_orders")
        assert isinstance(resolutions, list) and len(resolutions) == 3
        rmse_values = [float(row["rmse"]) for row in resolutions]
        assert all(math.isfinite(value) and value > 0.0 for value in rmse_values)
        assert rmse_values[0] > rmse_values[1] > rmse_values[2]
        assert isinstance(orders, list) and len(orders) == 2
        assert all(
            order is not None
            and math.isfinite(float(order))
            and float(order) > 0.0
            for order in orders
        )
        evidence_extra = ""
        summary_path = ROOT / "results" / "validation" / "summary.json"
        if summary_path.is_file():
            validation_summary = _load_json(summary_path)
            if not validation_summary.get("passed", False):
                raise AssertionError(
                    "results/validation/summary.json no acredita validacion superada."
                )
            evidence_extra = "; results/validation/summary.json passed=True"
        builder.add(
            "dep.i2.run_convergence_study",
            category,
            "I2: estudio de convergencia disponible y funcional",
            PASS,
            f"run_convergence_study (dominio comun 0.01 m; mallas 5^3/10^3/20^3): rmse={rmse_values}; ordenes={orders}{evidence_extra}.",
            "I2",
        )

    try:
        check_convergence()
    except NotImplementedError as exc:
        builder.add(
            "dep.i2.run_convergence_study",
            category,
            "I2: estudio de convergencia disponible y funcional",
            FAIL,
            f"NotImplementedError: {exc}",
            "I2",
        )
    except Exception as exc:  # noqa: BLE001
        builder.add(
            "dep.i2.run_convergence_study",
            category,
            "I2: estudio de convergencia disponible y funcional",
            FAIL,
            f"{type(exc).__name__}: {exc}",
            "I2",
        )


def _check_i3(builder: _ReportBuilder) -> None:
    category = "dependencias_cientificas"

    def check_metrics() -> None:
        from metrics import (
            effective_diffusivity,
            homogenization_time,
            mean_squared_displacement,
            mean_temperature,
            mean_thermal_gradient,
            temperature_variance,
        )

        fields = _load_fixture_fields()
        close = lambda a, b: math.isclose(float(a), float(b), rel_tol=1e-9, abs_tol=1e-9)
        assert close(
            mean_temperature(
                fields["metrics_uniform_field"], fields["metrics_uniform_mask"]
            ),
            20.0,
        )
        assert close(
            temperature_variance(
                fields["metrics_uniform_field"], fields["metrics_uniform_mask"]
            ),
            0.0,
        )
        assert close(
            mean_thermal_gradient(
                fields["metrics_uniform_field"], fields["metrics_uniform_mask"], 0.001
            ),
            0.0,
        )
        assert close(
            mean_squared_displacement(
                fields["metrics_uniform_field"],
                fields["metrics_uniform_mask"],
                0.001,
                20.0,
                (0.0015, 0.0015, 0.0015),
            ),
            0.0,
        )
        two = fields["metrics_two_level_field"]
        two_mask = fields["metrics_two_level_mask"]
        assert close(mean_temperature(two, two_mask), 40.0)
        assert close(temperature_variance(two, two_mask), 800.0)
        assert close(mean_thermal_gradient(two, two_mask, 0.001), 10000.0)
        obst = fields["metrics_obstacle_field"]
        obst_mask = fields["metrics_obstacle_mask"]
        assert close(mean_temperature(obst, obst_mask), 39.2)
        assert close(temperature_variance(obst, obst_mask), 783.36)
        assert close(mean_thermal_gradient(obst, obst_mask, 0.001), 10000.0)
        t = fields["homogenization_series_times"]
        v = fields["homogenization_series_variances"]
        assert close(homogenization_time(t, v, 1.0), 3.0)
        assert (
            homogenization_time(
                fields["non_homogenization_series_times"],
                fields["non_homogenization_series_variances"],
                1.0,
            )
            is None
        )
        fit = effective_diffusivity(
            fields["synthetic_moment_times"],
            fields["synthetic_moment_values"],
            (0.0, 2.0),
        )
        assert fit is not None
        assert close(fit["effective_diffusivity"], 2e-4)
        assert close(fit["r2"], 1.0)
        assert effective_diffusivity(
            fields["synthetic_moment_times"],
            fields["synthetic_moment_values"],
            None,
        ) is None
        builder.add(
            "dep.i3.metrics",
            category,
            "I3: metricas espaciales, temporal, homogenizacion y difusividad efectiva verificadas",
            PASS,
            "Valores de fixtures verificados (uniforme 20/0/0; dos niveles 40/800/10000; obstaculos 39.2/783.36/10000; t_hom=3.0; D_eff=2e-4, R2=1; ventana null -> None).",
            "I3",
        )

    try:
        check_metrics()
    except Exception as exc:  # noqa: BLE001
        builder.add(
            "dep.i3.metrics",
            category,
            "I3: metricas implementadas y verificadas",
            FAIL,
            f"{type(exc).__name__}: {exc}",
            "I3",
        )


def _check_i5(builder: _ReportBuilder) -> None:
    category = "dependencias_cientificas"

    def check_analysis() -> None:
        from analysis import (
            calculate_statistics,
            generate_comparison_tables,
            load_results,
        )

        loaded = load_results(FIXTURES_DIR)
        assert loaded["summary"].shape[0] == 45
        assert not loaded["timeseries"].empty
        stats = calculate_statistics(loaded["summary"])
        assert not stats.empty
        tables = generate_comparison_tables(loaded["summary"])
        assert isinstance(tables, dict) and tables
        builder.add(
            "dep.i5.analysis",
            category,
            "I5: carga de resultados, estadisticas y tablas compatibles",
            PASS,
            "load_results(fixtures): summary 45 filas; calculate_statistics y generate_comparison_tables funcionales.",
            "I5",
        )

    try:
        check_analysis()
    except Exception as exc:  # noqa: BLE001
        builder.add(
            "dep.i5.analysis",
            category,
            "I5: carga y analisis compatibles",
            FAIL,
            f"{type(exc).__name__}: {exc}",
            "I5",
        )


def _check_plan(builder: _ReportBuilder, plan: Any) -> list[dict[str, Any]]:
    category = "configuracion_experimental"
    configs: list[dict[str, Any]] = []
    try:
        from .configuration import expand_experiment_plan

        if not isinstance(plan, Mapping) or "base" not in plan or "design" not in plan:
            raise ValueError(
                "El preflight oficial requiere un plan maestro con 'base' y 'design'."
            )
        configs = expand_experiment_plan(plan)
        if len(configs) != 45:
            builder.add(
                "plan.expansion_45",
                category,
                "Plan oficial expande exactamente 45 configuraciones y 13 escenarios",
                FAIL,
                f"expand_experiment_plan genero {len(configs)} configuraciones (se esperaban 45).",
                "I4",
            )
        else:
            scenarios = {
                (config["obstacles"]["distribution"], config["obstacles"]["density"])
                for config in configs
            }
            counts = {
                distribution: sum(
                    1
                    for config in configs
                    if config["obstacles"]["distribution"] == distribution
                )
                for distribution in ("none", "random", "ordered", "grouped")
            }
            ok = len(scenarios) == 13 and counts == {
                "none": 1,
                "random": 20,
                "ordered": 4,
                "grouped": 20,
            }
            builder.add(
                "plan.expansion_45",
                category,
                "Plan oficial expande exactamente 45 configuraciones y 13 escenarios",
                PASS if ok else FAIL,
                f"configuraciones={len(configs)}; escenarios={len(scenarios)}; conteos={counts}.",
                "I4",
            )
    except Exception as exc:  # noqa: BLE001
        builder.add(
            "plan.expansion_45",
            category,
            "Plan oficial expande exactamente 45 configuraciones y 13 escenarios",
            FAIL,
            f"{type(exc).__name__}: {exc}",
            "I4",
        )
        return configs

    # Identificadores y semillas
    try:
        from .configuration import expand_experiment_plan

        repeated = expand_experiment_plan(plan)
        run_ids = [config["run_id"] for config in configs]
        unique_ok = len(set(run_ids)) == len(run_ids) == 45
        reproducible = configs == repeated
        stochastic = [
            config
            for config in configs
            if config["obstacles"]["distribution"] in ("random", "grouped")
        ]
        seeds_ok = sorted(
            {config["obstacles"]["seed"] for config in stochastic}
        ) == [42, 43, 44, 45, 46]
        ordered = [
            config
            for config in configs
            if config["obstacles"]["distribution"] == "ordered"
        ]
        ordered_ok = all(
            config["obstacles"]["seed"] is None and "_seed" not in config["run_id"]
            for config in ordered
        )
        status = PASS if (unique_ok and reproducible and seeds_ok and ordered_ok) else FAIL
        builder.add(
            "plan.ids_seeds",
            category,
            "Identificadores unicos, expansion reproducible y semillas 42-46",
            status,
            f"run_id unicos={len(set(run_ids))}/{len(run_ids)}; expansion repetible={reproducible}; semillas estocasticas={seeds_ok}; ordered determinista={ordered_ok}.",
            "I4",
        )
    except Exception as exc:  # noqa: BLE001
        builder.add(
            "plan.ids_seeds",
            category,
            "Identificadores unicos, expansion reproducible y semillas 42-46",
            FAIL,
            f"{type(exc).__name__}: {exc}",
            "I4",
        )

    # Consistencia fisica y de condiciones
    try:
        keys = ("domain", "physics", "simulation", "initial_conditions", "evaluation")
        base_values = {key: configs[0][key] for key in keys}
        consistent = all(
            all(config[key] == base_values[key] for key in keys) for config in configs
        )
        boundary_ok = all(
            config["physics"]["boundary_condition"] == "adiabatic"
            for config in configs
        )
        initial_ok = all(
            config["initial_conditions"]["type"] == "central_hot_region"
            and config["initial_conditions"]["hot_temperature"] == 80.0
            and config["initial_conditions"]["ambient_temperature"] == 20.0
            for config in configs
        )
        status = PASS if (consistent and boundary_ok and initial_ok) else FAIL
        builder.add(
            "plan.physical_consistency",
            category,
            "Parametros fisicos, condiciones iniciales y frontera adiabatica consistentes",
            status,
            f"secciones comunes iguales en 45 configuraciones={consistent}; adiabatic={boundary_ok}; central_hot_region 20/80 C={initial_ok}.",
            "I4/I2",
        )
    except Exception as exc:  # noqa: BLE001
        builder.add(
            "plan.physical_consistency",
            category,
            "Parametros fisicos, condiciones iniciales y frontera adiabatica consistentes",
            FAIL,
            f"{type(exc).__name__}: {exc}",
            "I4/I2",
        )

    # Estabilidad mediante I2
    try:
        from validation import validate_config

        results = [validate_config(config) for config in configs]
        invalid_details = {
            config["run_id"]: result.get("errors", [])
            for config, result in zip(configs, results)
            if not result.get("valid", False)
        }
        r_values = [
            result.get("derived_parameters", {}).get("r")
            for result in results
        ]
        r_ok = all(
            value is not None and value <= 1.0 / 6.0 + 1e-12 for value in r_values
        )
        status = PASS if (not invalid_details and r_ok) else FAIL
        builder.add(
            "plan.stability",
            category,
            "Cumplimiento de estabilidad numerica r = D*dt/dx^2 <= 1/6 via I2",
            status,
            f"valid_config en {len(configs) - len(invalid_details)}/{len(configs)}={not invalid_details}; r={sorted(set(r_values))}; invalidas={invalid_details}.",
            "I2/I4",
        )
    except Exception as exc:  # noqa: BLE001
        builder.add(
            "plan.stability",
            category,
            "Cumplimiento de estabilidad numerica via I2",
            FAIL,
            f"{type(exc).__name__}: {exc}",
            "I2/I4",
        )

    # Geometria fisica/resolucion/dx
    try:
        coherent = True
        details = []
        for config in configs:
            grid = config["domain"]["grid_shape"]
            size = config["domain"]["domain_size"]
            dx_axes = [s / n for s, n in zip(size, grid)]
            dx0 = dx_axes[0]
            if not all(
                math.isclose(value, dx0, rel_tol=1e-9, abs_tol=1e-12)
                for value in dx_axes
            ):
                coherent = False
                break
            if not all(
                math.isclose(size[i], grid[i] * dx0, rel_tol=1e-12, abs_tol=1e-15)
                for i in range(3)
            ):
                coherent = False
                break
            details.append((tuple(grid), tuple(size), dx0))
        unique_details = sorted(set(details))
        status = PASS if coherent and len(unique_details) == 1 else FAIL
        builder.add(
            "plan.geometry_coherent",
            category,
            "Coherencia domain_size / grid_shape / dx con celdas cubicas",
            status,
            f"geometrias unicas={unique_details[:3]}; coherente={coherent}.",
            "I4/I2",
        )
    except Exception as exc:  # noqa: BLE001
        builder.add(
            "plan.geometry_coherent",
            category,
            "Coherencia domain_size / grid_shape / dx",
            FAIL,
            f"{type(exc).__name__}: {exc}",
            "I4/I2",
        )

    # Metodologia de evaluacion
    try:
        evaluation = configs[0]["evaluation"]
        simulation = configs[0]["simulation"]
        expected_ok = (
            evaluation.get("homogenization_threshold") == 0.01
            and evaluation.get("temperature_range_threshold") == 0.5
            and evaluation.get("metric_interval_steps") == 1
            and evaluation.get("snapshot_interval_steps") == 50
            and evaluation.get("effective_diffusivity_fit_window") is None
            and simulation.get("max_time") == 2.0
            and simulation.get("dt") == 0.001
            and simulation.get("stop_on_homogenization") is False
        )
        builder.add(
            "plan.evaluation_methodology",
            category,
            "Umbrales, horizonte, intervalos y metodologia de metricas coherentes con el contrato",
            PASS if expected_ok else FAIL,
            f"max_time={simulation.get('max_time')}; dt={simulation.get('dt')}; homogenization_threshold={evaluation.get('homogenization_threshold')}; metric_interval={evaluation.get('metric_interval_steps')}; snapshot_interval={evaluation.get('snapshot_interval_steps')}; fit_window={evaluation.get('effective_diffusivity_fit_window')}.",
            "I3/I4",
        )
        builder.add(
            "plan.fit_window",
            category,
            "Ventana de ajuste de difusividad efectiva definida o explicitamente null",
            WARNING,
            "effective_diffusivity_fit_window es null en el plan oficial: no se estima D_eff (permitido por metrics_spec; no invalida la ejecucion).",
            "I3/I4",
            critical=False,
        )
    except Exception as exc:  # noqa: BLE001
        builder.add(
            "plan.evaluation_methodology",
            category,
            "Umbrales, horizonte y metodologia de metricas",
            FAIL,
            f"{type(exc).__name__}: {exc}",
            "I3/I4",
        )

    # Densidades/distribuciones/repeticiones
    try:
        by_distribution: dict[str, list[dict[str, Any]]] = {}
        for config in configs:
            by_distribution.setdefault(
                config["obstacles"]["distribution"], []
            ).append(config)
        densities = {0.05, 0.10, 0.20, 0.30}
        design_ok = len(by_distribution.get("random", [])) == 20
        design_ok = design_ok and len(by_distribution.get("grouped", [])) == 20
        design_ok = design_ok and len(by_distribution.get("ordered", [])) == 4
        design_ok = design_ok and len(by_distribution.get("none", [])) == 1
        for distribution, expected_reps in (
            ("random", 5),
            ("ordered", 1),
            ("grouped", 5),
        ):
            group = by_distribution.get(distribution, [])
            for density in densities:
                subset = [
                    config
                    for config in group
                    if math.isclose(
                        config["obstacles"]["density"], density, rel_tol=1e-12
                    )
                ]
                design_ok = design_ok and len(subset) == expected_reps
        builder.add(
            "plan.design_density_distribution",
            category,
            "Densidades y distribuciones de obstaculos acordes al plan experimental",
            PASS if design_ok else FAIL,
            f"conteos por distribucion={ {k: len(v) for k, v in by_distribution.items()} }; densidades={sorted(densities)}.",
            "I4",
        )
    except Exception as exc:  # noqa: BLE001
        builder.add(
            "plan.design_density_distribution",
            category,
            "Densidades y distribuciones de obstaculos",
            FAIL,
            f"{type(exc).__name__}: {exc}",
            "I4",
        )

    return configs


def _check_geometry(builder: _ReportBuilder, configs: list[dict[str, Any]]) -> None:
    category = "geometria_inicializacion"
    if not configs:
        builder.add(
            "geom.field_mask",
            category,
            "Correspondencia campo/mascara y proteccion de region caliente",
            NOT_CHECKED,
            "No hay configuraciones expandidas para verificar (plan invalido).",
            "I1/I4",
        )
        return
    try:
        from simulation import HeatSimulator

        shape_ok = True
        hot_ok = True
        density_ok = True
        reproducible_ok = True
        excess_values: list[float] = []
        connectivity: dict[str, int] = {}
        density_evidence: list[str] = []
        for config in configs:
            run_id = config["run_id"]
            sim = HeatSimulator.from_config(config)
            T0 = sim.get_temperature()
            mask = sim.get_obstacles()
            if T0.shape != mask.shape or T0.ndim != 3 or mask.dtype != np.bool_:
                shape_ok = False
            initial = config["initial_conditions"]
            hot = float(initial["hot_temperature"])
            ambient = float(initial["ambient_temperature"])
            dx = config["domain"]["domain_size"][0] / config["domain"]["grid_shape"][0]
            region = initial["hot_region_size"]
            expected_hot_count = 1
            for n, size in zip(config["domain"]["grid_shape"], region):
                expected_hot_count *= max(1, int(round(float(size) / dx)))
            hot_mask = T0 == hot
            if (
                int(hot_mask.sum()) != expected_hot_count
                or bool(np.any(mask[hot_mask]))
                or not np.isfinite(T0).all()
            ):
                hot_ok = False
            protected_count = int(hot_mask.sum())
            total = int(T0.size)
            allowed = total - protected_count
            density = float(config["obstacles"]["density"])
            distribution = config["obstacles"]["distribution"]
            if distribution == "none" or density == 0.0:
                target = 0
            else:
                target = max(0, min(int(round(density * total)), allowed))
            blocked = int(mask.sum())
            if blocked != target:
                density_ok = False
                density_evidence.append(
                    f"{run_id}: bloqueadas={blocked} objetivo={target} ({density:.3f})"
                )
            elif density > 0:
                density_evidence.append(
                    f"{run_id}: actual={blocked / total:.6f} solicitada={density:.3f}"
                )
            # Reproducibilidad con la misma semilla (estocasticas) y determinismo ordered.
            if distribution in ("random", "grouped", "ordered"):
                if (
                    distribution in ("random", "grouped")
                    or config["obstacles"]["seed"] is None
                ):
                    sim2 = HeatSimulator.from_config(config)
                    if not np.array_equal(mask, sim2.get_obstacles()):
                        reproducible_ok = False
            # Exceso termico inicial sobre celdas libres.
            excess = float(np.sum(T0[~mask] - ambient))
            excess_values.append(excess)
            connectivity[run_id] = _count_free_components(mask)

        builder.add(
            "geom.field_mask",
            category,
            "Correspondencia campo/mascara y proteccion de la region caliente inicial",
            PASS if (shape_ok and hot_ok) else FAIL,
            f"formas/tipo coherentes en {len(configs)} configuraciones={shape_ok}; region caliente protegida y conteo esperado={hot_ok}.",
            "I1/I4",
        )
        builder.add(
            "geom.density_target",
            category,
            "Densidad real de obstaculos coincide con el objetivo contractual",
            PASS if density_ok else FAIL,
            (
                "Todas las mascaras cumplen objetivo exacto (round(density*N) acotado por celdas protegidas). "
                + "; ".join(density_evidence[:4])
                + (" ..." if len(density_evidence) > 4 else "")
            ),
            "I1/I4",
        )
        builder.add(
            "geom.reproducibility",
            category,
            "Reproducibilidad de mascaras con la misma semilla y determinismo de ordered",
            PASS if reproducible_ok else FAIL,
            f"mascaras regeneradas identicas para configuraciones verificadas={reproducible_ok}.",
            "I1/I4",
        )
        excess_equal = all(value == excess_values[0] for value in excess_values)
        builder.add(
            "geom.initial_energy",
            category,
            "Energia termica inicial consistente entre escenarios comparables",
            PASS if excess_equal else FAIL,
            f"exceso termico inicial sobre celdas libres (sum(T_libre-T_amb)) valores unicos={sorted(set(excess_values))[:5]}.",
            "I1/I4",
        )
        disconnected = {
            run_id: count for run_id, count in connectivity.items() if count > 1
        }
        if disconnected:
            builder.add(
                "geom.connectivity",
                category,
                "Identificacion de regiones libres desconectadas y politica experimental",
                WARNING,
                (
                    f"{len(disconnected)} configuraciones presentan >1 componente libre "
                    f"(ej.: {dict(list(disconnected.items())[:5])}); los contratos no definen una politica "
                    "de aceptacion/rechazo para regiones desconectadas, por lo que no se descartan automaticamente."
                ),
                "I1/I4",
                critical=False,
            )
        else:
            builder.add(
                "geom.connectivity",
                category,
                "Identificacion de regiones libres desconectadas y politica experimental",
                PASS,
                "Todas las configuraciones tienen una unica region libre conexa.",
                "I1/I4",
            )
    except Exception as exc:  # noqa: BLE001
        builder.add(
            "geom.geometry_initialization",
            category,
            "Geometria e inicializacion de mascaras",
            FAIL,
            f"{type(exc).__name__}: {exc}",
            "I1/I4",
        )


def _run_smoke(
    builder: _ReportBuilder,
    resolved: Any,
    dep_info: Mapping[str, Any],
) -> dict[str, Any] | None:
    category = "resultados_numericos"

    def check_interfaces() -> dict[str, Any]:
        from .runner import run_experiment

        smoke_config = _build_smoke_config()
        result = run_experiment(smoke_config, dependencies=resolved)
        assert result["summary"]["status"] == "completed", result.get("error")
        assert set(result) == {"config", "summary", "timeseries", "snapshots"}
        assert result["snapshots"] is not None
        builder.add(
            "dep.interfaces_smoke",
            category,
            "Compatibilidad efectiva I1-I3-I4 mediante ejecucion real de humo",
            PASS,
            f"run_experiment(5x6x7, max_time=0.003): status=completed; pasos=3; registros={len(result['timeseries'])}; snapshots={result['snapshots']['temperature'].shape[0]}; origenes={dep_info.get('origins')}.",
            "I4",
        )
        return result

    smoke = builder.run_check(
        "dep.interfaces_smoke",
        category,
        "Compatibilidad efectiva I1-I3-I4 mediante ejecucion real de humo",
        "I4",
        check_interfaces,
    )
    if not isinstance(smoke, Mapping):
        return None

    summary = smoke["summary"]
    timeseries = smoke["timeseries"]
    snapshots = smoke["snapshots"]
    config = smoke["config"]
    mask = snapshots["mask"]
    initial_T = snapshots["temperature"][0]
    final_T = snapshots["temperature"][-1]

    # Finitud
    try:
        finite = all(
            np.all(np.isfinite(snapshots["temperature"][:, ~mask]))
            for _ in [0]
        ) and bool(np.isfinite(snapshots["temperature"]).all())
        finite = finite and all(
            math.isfinite(float(record[column]))
            for record in timeseries
            for column in (
                "time",
                "temperature_mean",
                "temperature_min",
                "temperature_max",
                "temperature_variance",
                "thermal_gradient",
                "mean_squared_displacement",
            )
        )
        builder.add(
            "results.finite",
            category,
            "Ausencia de NaN o infinitos en celdas libres y series temporales",
            PASS if finite else FAIL,
            f"snapshots finitos en celdas libres={finite}; registros temporales={len(timeseries)}.",
            "I1/I3/I4",
        )
    except Exception as exc:  # noqa: BLE001
        builder.add(
            "results.finite",
            category,
            "Ausencia de NaN o infinitos",
            FAIL,
            f"{type(exc).__name__}: {exc}",
            "I1/I3/I4",
        )

    # Funciones I2 sobre resultados reales
    def check_conservation() -> None:
        from validation import check_energy_conservation

        result = check_energy_conservation(initial_T, final_T, mask)
        passed = bool(result.get("passed", False))
        builder.add(
            "results.energy_conservation",
            category,
            "Conservacion de energia en celdas libres dentro de tolerancia de I2",
            PASS if passed else FAIL,
            f"check_energy_conservation: passed={passed}; error_abs={result.get('absolute_error')}; tolerancia={result.get('tolerance')}; mensaje={result.get('message')}.",
            "I2",
        )

    try:
        check_conservation()
    except NotImplementedError as exc:
        builder.add(
            "results.energy_conservation",
            category,
            "Conservacion de energia en celdas libres dentro de tolerancia de I2",
            NOT_CHECKED,
            f"No verificable: validation.check_energy_conservation no implementado ({exc}).",
            "I2",
        )
    except Exception as exc:  # noqa: BLE001
        builder.add(
            "results.energy_conservation",
            category,
            "Conservacion de energia en celdas libres",
            FAIL,
            f"{type(exc).__name__}: {exc}",
            "I2",
        )

    def check_bounds() -> None:
        from validation import check_temperature_bounds

        free_initial = initial_T[~mask]
        result = check_temperature_bounds(
            final_T, float(np.min(free_initial)), float(np.max(free_initial)), mask
        )
        passed = bool(result.get("passed", False))
        builder.add(
            "results.temperature_bounds",
            category,
            "Temperaturas dentro de limites fisicos iniciales (principio del maximo)",
            PASS if passed else FAIL,
            f"check_temperature_bounds: passed={passed}; min={result.get('minimum')}; max={result.get('maximum')}; limites=[{float(np.min(free_initial)):.6g},{float(np.max(free_initial)):.6g}].",
            "I2",
        )

    try:
        check_bounds()
    except NotImplementedError as exc:
        builder.add(
            "results.temperature_bounds",
            category,
            "Temperaturas dentro de limites fisicos iniciales",
            NOT_CHECKED,
            f"No verificable: validation.check_temperature_bounds no implementado ({exc}).",
            "I2",
        )
    except Exception as exc:  # noqa: BLE001
        builder.add(
            "results.temperature_bounds",
            category,
            "Temperaturas dentro de limites fisicos iniciales",
            FAIL,
            f"{type(exc).__name__}: {exc}",
            "I2",
        )

    def check_insulation() -> None:
        from validation import check_obstacle_insulation

        result = check_obstacle_insulation(initial_T, final_T, mask)
        passed = bool(result.get("passed", False))
        builder.add(
            "results.obstacle_insulation",
            category,
            "Ausencia de transferencia termica a traves de obstaculos impermeables",
            PASS if passed else FAIL,
            f"check_obstacle_insulation: passed={passed}; celdas_bloqueadas={result.get('blocked_cells')}; cambio_max={result.get('max_blocked_change')}.",
            "I2",
        )

    try:
        check_insulation()
    except NotImplementedError as exc:
        builder.add(
            "results.obstacle_insulation",
            category,
            "Ausencia de transferencia termica a traves de obstaculos impermeables",
            NOT_CHECKED,
            f"No verificable: validation.check_obstacle_insulation no implementado ({exc}).",
            "I2",
        )
    except Exception as exc:  # noqa: BLE001
        builder.add(
            "results.obstacle_insulation",
            category,
            "Ausencia de transferencia termica a traves de obstaculos impermeables",
            FAIL,
            f"{type(exc).__name__}: {exc}",
            "I2",
        )

    def check_isolation_study() -> None:
        from validation.scenarios import isolation_study

        rows = isolation_study()
        assert isinstance(rows, list) and len(rows) >= 1
        passed = all(bool(row.get("passed", False)) for row in rows)
        builder.add(
            "results.isolation_study",
            category,
            "Aislamiento fuerte I2: barrera completa por eje, valor bloqueado y control sin barrera",
            PASS if passed else FAIL,
            f"validation.scenarios.isolation_study: ejes={[row.get('axis') for row in rows]}; passed={[row.get('passed') for row in rows]}; control_sin_barrera={[round(float(row.get('control_without_barrier_change', 0.0)), 6) for row in rows]}.",
            "I2",
        )

    try:
        check_isolation_study()
    except NotImplementedError as exc:
        builder.add(
            "results.isolation_study",
            category,
            "Aislamiento fuerte I2 mediante barreras completas",
            NOT_CHECKED,
            f"No verificable: validation.scenarios.isolation_study no implementado ({exc}).",
            "I2",
        )
    except Exception as exc:  # noqa: BLE001
        builder.add(
            "results.isolation_study",
            category,
            "Aislamiento fuerte I2 mediante barreras completas",
            FAIL,
            f"{type(exc).__name__}: {exc}",
            "I2",
        )

    # Varianza y gradiente no negativos
    try:
        nonnegative = all(
            float(record["temperature_variance"]) >= 0.0
            and float(record["thermal_gradient"]) >= 0.0
            for record in timeseries
        )
        builder.add(
            "results.variance_gradient_nonnegative",
            category,
            "Varianza y magnitud del gradiente termico no negativas",
            PASS if nonnegative else FAIL,
            f"min_varianza={min(float(r['temperature_variance']) for r in timeseries):.6g}; min_gradiente={min(float(r['thermal_gradient']) for r in timeseries):.6g}.",
            "I3",
        )
    except Exception as exc:  # noqa: BLE001
        builder.add(
            "results.variance_gradient_nonnegative",
            category,
            "Varianza y gradiente no negativos",
            FAIL,
            f"{type(exc).__name__}: {exc}",
            "I3",
        )

    # Homogenizacion y difusividad efectiva via I3
    try:
        from metrics import effective_diffusivity, homogenization_time

        times = [float(record["time"]) for record in timeseries]
        variances = [float(record["temperature_variance"]) for record in timeseries]
        moments = [
            float(record["mean_squared_displacement"]) for record in timeseries
        ]
        threshold = float(config["evaluation"]["homogenization_threshold"])
        expected_time = homogenization_time(times, variances, threshold)
        summary_homogenized = bool(summary["homogenized"])
        summary_time = summary["homogenization_time"]
        consistent = (
            (summary_homogenized and summary_time is not None and math.isclose(float(summary_time), float(expected_time), rel_tol=1e-12, abs_tol=1e-12))
            or ((not summary_homogenized) and summary_time is None and expected_time is None)
        )
        builder.add(
            "results.homogenization",
            category,
            "Consistencia del tiempo de homogenizacion con el umbral y trato de no homogenizadas",
            PASS if consistent else FAIL,
            f"umbral={threshold}; I3 homogenization_time={expected_time}; summary homogenized={summary_homogenized}, homogenization_time={summary_time}; trato no homogenizada preservado={not summary_homogenized and summary_time is None}.",
            "I3/I4",
        )
        fit_window = config["evaluation"].get("effective_diffusivity_fit_window")
        fit = effective_diffusivity(times, moments, fit_window)
        expected_deff = None if fit is None else fit["effective_diffusivity"]
        summary_deff = summary.get("effective_diffusivity")
        deff_consistent = (expected_deff is None and summary_deff is None) or (
            expected_deff is not None
            and summary_deff is not None
            and math.isclose(float(expected_deff), float(summary_deff), rel_tol=1e-9, abs_tol=1e-12)
        )
        status = PASS if deff_consistent else FAIL
        builder.add(
            "results.effective_diffusivity",
            category,
            "Validez del intervalo de ajuste y calculo de difusividad efectiva segun I3",
            status,
            f"fit_window={fit_window}; I3 effective_diffusivity={'None' if fit is None else fit['effective_diffusivity']}; summary={summary_deff}.",
            "I3/I4",
        )
    except Exception as exc:  # noqa: BLE001
        builder.add(
            "results.homogenization",
            category,
            "Consistencia de homogenizacion y difusividad efectiva",
            FAIL,
            f"{type(exc).__name__}: {exc}",
            "I3/I4",
        )

    # Reproducibilidad de configuracion estocastica
    try:
        from .runner import run_experiment

        smoke_config = _build_smoke_config()
        second = run_experiment(smoke_config, dependencies=resolved)
        reproducible = (
            second["summary"] == summary
            and second["timeseries"] == timeseries
            and set(second["snapshots"]) == set(snapshots)
            and all(
                np.array_equal(second["snapshots"][key], snapshots[key])
                for key in snapshots
            )
        )
        builder.add(
            "results.stochastic_reproducibility",
            category,
            "Reproducibilidad de una configuracion estocastica (misma semilla)",
            PASS if reproducible else FAIL,
            f"dos ejecuciones independientes con seed=42 producen summary/timeseries/snapshots identicos={reproducible}.",
            "I1/I3/I4",
        )
    except Exception as exc:  # noqa: BLE001
        builder.add(
            "results.stochastic_reproducibility",
            category,
            "Reproducibilidad de configuracion estocastica",
            FAIL,
            f"{type(exc).__name__}: {exc}",
            "I1/I3/I4",
        )

    return smoke


def _verify_exported_directory(results_dir: Path, dep_info: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Comprueba un directorio exportado contra contratos e I5."""
    from analysis import load_results

    loaded = load_results(results_dir)
    summary = loaded["summary"]
    timeseries = loaded["timeseries"]
    configurations = loaded["configurations"]
    metadata = loaded["metadata"] or {}
    if not isinstance(configurations, list):
        raise ValueError("configurations.json debe ser una lista.")
    summary_ids = list(summary["run_id"])
    config_ids = [config["run_id"] for config in configurations]
    if summary_ids != config_ids or not summary["run_id"].is_unique:
        raise ValueError("run_id de summary y configurations no coinciden o se repiten.")
    if not set(timeseries["run_id"]).issubset(set(summary_ids)):
        raise ValueError("timeseries contiene run_id ajenos a summary.")
    if len(timeseries) == 0:
        raise ValueError("timeseries.csv esta vacio.")
    summary_by_id = summary.set_index("run_id")
    config_by_id = {config["run_id"]: config for config in configurations}
    reports: list[dict[str, Any]] = []

    # Orden temporal, estados inicial/final e intervalos de registro
    time_ok = True
    interval_evidence = []
    for run_id, group in timeseries.groupby("run_id", sort=False):
        config = config_by_id[run_id]
        dt = float(config["simulation"]["dt"])
        max_time = float(config["simulation"]["max_time"])
        metric_interval = int(config["evaluation"]["metric_interval_steps"])
        iterations = group["iteration"].to_numpy()
        times_values = group["time"].to_numpy()
        if len(group) == 0:
            time_ok = False
            break
        if iterations[0] != 0 or not math.isclose(float(times_values[0]), 0.0, abs_tol=1e-12):
            time_ok = False
        if np.any(np.diff(times_values) < 0.0) or np.any(np.diff(iterations) < 0):
            time_ok = False
        if not np.array_equal(iterations, np.rint(times_values / dt).astype(int)):
            time_ok = False
        # Todos los registros menos el final deben caer en multiplos del intervalo.
        non_final = iterations[:-1]
        if len(non_final) and np.any(non_final % metric_interval != 0):
            time_ok = False
        final_expected = int(math.floor(max_time / dt + 1e-9))
        final_iteration = int(iterations[-1])
        final_time_value = float(times_values[-1])
        row = summary_by_id.loc[run_id]
        if row["status"] == "completed":
            if final_iteration != final_expected:
                time_ok = False
            if not math.isclose(final_time_value, max_time, rel_tol=1e-12, abs_tol=1e-12):
                time_ok = False
        interval_evidence.append(
            f"{run_id}: n={len(group)}, it=[{iterations[0]}..{iterations[-1]}], t_final={final_time_value:.6g}"
        )
    reports.append(
        {
            "id": "files.time_ordering_intervals",
            "category": "integridad_archivos",
            "description": "Tiempos e iteraciones ordenados, estados inicial/final e intervalos de registro",
            "status": PASS if time_ok else FAIL,
            "evidence": f"metric_interval y dt coherentes con iteraciones/tiempos; {interval_evidence[0] if interval_evidence else 'sin datos'}",
            "responsible": "I4/I5",
            "critical": True,
        }
    )

    # Snapshots correspondientes
    snapshots_ok = True
    snapshot_evidence = []
    snap_dir = results_dir / "snapshots"
    for run_id in summary_ids:
        config = config_by_id[run_id]
        row = summary_by_id.loc[run_id]
        snap_interval = config["evaluation"].get("snapshot_interval_steps")
        snap_path = snap_dir / f"{run_id}.npz"
        if row["status"] != "completed" or snap_interval is None:
            if snap_path.exists():
                # Un snapshot preexistente de una ejecucion fallida no es esperado.
                snapshots_ok = False
            continue
        if not snap_path.is_file():
            snapshots_ok = False
            snapshot_evidence.append(f"{run_id}: falta {snap_path.name}")
            continue
        with np.load(snap_path) as data:
            required = {"temperature", "mask", "times", "iterations"}
            if not required.issubset(set(data.files)):
                snapshots_ok = False
                continue
            temp = data["temperature"]
            mask = data["mask"]
            times_snap = data["times"]
            iter_snap = data["iterations"]
            grid = tuple(config["domain"]["grid_shape"])
            if (
                temp.dtype != np.float64
                or mask.dtype != np.bool_
                or temp.shape[1:] != grid
                or mask.shape != grid
                or times_snap.shape != (temp.shape[0],)
                or iter_snap.shape != (temp.shape[0],)
            ):
                snapshots_ok = False
            dt = float(config["simulation"]["dt"])
            if iter_snap[0] != 0 or not math.isclose(float(times_snap[0]), 0.0, abs_tol=1e-12):
                snapshots_ok = False
            if iter_snap[-1] != int(
                math.floor(float(config["simulation"]["max_time"]) / dt + 1e-9)
            ):
                snapshots_ok = False
            if np.any(np.diff(times_snap) < 0.0) or np.any(np.diff(iter_snap) < 0):
                snapshots_ok = False
            if not np.isfinite(temp[:, ~mask]).all():
                snapshots_ok = False
            snapshot_evidence.append(
                f"{run_id}: snapshots={temp.shape[0]} shape={temp.shape[1:]}"
            )
    reports.append(
        {
            "id": "files.snapshots_correspondence",
            "category": "integridad_archivos",
            "description": "Correspondencia e integridad de snapshots NPZ con configuracion y ejecucion",
            "status": PASS if snapshots_ok else FAIL,
            "evidence": f"{len(snapshot_evidence)} snapshots verificados; {snapshot_evidence[0] if snapshot_evidence else 'sin snapshots'}",
            "responsible": "I4",
            "critical": True,
        }
    )

    # Columnas/unidades/metadatos compatibles con I5
    from .exporter import (
        SNAPSHOT_KEYS,
        SUMMARY_COLUMNS,
        TIMESERIES_COLUMNS,
        UNITS,
    )

    columns_ok = (
        tuple(summary.columns) == SUMMARY_COLUMNS
        and tuple(timeseries.columns) == TIMESERIES_COLUMNS
        and metadata.get("snapshot_keys") == list(SNAPSHOT_KEYS)
        and isinstance(metadata.get("units"), dict)
        and all(units_key in metadata["units"] for units_key in UNITS)
    )
    metadata_deps = metadata.get("dependencies")
    provenance_ok = isinstance(metadata_deps, Mapping) and (
        metadata_deps.get("origins") == dep_info.get("origins")
        or (dep_info.get("uses_provisional") is None and metadata_deps.get("provided") is False)
    )
    if "uses_provisional" in metadata and dep_info.get("uses_provisional") is True:
        provenance_ok = provenance_ok and metadata.get("uses_provisional") is True
    reports.append(
        {
            "id": "files.columns_units_i5",
            "category": "integridad_archivos",
            "description": "Columnas, unidades y tipos compatibles con I5; procedencia registrada",
            "status": PASS if (columns_ok and provenance_ok) else FAIL,
            "evidence": (
                f"summary {summary.shape}, timeseries {timeseries.shape}, configuraciones={len(configurations)}; "
                f"I5 load_results OK; units={len(metadata.get('units', {}))}; "
                f"metadata origins={metadata_deps.get('origins') if isinstance(metadata_deps, Mapping) else None}; "
                f"uses_provisional={metadata.get('uses_provisional')}."
            ),
            "responsible": "I4/I5",
            "critical": True,
        }
    )

    # Referencia del caso base si existe
    if "baseline" in summary_by_id.index:
        try:
            from metrics import mean_temperature, mean_thermal_gradient, temperature_variance

            fields = _load_fixture_fields()
            ref_field = fields["reference_field"]
            ref_mask = fields["reference_mask"]
            expected_mean = mean_temperature(ref_field, ref_mask)
            expected_var = temperature_variance(ref_field, ref_mask)
            expected_grad = mean_thermal_gradient(ref_field, ref_mask, 0.001)
            baseline_ts = timeseries[timeseries["run_id"] == "baseline"].sort_values(
                "iteration"
            )
            initial = baseline_ts.iloc[0]
            match = (
                math.isclose(float(initial["temperature_mean"]), float(expected_mean), rel_tol=1e-9, abs_tol=1e-9)
                and math.isclose(float(initial["temperature_variance"]), float(expected_var), rel_tol=1e-9, abs_tol=1e-9)
                and math.isclose(float(initial["thermal_gradient"]), float(expected_grad), rel_tol=1e-9, abs_tol=1e-9)
            )
            reports.append(
                {
                    "id": "files.baseline_reference",
                    "category": "integridad_archivos",
                    "description": "Comparacion del caso base con reference_field de la segunda entrega",
                    "status": PASS if match else FAIL,
                    "evidence": (
                        f"inicial exportado mean/var/grad=({float(initial['temperature_mean']):.6g}, "
                        f"{float(initial['temperature_variance']):.6g}, {float(initial['thermal_gradient']):.6g}); "
                        f"referencia=({expected_mean:.6g}, {expected_var:.6g}, {expected_grad:.6g}); "
                        f"coincide={match}. Diferencias de registro/finalizacion justificadas: el flujo oficial "
                        "ejecuta horizonte completo max_time=2 s con stop_on_homogenization=false y registra cada paso/snapshot cada 50, "
                        "mientras que la segunda entrega detenia por rango<0.5 C y no registraba todas las iteraciones."
                    ),
                    "responsible": "I1/I2/I3/I4",
                    "critical": True,
                }
            )
        except Exception as exc:  # noqa: BLE001
            reports.append(
                {
                    "id": "files.baseline_reference",
                    "category": "integridad_archivos",
                    "description": "Comparacion del caso base con reference_field",
                    "status": FAIL,
                    "evidence": f"{type(exc).__name__}: {exc}",
                    "responsible": "I1/I2/I3/I4",
                    "critical": True,
                }
            )
    return reports


def _check_files(
    builder: _ReportBuilder,
    smoke: Mapping[str, Any] | None,
    resolved: Any,
    dep_info: Mapping[str, Any],
    results_dir: Path | None,
    output_dir: Path,
) -> None:
    from .exporter import ensure_output_available, export_results

    # Exportacion de humo y compatibilidad con I5
    if smoke is None:
        builder.add(
            "files.export_roundtrip",
            "integridad_archivos",
            "Exportacion/reimportacion en memoria y contrato de archivos",
            NOT_CHECKED,
            "No se pudo ejecutar el humo para exportar.",
            "I4",
        )
    else:
        def check_roundtrip() -> None:
            with tempfile.TemporaryDirectory(prefix="preflight_export_") as tmp:
                out = Path(tmp) / "smoke_export"
                origin = "synthetic" if dep_info.get("uses_provisional") else "experimental"
                export_results(
                    smoke,
                    out,
                    origin=origin,
                    dependency_info=dep_info,
                    overwrite=False,
                )
                expected_files = [
                    "summary.csv",
                    "timeseries.csv",
                    "configurations.json",
                    "metadata.json",
                ]
                for name in expected_files:
                    assert (out / name).is_file(), name
                snapshot_path = out / "snapshots" / f"{smoke['config']['run_id']}.npz"
                assert snapshot_path.is_file()
                with zipfile.ZipFile(snapshot_path) as archive:
                    assert archive.infolist()[0].compress_type == zipfile.ZIP_DEFLATED
                with np.load(snapshot_path) as data:
                    for key in ("temperature", "mask", "times", "iterations"):
                        np.testing.assert_array_equal(data[key], smoke["snapshots"][key])
                loaded = load_results_for_preflight(out)
                assert loaded["summary"].shape[0] == 1
                assert len(loaded["timeseries"]) == len(smoke["timeseries"])
                assert loaded["configurations"] == [smoke["config"]]
                metadata = loaded["metadata"]
                assert metadata["dependencies"]["origins"] == dep_info["origins"]
                assert metadata["snapshot_keys"] == ["temperature", "mask", "times", "iterations"]
                assert set(metadata["units"]) >= {"time", "dx", "temperature_variance"}
                builder.add(
                    "files.export_roundtrip",
                    "integridad_archivos",
                    "Exportacion/reimportacion en memoria, NPZ comprimido y contrato de archivos",
                    PASS,
                    f"exportados {expected_files} + snapshots/{snapshot_path.name}; np.load recupera arreglos identicos; I5 load_results devuelve summary(1) y timeseries({len(smoke['timeseries'])}); metadata provenance={metadata['dependencies']['origins']}.",
                    "I4/I5",
                )

        try:
            check_roundtrip()
        except Exception as exc:  # noqa: BLE001
            builder.add(
                "files.export_roundtrip",
                "integridad_archivos",
                "Exportacion/reimportacion en memoria y contrato de archivos",
                FAIL,
                f"{type(exc).__name__}: {exc}",
                "I4/I5",
            )

    # Estados inicial/final e intervalos en el humo
    if smoke is not None:
        try:
            config = smoke["config"]
            timeseries = smoke["timeseries"]
            snapshots = smoke["snapshots"]
            dt = float(config["simulation"]["dt"])
            max_time = float(config["simulation"]["max_time"])
            metric_interval = int(config["evaluation"]["metric_interval_steps"])
            snapshot_interval = int(config["evaluation"]["snapshot_interval_steps"])
            iterations = [int(row["iteration"]) for row in timeseries]
            times_values = [float(row["time"]) for row in timeseries]
            max_steps = int(math.floor(max_time / dt + 1e-9))
            checks = [
                iterations[0] == 0,
                times_values[0] == 0.0,
                iterations[-1] == max_steps,
                math.isclose(times_values[-1], max_time, abs_tol=1e-12),
                all(
                    iterations[i] % metric_interval == 0
                    for i in range(len(iterations) - 1)
                ),
                [int(v) for v in snapshots["iterations"]]
                == [0, snapshot_interval, max_steps],
                [float(v) for v in snapshots["times"]][0] == 0.0,
                math.isclose(
                    float(snapshots["times"][-1]), max_time, abs_tol=1e-12
                ),
            ]
            ok = all(checks)
            builder.add(
                "files.initial_final_intervals_smoke",
                "integridad_archivos",
                "Registro de estados inicial y final e intervalos en ejecucion de humo",
                PASS if ok else FAIL,
                f"iterations={iterations}; snapshot_iterations={[int(v) for v in snapshots['iterations']]}; max_steps={max_steps}; metric_interval={metric_interval}; snapshot_interval={snapshot_interval}.",
                "I4",
            )
        except Exception as exc:  # noqa: BLE001
            builder.add(
                "files.initial_final_intervals_smoke",
                "integridad_archivos",
                "Registro de estados inicial y final e intervalos",
                FAIL,
                f"{type(exc).__name__}: {exc}",
                "I4",
            )

    # Resultados reales opcionales en disco
    if results_dir is not None:
        try:
            reports = _verify_exported_directory(Path(results_dir), dep_info)
            for item in reports:
                builder.add(
                    item["id"],
                    item["category"],
                    item["description"],
                    item["status"],
                    item["evidence"],
                    item["responsible"],
                    critical=item.get("critical", True),
                )
        except Exception as exc:  # noqa: BLE001
            builder.add(
                "files.results_dir_integrity",
                "integridad_archivos",
                "Integridad del directorio de resultados existente",
                FAIL,
                f"{type(exc).__name__}: {exc}",
                "I4/I5",
            )

    # Espacio de almacenamiento y directorio de salida accesible
    try:
        output_path = Path(output_dir)
        ensure_output_available(output_path, overwrite=False)
        # Comprobar ancestro existente accesible
        ancestor = output_path
        while not ancestor.exists() and ancestor.parent != ancestor:
            ancestor = ancestor.parent
        accessible = ancestor.is_dir() and os.access(ancestor, os.W_OK)
        disk = shutil.disk_usage(ancestor)
        required_bytes = None
        benchmark_report = ROOT / "results" / "benchmarks" / "benchmark_report.json"
        if benchmark_report.is_file():
            report_data = _load_json(benchmark_report)
            required_mb = (
                report_data.get("projection_45", {}).get(
                    "estimated_total_result_volume_mb"
                )
            )
            if isinstance(required_mb, (int, float)):
                required_bytes = int(float(required_mb) * 1024 * 1024)
        if required_bytes is None:
            pilot_dir = ROOT / "results" / "pilot_real"
            if pilot_dir.is_dir():
                total = sum(
                    path.stat().st_size for path in pilot_dir.rglob("*") if path.is_file()
                )
                required_bytes = int(total / 7.0 * 45.0)
            else:
                required_bytes = 0
        free_ok = disk.free >= required_bytes
        if not accessible:
            status = FAIL
        elif not free_ok:
            status = FAIL
        elif required_bytes == 0:
            status = WARNING
        else:
            status = PASS
        builder.add(
            "files.storage_output",
            "integridad_archivos",
            "Espacio de almacenamiento suficiente y directorio de salida accesible",
            status,
            f"output_dir={output_path}; ancestro={ancestor}; accesible={accessible}; libre={disk.free / (1024**2):.1f} MiB; requerido_estimado={required_bytes / (1024**2):.1f} MiB.",
            "I4",
            critical=(status != WARNING),
        )
    except Exception as exc:  # noqa: BLE001
        builder.add(
            "files.storage_output",
            "integridad_archivos",
            "Espacio de almacenamiento y directorio de salida accesible",
            FAIL,
            f"{type(exc).__name__}: {exc}",
            "I4",
        )

    # Version de codigo
    version = _code_version()
    if version.get("commit"):
        status = WARNING if version.get("dirty") else PASS
        evidence = (
            f"commit={version['commit']}; dirty={version.get('dirty')}; "
            f"archivos_cambiados={version.get('changed_files_count')}."
        )
    else:
        status = WARNING
        evidence = f"No se pudo obtener version git: {version.get('error', version.get('source'))}."
    builder.add(
        "files.code_version",
        "integridad_archivos",
        "Identificacion de la version del codigo utilizado",
        status,
        evidence,
        "I4",
        critical=False,
    )


def load_results_for_preflight(directory: Path) -> dict[str, Any]:
    """Carga resultados con I5 si esta disponible o con un lector minimo."""
    try:
        from analysis import load_results

        return load_results(directory)
    except Exception:
        # Lector fallback para no depender de I5 si no estuviera implementado.
        base = Path(directory)
        import csv
        import pandas as pd

        summary = pd.read_csv(base / "summary.csv")
        timeseries = pd.read_csv(base / "timeseries.csv")
        configurations = json.loads(
            (base / "configurations.json").read_text(encoding="utf-8")
        )
        metadata = json.loads((base / "metadata.json").read_text(encoding="utf-8"))
        return {
            "summary": summary,
            "timeseries": timeseries,
            "configurations": configurations,
            "metadata": metadata,
        }


def format_readiness_markdown(report: Mapping[str, Any]) -> str:
    lines = [
        "# Informe de preparacion experimental (I4 V0.4)",
        "",
        f"- **Decision global**: **{report['decision']}**",
        f"- **Modo**: `{report['mode']}`",
        f"- **Generado**: `{report['generated_at']}`",
        f"- **Version de codigo**: `{report.get('code_version', {}).get('short_commit')}` "
        f"(dirty={report.get('code_version', {}).get('dirty')})",
        "",
        "## Resumen",
        "",
        "| Estado | Cantidad |",
        "|---|---:|",
    ]
    for status in STATUSES:
        lines.append(f"| {status} | {report['summary'].get(status, 0)} |")
    lines.extend(
        [
            f"| **Total** | **{report['summary'].get('total', 0)}** |",
            "",
        ]
    )
    deps = report.get("dependencies", {})
    lines.extend(
        [
            "## Dependencias",
            "",
            f"- Origenes: `{deps.get('origins')}`",
            f"- `uses_provisional`: `{deps.get('uses_provisional')}`",
            f"- `all_real`: `{deps.get('all_real')}`",
            f"- Componentes: `{deps.get('components')}`",
            "",
        ]
    )
    blocking = report.get("blocking_checks", [])
    lines.append("## Bloqueos")
    lines.append("")
    if blocking:
        for check_id in blocking:
            check = next(
                (item for item in report["checks"] if item["id"] == check_id), None
            )
            if check:
                lines.append(
                    f"- `{check_id}` ({check['status']}): {check['description']} — {check['evidence']}"
                )
    else:
        lines.append("- Ninguno.")
    lines.extend(
        [
            "",
            "## Comprobaciones",
            "",
            "| ID | Categoria | Descripcion | Estado | Critica | Responsable | Evidencia |",
            "|---|---|---|---|---|---|---|",
        ]
    )
    for check in report["checks"]:
        evidence = str(check["evidence"]).replace("|", "\\|").replace("\n", " ")
        description = str(check["description"]).replace("|", "\\|")
        lines.append(
            f"| `{check['id']}` | {check['category']} | {description} | "
            f"**{check['status']}** | {'si' if check['critical'] else 'no'} | "
            f"{check['responsible']} | {evidence} |"
        )
    lines.append("")
    return "\n".join(lines)


def write_readiness_report(
    report: Mapping[str, Any], output_dir: str | Path
) -> dict[str, Path]:
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    json_path = output_path / "readiness_report.json"
    md_path = output_path / "readiness_report.md"
    json_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    md_path.write_text(format_readiness_markdown(report) + "\n", encoding="utf-8")
    return {"json": json_path, "markdown": md_path}


def run_preflight(
    plan: Any = None,
    *,
    config: Any = None,
    dependencies: Any = None,
    use_mocks: bool = False,
    mode: str = "official",
    results_dir: str | Path | None = None,
    output_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Ejecuta el preflight completo y retorna un diccionario JSON-serializable."""
    if mode not in {"official", "development"}:
        raise ValueError("mode debe ser 'official' o 'development'.")

    plan_data = _resolve_input(
        plan,
        default_path=CONFIGS_DIR / "experiment_plan.json" if config is None else None,
    )
    config_data = _resolve_input(config)
    if plan_data is None and config_data is not None:
        plan_data = config_data

    try:
        resolved, dep_info = _resolve_dependencies_for_preflight(
            dependencies, use_mocks=use_mocks
        )
        dep_error = None
    except Exception as exc:  # noqa: BLE001
        resolved = None
        dep_info = {
            "components": {},
            "origins": {},
            "uses_provisional": None,
            "is_provisional": None,
            "all_real": None,
        }
        dep_error = f"{type(exc).__name__}: {exc}"

    builder = _ReportBuilder(mode)
    if dep_error is not None:
        builder.add(
            "dep.resolve",
            "dependencias_cientificas",
            "Resolucion de dependencias de ejecucion",
            FAIL,
            dep_error,
            "I4",
        )

    # Ausencia de mocks en modo oficial
    origins = dep_info.get("origins", {}) if isinstance(dep_info, Mapping) else {}
    all_real = dep_info.get("all_real")
    uses_provisional = dep_info.get("uses_provisional")
    if dep_error is not None:
        builder.add(
            "dep.no_mocks",
            "dependencias_cientificas",
            "Ausencia de mocks en ejecucion oficial",
            FAIL,
            "No se pudieron resolver dependencias.",
            "I4",
        )
    elif mode == "official":
        ok = bool(all_real is True and uses_provisional is False)
        builder.add(
            "dep.no_mocks",
            "dependencias_cientificas",
            "Ausencia de mocks en ejecucion oficial",
            PASS if ok else FAIL,
            f"origins={origins}; uses_provisional={uses_provisional}; all_real={all_real}.",
            "I4",
        )
    else:
        builder.add(
            "dep.no_mocks",
            "dependencias_cientificas",
            "Componentes utilizados en modo desarrollo",
            WARNING if uses_provisional else PASS,
            f"mode=development; origins={origins}; uses_provisional={uses_provisional}; los resultados con mocks son provisionales.",
            "I4",
            critical=False,
        )

    _check_i1(builder)
    _check_i2(builder)
    _check_i3(builder)
    _check_i5(builder)

    configs = _check_plan(builder, plan_data)
    _check_geometry(builder, configs)
    smoke = None
    if resolved is not None:
        smoke = _run_smoke(builder, resolved, dep_info)
    else:
        builder.add(
            "dep.interfaces_smoke",
            "resultados_numericos",
            "Compatibilidad efectiva I1-I3-I4 mediante ejecucion de humo",
            NOT_CHECKED,
            "Sin dependencias resueltas.",
            "I4",
        )
    target_output = (
        Path(output_dir) if output_dir is not None else ROOT / "results" / "official"
    )
    _check_files(
        builder,
        smoke,
        resolved,
        dep_info,
        Path(results_dir) if results_dir is not None else None,
        target_output,
    )

    checks = builder.checks
    counts = {status: 0 for status in STATUSES}
    for check in checks:
        counts[check["status"]] += 1
    blocking = [
        check["id"]
        for check in checks
        if check["status"] == FAIL
        or (check["critical"] and check["status"] == NOT_CHECKED)
    ]
    if uses_provisional is True and "dep.no_mocks" not in blocking:
        # Nunca declarar READY si se usaron mocks/provisionales.
        if mode == "official":
            blocking.append("dep.no_mocks")
        else:
            blocking.append("dep.no_mocks")
    decision = "READY" if not blocking and uses_provisional is not True else "NOT_READY"

    summary_doc = {
        **counts,
        "total": len(checks),
        "critical_failures": sum(
            1 for check in checks if check["critical"] and check["status"] == FAIL
        ),
        "critical_not_checked": sum(
            1
            for check in checks
            if check["critical"] and check["status"] == NOT_CHECKED
        ),
    }
    return {
        "format_version": "1.0",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "decision": decision,
        "mode": mode,
        "code_version": _code_version(),
        "environment": {
            "platform": platform.platform(),
            "python_version": platform.python_version(),
            "numpy_version": np.__version__,
        },
        "dependencies": dep_info,
        "plan": {
            "configurations": len(configs),
            "input_kind": "master_plan" if isinstance(plan_data, Mapping) and "base" in plan_data and "design" in plan_data else "other",
        },
        "results_dir": str(Path(results_dir)) if results_dir is not None else None,
        "output_dir": str(target_output),
        "summary": summary_doc,
        "blocking_checks": blocking,
        "checks": checks,
    }


def is_ready(report: Mapping[str, Any]) -> bool:
    return report.get("decision") == "READY"
