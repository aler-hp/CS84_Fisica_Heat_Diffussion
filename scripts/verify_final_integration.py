"""Verificacion final de integracion I4 V0.9 (componentes reales I1-I5).

Comprueba:
- disponibilidad y origen real de I1, I2, I3 e I5;
- configuraciones demo reproducibles y coherentes con el plan oficial;
- preparacion e inspeccion de los cuatro escenarios en la GUI offscreen;
- flujo extremo a extremo GUI (preparacion -> ejecucion -> exportacion -> I5)
  y equivalencia numerica GUI/terminal;
- compatibilidad y consistencia de resultados experimentales existentes
  (results/pilot_real) con los modulos actuales;
- estado del plan oficial de 45 ejecuciones mediante run_preflight (sin
  ejecutar las 45 simulaciones);
- declaracion de dependencias del proyecto y aislamiento de terminal;
- verificacion opcional con `--run-tests` y `--check-clean-env`.

No usa mocks ni modifica resultados experimentales existentes. Escribe el
informe en results/readiness/final_integration_report.json.
"""

from __future__ import annotations

import argparse
import copy
import gc
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

DEMO_DIR = ROOT / "configs" / "demo"
DEMO_FILES = {
    "baseline": ("baseline.json", "none", 0.0, None),
    "random": ("random.json", "random", 0.20, 42),
    "ordered": ("ordered.json", "ordered", 0.20, None),
    "clustered": ("clustered.json", "grouped", 0.20, 42),
}
DEFAULT_REPORT = ROOT / "results" / "readiness" / "final_integration_report.json"


def _jsonable(value: Any) -> Any:
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, dict):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    if hasattr(value, "item"):
        return value.item()
    return value


def _project_dependencies() -> dict[str, Any]:
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    try:
        import tomllib

        data = tomllib.loads(text)
        project = data.get("project", {})
        return {
            "core": list(project.get("dependencies", [])),
            "gui": list(project.get("optional-dependencies", {}).get("gui", [])),
            "dev": list(project.get("optional-dependencies", {}).get("dev", [])),
        }
    except ImportError:  # pragma: no cover - Python 3.10 sin tomllib
        import re

        def _extract(section: str, key: str) -> list[str]:
            pattern = rf"{re.escape(key)}\s*=\s*\[(.*?)\]"
            block = re.search(rf"{section}\s*=\s*\[(.*?)\]", text, re.S)
            haystack = block.group(1) if block else text
            match = re.search(pattern, haystack, re.S)
            if not match:
                return []
            return re.findall(r'"([^"]+)"', match.group(1))

        return {
            "core": _extract("dependencies", "dependencies"),
            "gui": _extract("optional-dependencies", "gui"),
            "dev": _extract("optional-dependencies", "dev"),
        }


def _terminal_import_check() -> dict[str, Any]:
    code = (
        "import sys; sys.path.insert(0, 'src'); "
        "import simulation, validation, metrics, experimentation, analysis, gui; "
        "assert 'PySide6' not in sys.modules; "
        "assert 'pyvista' not in sys.modules; "
        "assert 'pyvistaqt' not in sys.modules; "
        "print('OK')"
    )
    completed = subprocess.run(
        [sys.executable, "-c", code],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    return {
        "passed": completed.returncode == 0 and "OK" in completed.stdout,
        "returncode": completed.returncode,
        "stdout": completed.stdout.strip(),
        "stderr": completed.stderr.strip(),
    }


def _check_real_modules() -> dict[str, Any]:
    from experimentation.dependencies import describe_dependencies
    from simulation import HeatSimulator, central_hot_region, generate_obstacles
    from validation import validate_config
    from metrics import MetricsTracker, mean_temperature, temperature_variance
    from analysis import (
        calculate_statistics,
        generate_comparison_plots,
        generate_comparison_tables,
        load_results,
    )

    dependencies = describe_dependencies()
    origins = dependencies.get("origins", {})
    all_real = (
        origins == {"simulation": "real", "metrics": "real", "validation": "real"}
        and dependencies.get("all_real") is True
        and dependencies.get("uses_provisional") is False
    )

    # I1: simulador y generador de obstaculos reales.
    shape = (6, 7, 8)
    field = central_hot_region(shape, 0.001, 20.0, 80.0, (0.002, 0.002, 0.002))
    mask = np.zeros(shape, dtype=bool)
    mask[0, 0, 0] = True
    sim_a = HeatSimulator(field, mask, 0.001, 0.001, 0.00011625)
    sim_b = HeatSimulator(field, mask, 0.001, 0.001, 0.00011625)
    sim_a.step(2)
    sim_b.step(1)
    sim_b.step(1)
    i1_ok = (
        sim_a.get_time() == 0.002
        and sim_a.get_temperature().shape == shape
        and np.array_equal(sim_a.get_temperature(), sim_b.get_temperature())
        and np.array_equal(sim_a.get_obstacles(), mask)
        and mask[0, 0, 0]
        and np.all(np.isfinite(sim_a.get_temperature()))
    )
    protected = np.zeros(shape, dtype=bool)
    protected[2, 2, 2] = True
    obs_r1 = generate_obstacles(shape, 0.20, "random", seed=42, protected_region=protected)
    obs_r2 = generate_obstacles(shape, 0.20, "random", seed=42, protected_region=protected)
    obs_o1 = generate_obstacles(shape, 0.20, "ordered", seed=None)
    obs_o2 = generate_obstacles(shape, 0.20, "ordered", seed=99)
    obs_g1 = generate_obstacles(shape, 0.20, "grouped", seed=42, protected_region=protected)
    obs_g2 = generate_obstacles(shape, 0.20, "grouped", seed=42, protected_region=protected)
    obstacles_ok = (
        np.array_equal(obs_r1, obs_r2)
        and np.array_equal(obs_o1, obs_o2)
        and np.array_equal(obs_g1, obs_g2)
        and not obs_r1[protected].any()
        and not obs_g1[protected].any()
        and obs_r1.dtype == np.bool_
    )

    # I2: validacion real sobre demo y configuracion invalida.
    baseline_demo = json.loads((DEMO_DIR / "baseline.json").read_text(encoding="utf-8"))
    invalid = copy.deepcopy(baseline_demo)
    invalid["simulation"]["dt"] = 0.01
    validation_valid = validate_config(baseline_demo)
    validation_invalid = validate_config(invalid)
    i2_ok = validation_valid.get("valid") is True and validation_invalid.get("valid") is False

    # I3: metricas reales sobre campo uniforme.
    uniform = np.full((5, 5, 5), 20.0, dtype=np.float64)
    free_mask = np.zeros((5, 5, 5), dtype=bool)
    metrics_ok = (
        abs(mean_temperature(uniform, free_mask) - 20.0) < 1e-12
        and abs(temperature_variance(uniform, free_mask)) < 1e-12
        and hasattr(MetricsTracker, "from_config")
    )

    # I5: compatibilidad con resultados reales existentes en directorio temporal.
    pilot_dir = ROOT / "results" / "pilot_real"
    loaded = load_results(pilot_dir)
    with tempfile.TemporaryDirectory() as tmp:
        tables = generate_comparison_tables(loaded["summary"], output_dir=tmp)
        figures = generate_comparison_plots(
            loaded["summary"], loaded["timeseries"], Path(tmp) / "figures"
        )
        stats = calculate_statistics(loaded["summary"])
        figures_exist = all(Path(path).is_file() for path in figures)
    i5_ok = (
        len(loaded["summary"]) == 7
        and not loaded["timeseries"].empty
        and not stats.empty
        and {"scenario_summary", "by_distribution", "by_density", "homogenization_proportion"}
        <= set(tables)
        and len(figures) == 7
        and figures_exist
    )

    return {
        "dependencies": dependencies,
        "all_real": all_real,
        "i1": {
            "passed": bool(i1_ok and obstacles_ok),
            "simulator_step": bool(i1_ok),
            "obstacles_reproducible": bool(obstacles_ok),
        },
        "i2": {
            "passed": bool(i2_ok),
            "valid_demo": validation_valid.get("valid"),
            "invalid_dt_rejected": validation_invalid.get("valid") is False,
            "errors_invalid": validation_invalid.get("errors", []),
        },
        "i3": {"passed": bool(metrics_ok)},
        "i5": {
            "passed": bool(i5_ok),
            "pilot_real_summary_rows": int(len(loaded["summary"])),
            "pilot_real_timeseries_rows": int(len(loaded["timeseries"])),
            "tables": sorted(tables),
            "figures": [Path(path).name for path in figures],
        },
    }


def _check_demo_configs() -> list[dict[str, Any]]:
    from experimentation.configuration import load_config
    from simulation import HeatSimulator
    from validation import validate_config

    plan = json.loads((ROOT / "configs" / "experiment_plan.json").read_text(encoding="utf-8"))
    base = plan["base"]
    shared_sections = (
        "domain",
        "physics",
        "simulation",
        "initial_conditions",
        "evaluation",
    )
    results: list[dict[str, Any]] = []
    for name, (filename, distribution, density, seed) in DEMO_FILES.items():
        path = DEMO_DIR / filename
        config = load_config(path)
        validation = validate_config(config)
        shared_match = all(config.get(section) == base.get(section) for section in shared_sections)
        obstacles = config.get("obstacles", {})
        basic = (
            validation.get("valid") is True
            and shared_match
            and obstacles.get("distribution") == distribution
            and abs(float(obstacles.get("density", -1.0)) - density) < 1e-12
            and obstacles.get("seed") == seed
            and obstacles.get("protect_hot_region") is True
        )
        simulator = HeatSimulator.from_config(config)
        mask = simulator.get_obstacles()
        total = int(mask.size)
        hot = config["initial_conditions"]["hot_region_size"]
        dx = config["domain"]["domain_size"][0] / config["domain"]["grid_shape"][0]
        protected_count = 1
        for size in hot:
            protected_count *= max(1, int(round(float(size) / dx)))
        allowed = total - protected_count
        expected_blocked = 0 if distribution == "none" else min(
            int(round(density * total)), allowed
        )
        blocked = int(mask.sum())
        reproducible = True
        if distribution != "none":
            other = HeatSimulator.from_config(copy.deepcopy(config)).get_obstacles()
            reproducible = bool(np.array_equal(mask, other))
        results.append(
            {
                "name": name,
                "file": str(path.relative_to(ROOT)),
                "run_id": config.get("run_id"),
                "distribution": distribution,
                "density_requested": density,
                "seed": seed,
                "valid": bool(basic),
                "shared_conditions_match_official_plan": bool(shared_match),
                "blocked_cells": blocked,
                "expected_blocked_cells": expected_blocked,
                "density_actual": blocked / total if total else 0.0,
                "reproducible": reproducible,
                "validation_errors": validation.get("errors", []),
                "validation_warnings": validation.get("warnings", []),
            }
        )
    return results


def _check_gui_demo_scenarios() -> dict[str, Any]:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    os.environ.setdefault("PYVISTA_OFF_SCREEN", "true")
    try:
        from PySide6.QtWidgets import QApplication
        import pyvista as pv
    except ImportError as exc:
        return {
            "executed": False,
            "reason": f"Dependencias GUI no disponibles: {exc}",
            "scenarios": [],
        }
    pv.OFF_SCREEN = True
    app = QApplication.instance() or QApplication([])

    from experimentation.configuration import load_config
    from gui.controller import GuiController
    from gui.window import MainWindow

    scenario_results: list[dict[str, Any]] = []
    for name, (filename, _distribution, _density, _seed) in DEMO_FILES.items():
        config = load_config(DEMO_DIR / filename)
        controller = GuiController(config=config)
        window = MainWindow(
            controller=controller,
            compute_interval_ms=1000000,
            render_interval_ms=1000000,
        )
        window.show()
        app.processEvents()
        prepared = window.prepare_simulation()
        app.processEvents()
        session = controller.session
        viewer = window.visualization_panel.viewer if window.visualization_panel else None
        metrics = controller.metrics_snapshot()
        step_result = 0
        if prepared.get("ok") and session is not None:
            window.simulation_panel.step_button.click()
            app.processEvents()
            step_result = session.get_iteration()
        scenario_results.append(
            {
                "name": name,
                "run_id": config.get("run_id"),
                "prepared": bool(prepared.get("ok")),
                "state": controller.state,
                "uses_provisional": bool(session.uses_provisional) if session else None,
                "all_real": bool(session.dependency_info.get("all_real")) if session else None,
                "viewer_initialized": bool(viewer.is_initialized) if viewer else False,
                "viewer_field_cells": (
                    int(viewer.field_mesh.n_cells)
                    if viewer is not None and viewer.field_mesh is not None
                    else None
                ),
                "viewer_obstacle_cells": (
                    int(viewer.obstacle_mesh.n_cells)
                    if viewer is not None and viewer.obstacle_mesh is not None
                    else 0
                ),
                "temperature_range": (
                    list(viewer.temperature_range)
                    if viewer is not None and viewer.temperature_range
                    else None
                ),
                "scalar_bar_present": bool(viewer.scalar_bar_actor is not None) if viewer else False,
                "initial_variance": metrics.get("temperature_variance"),
                "initial_gradient": metrics.get("thermal_gradient"),
                "manual_step_iteration": step_result,
                "errors": prepared.get("error"),
            }
        )
        window.close()
        window.deleteLater()
        app.processEvents()
        del window, controller, session, viewer
        gc.collect()
        app.processEvents()
    return {"executed": True, "scenarios": scenario_results}


def _wait_until(app, predicate, timeout_s: float = 30.0) -> bool:
    deadline = time.monotonic() + timeout_s
    while not predicate() and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.002)
    return bool(predicate())


def _check_end_to_end() -> dict[str, Any]:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    os.environ.setdefault("PYVISTA_OFF_SCREEN", "true")
    from experimentation import run_experiment
    from experimentation.configuration import load_config
    from analysis import (
        calculate_statistics,
        generate_comparison_plots,
        generate_comparison_tables,
        load_results,
    )

    config = load_config(DEMO_DIR / "baseline.json")
    # 1) Referencia terminal con componentes reales (misma configuracion demo).
    terminal = run_experiment(copy.deepcopy(config))
    if terminal["summary"]["status"] != "completed":
        return {
            "executed": False,
            "error": f"run_experiment fallo: {terminal.get('error')}",
        }

    try:
        from PySide6.QtWidgets import QApplication
        import pyvista as pv
    except ImportError as exc:
        return {"executed": False, "error": f"Dependencias GUI no disponibles: {exc}"}

    pv.OFF_SCREEN = True
    app = QApplication.instance() or QApplication([])
    from gui.controller import GuiController
    from gui.window import MainWindow

    controller = GuiController(config=copy.deepcopy(config))
    window = MainWindow(
        controller=controller,
        compute_interval_ms=10,
        render_interval_ms=50,
        graph_interval_s=0.25,
    )
    window.show()
    app.processEvents()
    prepared = window.prepare_simulation()
    app.processEvents()
    if not prepared.get("ok"):
        return {"executed": False, "error": prepared.get("error")}

    # Ejecucion interactiva GUI con temporizadores reales a velocidad 4x.
    window.simulation_panel.speed_combo.setCurrentIndex(
        window.simulation_panel.speed_combo.findData(4.0)
    )
    app.processEvents()
    window.simulation_panel.start_button.click()
    finished = _wait_until(
        app, lambda: controller.state == "finished", timeout_s=30.0
    )
    app.processEvents()
    if not finished:
        window.close()
        return {
            "executed": False,
            "error": f"La GUI no finalizo a tiempo; estado={controller.state}",
        }

    interactive = controller.session.get_results()
    equivalence = {
        "config_equal": interactive["config"] == terminal["config"],
        "summary_equal": interactive["summary"] == terminal["summary"],
        "timeseries_equal": interactive["timeseries"] == terminal["timeseries"],
        "snapshots_equal": all(
            np.array_equal(interactive["snapshots"][key], terminal["snapshots"][key])
            for key in ("temperature", "mask", "times", "iterations")
        ),
    }

    with tempfile.TemporaryDirectory() as tmp:
        output_dir = Path(tmp) / "demo_baseline_interactive"
        exported = window.export_results_to(output_dir)
        app.processEvents()
        export_ok = exported is not None and all(Path(p).exists() for p in exported.values())
        metadata = (
            json.loads((output_dir / "metadata.json").read_text(encoding="utf-8"))
            if export_ok
            else {}
        )
        i5_ok = False
        i5_details: dict[str, Any] = {}
        if export_ok:
            loaded = load_results(output_dir)
            with tempfile.TemporaryDirectory() as analysis_tmp:
                stats = calculate_statistics(loaded["summary"])
                tables = generate_comparison_tables(
                    loaded["summary"], output_dir=analysis_tmp
                )
                figures = generate_comparison_plots(
                    loaded["summary"],
                    loaded["timeseries"],
                    Path(analysis_tmp) / "figures",
                )
            i5_ok = (
                len(loaded["summary"]) == 1
                and len(loaded["timeseries"]) == 2001
                and not stats.empty
                and "scenario_summary" in tables
                and len(figures) == 7
            )
            i5_details = {
                "summary_rows": int(len(loaded["summary"])),
                "timeseries_rows": int(len(loaded["timeseries"])),
                "configurations": len(loaded["configurations"] or []),
                "tables": sorted(tables),
                "figures_count": len(figures),
            }

    result = {
        "executed": True,
        "config": "configs/demo/baseline.json",
        "gui_finished": bool(finished),
        "terminal_status": terminal["summary"]["status"],
        "gui_status": controller.state,
        "final_time": controller.session.get_time(),
        "final_iteration": controller.session.get_iteration(),
        "numerical_equivalence": equivalence,
        "numerical_equivalence_passed": all(equivalence.values()),
        "export": {
            "passed": bool(export_ok),
            "metadata_origin": metadata.get("origin"),
            "execution_mode": metadata.get("execution_mode"),
            "interactive": metadata.get("interactive"),
            "source": metadata.get("source"),
            "uses_provisional": metadata.get("uses_provisional"),
            "all_real": metadata.get("all_real"),
            "notes": metadata.get("notes"),
        },
        "i5_load_and_analysis": {"passed": bool(i5_ok), **i5_details},
    }
    window.close()
    window.deleteLater()
    app.processEvents()
    del window, controller
    gc.collect()
    app.processEvents()
    return result


def _check_existing_results() -> dict[str, Any]:
    from analysis import load_results
    from experimentation import run_preflight
    from metrics import mean_thermal_gradient, temperature_variance
    from simulation import HeatSimulator

    pilot_dir = ROOT / "results" / "pilot_real"
    loaded = load_results(pilot_dir)
    metadata = loaded["metadata"] or {}
    summary = loaded["summary"]
    configurations = loaded["configurations"] or []
    configs_by_id = {config["run_id"]: config for config in configurations}

    snapshot_checks: list[dict[str, Any]] = []
    all_consistent = True
    baseline_consistency: dict[str, Any] = {}
    for run_id in summary["run_id"].astype(str).tolist():
        config = configs_by_id.get(run_id)
        snap_path = pilot_dir / "snapshots" / f"{run_id}.npz"
        consistent = config is not None and snap_path.is_file()
        details: dict[str, Any] = {"run_id": run_id, "snapshot": snap_path.is_file()}
        if consistent:
            with np.load(snap_path) as data:
                temperature = data["temperature"]
                mask = data["mask"]
                times = data["times"]
                iterations = data["iterations"]
            simulator = HeatSimulator.from_config(config)
            initial_equal = bool(
                np.array_equal(temperature[0], simulator.get_temperature())
                and np.array_equal(mask, simulator.get_obstacles())
            )
            ordered = bool(
                np.all(np.diff(times) >= 0)
                and np.all(np.diff(iterations) >= 0)
                and int(iterations[0]) == 0
            )
            details.update(
                {
                    "initial_state_matches_current_i1": initial_equal,
                    "time_iteration_monotonic": ordered,
                    "snapshots": int(temperature.shape[0]),
                }
            )
            if run_id == "baseline":
                final_temperature = temperature[-1]
                row = summary.loc[summary["run_id"].astype(str) == "baseline"].iloc[0]
                final_variance = temperature_variance(final_temperature, mask)
                final_gradient = mean_thermal_gradient(
                    final_temperature,
                    mask,
                    config["domain"]["domain_size"][0] / config["domain"]["grid_shape"][0],
                )
                baseline_consistency = {
                    "initial_state_matches_current_i1": initial_equal,
                    "final_variance_matches_current_i3": bool(
                        abs(final_variance - float(row["final_variance"])) < 1e-9
                    ),
                    "final_gradient_matches_current_i3": bool(
                        abs(final_gradient - float(row["final_gradient"])) < 1e-6
                    ),
                }
                consistent = consistent and initial_equal and ordered and all(
                    baseline_consistency.values()
                )
            else:
                consistent = consistent and initial_equal and ordered
        if not consistent:
            all_consistent = False
        snapshot_checks.append(details)

    # Plan oficial de 45 configuraciones: preflight sin ejecutar las 45.
    plan_path = ROOT / "configs" / "experiment_plan.json"
    preflight = run_preflight(
        plan_path,
        mode="official",
        results_dir=pilot_dir if pilot_dir.is_dir() else None,
    )
    summary_status = preflight.get("summary", {})
    blocking = preflight.get("blocking_checks", [])
    warnings = [
        {
            "id": check.get("id"),
            "evidence": check.get("evidence"),
        }
        for check in preflight.get("checks", [])
        if check.get("status") == "WARNING"
    ]

    # Buscar un lote oficial de 45 resultados ya exportado (no se genera aqui).
    official_batch_dirs: list[str] = []
    for candidate in [ROOT / "results" / "official", ROOT / "results" / "experiments" / "real"]:
        if not candidate.is_dir():
            continue
        for summary_file in candidate.rglob("summary.csv"):
            try:
                header_and_rows = summary_file.read_text(encoding="utf-8").splitlines()
                row_count = max(0, len(header_and_rows) - 1)
            except OSError:
                continue
            if row_count == 45:
                official_batch_dirs.append(str(summary_file.parent.relative_to(ROOT)))
    official_batch_present = bool(official_batch_dirs)
    status = "completed" if official_batch_present else "not_executed_in_repository"

    return {
        "pilot_real": {
            "path": "results/pilot_real",
            "summary_rows": int(len(summary)),
            "timeseries_rows": int(len(loaded["timeseries"])),
            "configurations": len(configurations),
            "metadata_origin": metadata.get("origin"),
            "uses_provisional": metadata.get("uses_provisional"),
            "all_real": metadata.get("all_real"),
            "statuses": sorted(set(summary["status"].astype(str))),
            "consistent_with_current_modules": bool(all_consistent),
            "baseline_consistency": baseline_consistency,
            "snapshot_checks": snapshot_checks,
        },
        "official_45_batch": {
            "status": status,
            "present": official_batch_present,
            "directories": official_batch_dirs,
            "plan_preflight_decision": preflight.get("decision"),
            "preflight_summary": summary_status,
            "blocking_checks": blocking,
            "warnings": warnings,
            "dependencies": preflight.get("dependencies"),
            "note": (
                "El plan oficial de 45 ejecuciones se valida con el preflight; "
                "no se ejecutaron las 45 simulaciones en esta etapa."
            ),
        },
        "scientific_results_remain_valid": bool(
            all_consistent
            and metadata.get("origin") == "experimental"
            and metadata.get("uses_provisional") is False
            and metadata.get("all_real") is True
            and preflight.get("decision") == "READY"
        ),
    }


def _run_test_suite() -> dict[str, Any]:
    completed = subprocess.run(
        [sys.executable, "-m", "pytest", "-q"],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        timeout=600,
        check=False,
    )
    tail_lines = [line for line in completed.stdout.splitlines() if line.strip()][-3:]
    return {
        "executed": True,
        "returncode": completed.returncode,
        "passed": completed.returncode == 0,
        "summary": " | ".join(tail_lines),
    }


def _check_clean_environment() -> dict[str, Any]:
    """Instala el proyecto en un venv limpio y ejecuta importaciones y CLI."""
    base = Path(tempfile.mkdtemp(prefix="heat_diffusion_clean_"))
    venv_dir = base / "venv"
    result: dict[str, Any] = {
        "executed": True,
        "passed": False,
        "install_command": 'python -m pip install -e ".[dev,gui]"',
        "steps": {},
    }
    try:
        create = subprocess.run(
            [sys.executable, "-m", "venv", str(venv_dir)],
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
        result["steps"]["venv_created"] = create.returncode == 0
        if create.returncode != 0:
            result["stderr"] = create.stderr
            return result
        python = (
            venv_dir / "Scripts" / "python.exe"
            if os.name == "nt"
            else venv_dir / "bin" / "python"
        )
        install = subprocess.run(
            [str(python), "-m", "pip", "install", "--quiet", "-e", ".[dev,gui]"],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=600,
            check=False,
        )
        result["steps"]["install_ok"] = install.returncode == 0
        if install.returncode != 0:
            result["stderr"] = (install.stderr or "")[-2000:]
            return result
        imports = subprocess.run(
            [
                str(python),
                "-c",
                (
                    "import simulation, validation, metrics, experimentation, analysis, gui; "
                    "import PySide6, pyvista, pyvistaqt; print('IMPORTS_OK')"
                ),
            ],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
        result["steps"]["imports_ok"] = (
            imports.returncode == 0 and "IMPORTS_OK" in imports.stdout
        )
        if imports.returncode != 0:
            result["stderr"] = (imports.stderr or "")[-2000:]
            return result
        smoke_dir = base / "cli_smoke"
        cli = subprocess.run(
            [
                str(python),
                "-m",
                "experimentation",
                "--config",
                "configs/demo/baseline.json",
                "--output",
                str(smoke_dir),
            ],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=300,
            check=False,
        )
        result["steps"]["cli_experiment_ok"] = cli.returncode == 0
        if cli.returncode != 0:
            result["stderr"] = (cli.stderr or cli.stdout or "")[-2000:]
            return result
        i5 = subprocess.run(
            [
                str(python),
                "-c",
                (
                    "import sys; sys.path.insert(0, 'src'); from analysis import load_results; "
                    f"data = load_results(r'{smoke_dir}'); "
                    "assert len(data['summary']) == 1; print('CLI_I5_OK')"
                ),
            ],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
        result["steps"]["i5_reads_clean_export"] = (
            i5.returncode == 0 and "CLI_I5_OK" in i5.stdout
        )
        result["passed"] = all(result["steps"].values())
        return result
    finally:
        shutil.rmtree(base, ignore_errors=True)


def build_report(
    *, run_tests: bool = False, check_clean_env: bool = False
) -> dict[str, Any]:
    modules = _check_real_modules()
    demo = _check_demo_configs()
    gui_demo = _check_gui_demo_scenarios()
    e2e = _check_end_to_end()
    existing = _check_existing_results()
    terminal_imports = _terminal_import_check()
    dependencies = _project_dependencies()
    tests = _run_test_suite() if run_tests else {"executed": False}
    clean_environment = (
        _check_clean_environment()
        if check_clean_env
        else {"executed": False, "passed": None}
    )

    demo_ok = all(
        item["valid"]
        and item["reproducible"]
        and item["blocked_cells"] == item["expected_blocked_cells"]
        for item in demo
    )
    gui_demo_ok = bool(gui_demo.get("executed")) and all(
        item["prepared"]
        and item["uses_provisional"] is False
        and item["all_real"] is True
        and item["viewer_initialized"]
        and item["manual_step_iteration"] == 1
        for item in gui_demo.get("scenarios", [])
    )
    e2e_ok = bool(
        e2e.get("executed")
        and e2e.get("numerical_equivalence_passed")
        and e2e.get("export", {}).get("passed")
        and e2e.get("export", {}).get("execution_mode") == "interactive"
        and e2e.get("export", {}).get("uses_provisional") is False
        and e2e.get("export", {}).get("all_real") is True
        and e2e.get("i5_load_and_analysis", {}).get("passed")
    )
    modules_ok = all(
        modules.get(key, {}).get("passed")
        for key in ("i1", "i2", "i3", "i5")
    ) and modules.get("all_real")
    clean_env_ok = (
        clean_environment.get("passed") is not False
        if clean_environment.get("executed")
        else True
    )
    integration_ok = bool(
        modules_ok
        and demo_ok
        and gui_demo_ok
        and e2e_ok
        and terminal_imports.get("passed")
        and existing.get("scientific_results_remain_valid")
        and clean_env_ok
    )
    blocking: list[str] = []
    if not modules_ok:
        blocking.append("Modulos cientificos reales I1/I2/I3/I5 no superaron las comprobaciones.")
    if not demo_ok:
        blocking.append("Configuraciones de demostracion invalidas o no reproducibles.")
    if not gui_demo_ok:
        blocking.append("Escenarios demo no preparados correctamente en la GUI con componentes reales.")
    if not e2e_ok:
        blocking.append("Flujo extremo a extremo GUI/terminal/exportacion/I5 no superado.")
    if not terminal_imports.get("passed"):
        blocking.append("La ejecucion por terminal importa bibliotecas graficas o falla.")
    if not existing.get("scientific_results_remain_valid"):
        blocking.append("Resultados experimentales existentes no consistentes con los modulos actuales.")
    if not clean_env_ok:
        blocking.append("La instalacion/ejecucion en un entorno virtual limpio no fue superada.")
    preflight_decision = existing["official_45_batch"]["plan_preflight_decision"]
    if preflight_decision != "READY":
        blocking.append(f"Preflight del plan oficial no READY: {preflight_decision}.")

    decision = "READY" if integration_ok and not blocking else "NOT_READY"
    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "version": "I4 V0.9",
        "decision": decision,
        "blocking_checks": blocking,
        "environment": {
            "platform": platform.platform(),
            "python": sys.version,
            "processor": platform.processor(),
        },
        "dependencies_declared": dependencies,
        "terminal_isolation": terminal_imports,
        "clean_environment": clean_environment,
        "real_modules": modules,
        "demo_scenarios": demo,
        "gui_demo_scenarios": gui_demo,
        "end_to_end": e2e,
        "existing_results_and_official_batch": existing,
        "tests": tests,
        "manual_graphical_check": {
            "status": "not_performed_in_automated_environment",
            "note": (
                "La verificacion automatizada se ejecuta en modo offscreen. "
                "Antes de la presentacion se recomienda la comprobacion visual "
                "descrita en docs/demonstration.md; no se declara superada aqui."
            ),
        },
        "limitations_pending_v1": [
            "Lote oficial de 45 simulaciones no ejecutado en esta etapa (solo preflight READY y piloto real de 7 configuraciones).",
            "Comprobacion visual manual en pantalla real pendiente de realizar antes de exponer.",
            "En mallas 100^3 cada paso cientifico tarda ~0.17-0.21 s; usar <=50^3 para interaccion fluida.",
            "La edicion de parametros internos (dx, dt, difusividad, temperaturas, region caliente, umbrales) sigue realizandose en JSON.",
            "Sin ejecucion grafica de lotes experimentales (permanece en la CLI).",
        ],
        "evidences": [
            "tests/test_controller.py, tests/test_gui.py, tests/test_visualization.py, tests/test_integration.py, tests/test_preflight.py",
            "results/gui_benchmarks/README.md",
            "docs/demonstration.md",
            "configs/demo/README.md",
            "results/readiness/readiness_report.json",
            "results/pilot_real/ y results/analysis/",
        ],
    }
    return _jsonable(report)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_REPORT,
        help="Ruta del informe final de integracion.",
    )
    parser.add_argument(
        "--run-tests",
        action="store_true",
        help="Ejecuta tambien python -m pytest -q y registra el resultado.",
    )
    parser.add_argument(
        "--check-clean-env",
        action="store_true",
        help="Crea un venv temporal, instala .[dev,gui] y prueba importaciones/CLI.",
    )
    args = parser.parse_args(argv)
    report = build_report(
        run_tests=args.run_tests, check_clean_env=args.check_clean_env
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(report, ensure_ascii=False, indent=2, default=str) + "\n",
        encoding="utf-8",
    )
    print(f"Decision final: {report['decision']}")
    print(f"Informe final: {args.output}")
    if report["blocking_checks"]:
        for item in report["blocking_checks"]:
            print(f"BLOQUEO: {item}")
    return 0 if report["decision"] == "READY" else 1


if __name__ == "__main__":
    raise SystemExit(main())
