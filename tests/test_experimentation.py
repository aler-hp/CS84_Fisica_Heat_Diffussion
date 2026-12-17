"""Pruebas de expansion del plan experimental, ejecucion provisional y exportacion (I4)."""

from __future__ import annotations

import copy
import csv
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from experimentation import (
    SNAPSHOT_KEYS,
    SUMMARY_COLUMNS,
    TIMESERIES_COLUMNS,
    expand_experiment_plan,
    export_results,
    launch,
    run_experiment,
    run_experiment_batch,
)
from mock_metrics import MockMetricsTracker
from mock_simulator import MockHeatSimulator
from mock_validation import mock_validate_config
from validation import validate_config


def _mock_components():
    return {
        "simulator_cls": MockHeatSimulator,
        "tracker_cls": MockMetricsTracker,
        "validate_fn": mock_validate_config,
    }


# ---------------------------------------------------------------------------
# Expansion del plan maestro
# ---------------------------------------------------------------------------


def test_expand_plan_generates_exactly_45_unique_configurations(configs_dir, load_json):
    plan = load_json(configs_dir / "experiment_plan.json")
    configs = expand_experiment_plan(plan)

    assert isinstance(configs, list)
    assert len(configs) == 45
    run_ids = [config["run_id"] for config in configs]
    assert len(set(run_ids)) == 45
    assert all(isinstance(run_id, str) and run_id for run_id in run_ids)

    # 13 escenarios distintos: caso base + 4 densidades x 3 distribuciones.
    scenarios = {
        (config["obstacles"]["distribution"], config["obstacles"]["density"])
        for config in configs
    }
    assert len(scenarios) == 13
    assert ("none", 0.0) in scenarios

    # Recuento por distribucion: 1 base, 20 random, 4 ordered, 20 grouped.
    counts: dict[str, int] = {}
    for config in configs:
        distribution = config["obstacles"]["distribution"]
        counts[distribution] = counts.get(distribution, 0) + 1
    assert counts == {"none": 1, "random": 20, "ordered": 4, "grouped": 20}

    # Cada densidad tiene 5 random + 1 ordered + 5 grouped = 11 ejecuciones.
    by_density: dict[float, list[dict]] = {}
    for config in configs:
        density = config["obstacles"]["density"]
        by_density.setdefault(density, []).append(config)
    assert set(by_density) == {0.0, 0.05, 0.10, 0.20, 0.30}
    assert len(by_density[0.0]) == 1
    for density in (0.05, 0.10, 0.20, 0.30):
        group = by_density[density]
        assert len(group) == 11
        dists = [c["obstacles"]["distribution"] for c in group]
        assert dists.count("random") == 5
        assert dists.count("ordered") == 1
        assert dists.count("grouped") == 5
        for stochastic in ("random", "grouped"):
            seeds = sorted(
                c["obstacles"]["seed"]
                for c in group
                if c["obstacles"]["distribution"] == stochastic
            )
            assert seeds == [42, 43, 44, 45, 46]
        ordered = [c for c in group if c["obstacles"]["distribution"] == "ordered"]
        assert ordered[0]["obstacles"]["seed"] is None
        assert ordered[0]["run_id"] == f"ordered_{int(round(density * 100)):02d}"


def test_expanded_configurations_match_input_contract_and_validate(configs_dir, contracts_dir, load_json):
    plan = load_json(configs_dir / "experiment_plan.json")
    input_example = load_json(contracts_dir / "input_example.json")
    configs = expand_experiment_plan(plan)

    expected_keys = list(input_example.keys())
    for config in configs:
        assert list(config.keys()) == expected_keys
        assert config["schema_version"] == "1.0"
        assert config["obstacles"]["protect_hot_region"] is True
        result = validate_config(config)
        assert result["valid"] is True, (config["run_id"], result["errors"])

    random_20 = [c for c in configs if c["run_id"] == "random_20_seed42"]
    assert len(random_20) == 1
    assert random_20[0] == input_example


def test_expansion_does_not_mutate_plan(configs_dir, load_json):
    plan = load_json(configs_dir / "experiment_plan.json")
    before = copy.deepcopy(plan)
    expand_experiment_plan(plan)
    assert plan == before


def test_expansion_rejects_inconsistent_design(configs_dir, load_json):
    plan = load_json(configs_dir / "experiment_plan.json")

    bad = copy.deepcopy(plan)
    bad["design"]["distributions"][0]["repetitions"] = 4
    with pytest.raises(ValueError):
        expand_experiment_plan(bad)

    duplicate = copy.deepcopy(plan)
    duplicate["design"]["densities"] = [0.10, 0.10]
    with pytest.raises(ValueError):
        expand_experiment_plan(duplicate)

    bad_dist = copy.deepcopy(plan)
    bad_dist["design"]["distributions"][0]["name"] = "desconocida"
    with pytest.raises(ValueError):
        expand_experiment_plan(bad_dist)

    with pytest.raises(ValueError):
        expand_experiment_plan({"base": {}})


# ---------------------------------------------------------------------------
# Ejecucion provisional con mocks y exportacion
# ---------------------------------------------------------------------------


def test_run_experiment_pilot_with_mocks(configs_dir, load_json):
    config = load_json(configs_dir / "pilot.json")
    result = run_experiment(config, **_mock_components())

    assert set(result) == {"config", "summary", "timeseries", "snapshots"}
    summary = result["summary"]
    assert summary["status"] == "completed"
    assert summary["run_id"] == "pilot_random_20_seed42"
    assert summary["distribution"] == "random"
    assert summary["density_requested"] == pytest.approx(0.20)
    assert summary["density_actual"] == pytest.approx(0.20, abs=0.02)
    assert summary["seed"] == 42
    assert (summary["nx"], summary["ny"], summary["nz"]) == (9, 9, 9)
    assert summary["final_time"] == pytest.approx(0.05)
    assert summary["initial_variance"] > summary["final_variance"] > 0.0
    assert isinstance(summary["homogenized"], bool)
    # El piloto tiene effective_diffusivity_fit_window = null: no se estima D_eff.
    assert summary["effective_diffusivity"] is None
    assert summary["effective_diffusivity_r2"] is None
    assert set(summary) == set(SUMMARY_COLUMNS)

    history = result["timeseries"]
    assert len(history) == 51  # estado inicial + 50 pasos con intervalo 1
    assert history[0]["iteration"] == 0
    assert history[0]["time"] == 0.0
    assert history[-1]["iteration"] == 50
    assert history[-1]["time"] == pytest.approx(0.05)
    assert set(history[0]) == set(TIMESERIES_COLUMNS)

    snapshots = result["snapshots"]
    assert snapshots is not None
    assert set(snapshots) == set(SNAPSHOT_KEYS)
    assert snapshots["temperature"].shape == (6, 9, 9, 9)
    assert snapshots["temperature"].dtype == np.float64
    assert snapshots["mask"].shape == (9, 9, 9)
    assert snapshots["mask"].dtype == np.bool_
    assert snapshots["times"].shape == (6,)
    assert snapshots["iterations"].tolist() == [0, 10, 20, 30, 40, 50]
    assert snapshots["mask"].sum() > 0


def test_simulator_and_tracker_reset_with_mocks(configs_dir, load_json):
    config = load_json(configs_dir / "pilot.json")
    sim = MockHeatSimulator.from_config(config)
    initial = sim.get_temperature()
    initial_mask = sim.get_obstacles()
    sim.step(3)
    sim.reset()
    assert sim.get_time() == 0.0
    np.testing.assert_array_equal(sim.get_temperature(), initial)
    np.testing.assert_array_equal(sim.get_obstacles(), initial_mask)

    tracker = MockMetricsTracker.from_config(config, initial_mask)
    tracker.update(initial, 0.0)
    tracker.update(initial, 0.001)
    assert len(tracker.get_history()) == 2
    tracker.reset()
    assert tracker.get_history() == []


def test_mock_metrics_tracker_only_estimates_deff_with_fit_window(configs_dir, load_json):
    import numpy as np

    config = load_json(configs_dir / "pilot.json")
    sim = MockHeatSimulator.from_config(config)
    mask = sim.get_obstacles()
    T = sim.get_temperature()

    without_window = MockMetricsTracker.from_config(config, mask)
    for t in (0.0, 0.001, 0.002):
        without_window.update(T, t)
    summary = without_window.get_summary()
    assert summary["effective_diffusivity"] is None
    assert summary["effective_diffusivity_r2"] is None

    with_window = copy.deepcopy(config)
    with_window["evaluation"]["effective_diffusivity_fit_window"] = [0.0, 0.002]
    tracker = MockMetricsTracker.from_config(with_window, mask)
    for t in (0.0, 0.001, 0.002):
        tracker.update(T, t)
    summary = tracker.get_summary()
    assert summary["effective_diffusivity"] == pytest.approx(0.000105)
    assert summary["effective_diffusivity_r2"] == pytest.approx(0.97)


def test_run_experiment_invalid_config_returns_failed_status(configs_dir, load_json):
    config = load_json(configs_dir / "pilot.json")

    def rejecting_validator(_config):
        return {
            "valid": False,
            "errors": ["error de prueba"],
            "warnings": [],
            "derived_parameters": {},
        }

    result = run_experiment(
        config,
        simulator_cls=MockHeatSimulator,
        tracker_cls=MockMetricsTracker,
        validate_fn=rejecting_validator,
    )
    assert result["summary"]["status"] == "failed"
    assert result["timeseries"] == []
    assert result["snapshots"] is None
    assert "error de prueba" in result["error"]
    assert result["summary"]["run_id"] == "pilot_random_20_seed42"


def test_export_failed_result_has_no_snapshot_and_empty_timeseries(configs_dir, load_json, tmp_path):
    config = load_json(configs_dir / "pilot.json")

    def rejecting_validator(_config):
        return {"valid": False, "errors": ["invalida"], "warnings": [], "derived_parameters": {}}

    failed = run_experiment(
        config,
        simulator_cls=MockHeatSimulator,
        tracker_cls=MockMetricsTracker,
        validate_fn=rejecting_validator,
    )
    output_dir = tmp_path / "failed_export"
    export_results(failed, output_dir, origin="synthetic")

    with (output_dir / "summary.csv").open(encoding="utf-8", newline="") as handle:
        rows = list(csv.reader(handle))
    assert len(rows) == 2
    row = dict(zip(rows[0], rows[1]))
    assert row["status"] == "failed"
    assert row["run_id"] == "pilot_random_20_seed42"
    with (output_dir / "timeseries.csv").open(encoding="utf-8", newline="") as handle:
        ts_rows = list(csv.reader(handle))
    assert ts_rows == [list(TIMESERIES_COLUMNS)]
    assert list((output_dir / "snapshots").glob("*.npz")) == []


def test_export_results_contract(configs_dir, load_json, tmp_path):
    config = load_json(configs_dir / "pilot.json")
    result = run_experiment(config, **_mock_components())
    output_dir = tmp_path / "synthetic_demo"
    paths = export_results(result, output_dir, origin="synthetic")

    assert output_dir.is_dir()
    for name in ("summary.csv", "timeseries.csv", "configurations.json", "metadata.json"):
        assert (output_dir / name).is_file()
    assert (output_dir / "snapshots").is_dir()
    assert paths["summary_csv"] == output_dir / "summary.csv"

    # summary.csv: cabecera exacta y una fila de datos.
    with (output_dir / "summary.csv").open(encoding="utf-8", newline="") as handle:
        rows = list(csv.reader(handle))
    assert tuple(rows[0]) == SUMMARY_COLUMNS
    assert len(rows) == 2
    row = dict(zip(rows[0], rows[1]))
    assert row["run_id"] == "pilot_random_20_seed42"
    assert row["homogenized"] in {"true", "false"}
    assert row["status"] == "completed"
    assert row["seed"] == "42"
    assert row["distribution"] == "random"
    # Campos faltantes vacios (piloto no homogeniza y no tiene ventana de ajuste).
    if not result["summary"]["homogenized"]:
        assert row["homogenization_time"] == ""
    assert row["effective_diffusivity"] == ""
    assert row["effective_diffusivity_r2"] == ""

    # timeseries.csv: cabecera exacta, estado inicial incluido, sin campos vacios.
    with (output_dir / "timeseries.csv").open(encoding="utf-8", newline="") as handle:
        ts_rows = list(csv.reader(handle))
    assert tuple(ts_rows[0]) == TIMESERIES_COLUMNS
    assert len(ts_rows) == 52
    first = dict(zip(ts_rows[0], ts_rows[1]))
    assert first["iteration"] == "0"
    assert float(first["time"]) == 0.0
    assert first["run_id"] == "pilot_random_20_seed42"
    assert all(len(r) == len(TIMESERIES_COLUMNS) for r in ts_rows)

    configurations = json.loads(
        (output_dir / "configurations.json").read_text(encoding="utf-8")
    )
    assert isinstance(configurations, list) and len(configurations) == 1
    assert configurations[0]["run_id"] == "pilot_random_20_seed42"

    metadata = json.loads((output_dir / "metadata.json").read_text(encoding="utf-8"))
    assert metadata["origin"] == "synthetic"
    assert metadata["format_version"] == "1.0"
    assert metadata["result_count"] == 1
    assert "temperature_variance" in metadata["units"]
    assert metadata["units"]["dx"] == "m"

    snapshot_path = output_dir / "snapshots" / "pilot_random_20_seed42.npz"
    assert snapshot_path.is_file()
    with np.load(snapshot_path) as data:
        assert set(data.files) == set(SNAPSHOT_KEYS)
        assert data["temperature"].shape == (6, 9, 9, 9)
        assert data["mask"].shape == (9, 9, 9)
        assert data["mask"].dtype == np.bool_
        assert data["times"].shape == (6,)
        assert data["iterations"].shape == (6,)


def test_export_results_formats_booleans_null_and_missing(configs_dir, load_json, tmp_path):
    config = load_json(configs_dir / "pilot.json")
    result = run_experiment(config, **_mock_components())
    # Forzar campos faltantes y booleanos para comprobar el formato del contrato.
    result["summary"]["homogenized"] = True
    result["summary"]["homogenization_time"] = 0.0125
    result["summary"]["effective_diffusivity"] = None
    result["summary"]["effective_diffusivity_r2"] = None
    result["summary"]["seed"] = None
    export_results([result], tmp_path / "formats", origin="synthetic")

    with (tmp_path / "formats" / "summary.csv").open(encoding="utf-8", newline="") as handle:
        rows = list(csv.reader(handle))
    row = dict(zip(rows[0], rows[1]))
    assert row["homogenized"] == "true"
    assert row["effective_diffusivity"] == ""
    assert row["effective_diffusivity_r2"] == ""
    assert row["seed"] == ""
    raw = (tmp_path / "formats" / "summary.csv").read_text(encoding="utf-8")
    assert "True" not in raw and "False" not in raw
    assert "None" not in raw
    assert "\r" not in raw

    configurations = json.loads(
        (tmp_path / "formats" / "configurations.json").read_text(encoding="utf-8")
    )
    assert configurations[0]["run_id"] == config["run_id"]


def test_export_results_rejects_duplicate_run_ids(configs_dir, load_json, tmp_path):
    config = load_json(configs_dir / "pilot.json")
    result = run_experiment(config, **_mock_components())
    with pytest.raises(ValueError):
        export_results([result, copy.deepcopy(result)], tmp_path / "duplicates")
    # No debe dejar un summary.csv parcial si detecta duplicados.
    assert not (tmp_path / "duplicates" / "summary.csv").exists()


def test_run_experiment_batch_accepts_expanded_list(configs_dir, load_json):
    config = load_json(configs_dir / "pilot.json")
    second = copy.deepcopy(config)
    second["run_id"] = "pilot_random_20_seed43"
    second["obstacles"]["seed"] = 43
    results = run_experiment_batch([config, second], **_mock_components())
    assert len(results) == 2
    assert [r["summary"]["run_id"] for r in results] == [
        "pilot_random_20_seed42",
        "pilot_random_20_seed43",
    ]
    assert all(r["summary"]["status"] == "completed" for r in results)


def test_gui_launch_is_exported_without_importing_pyside6(root):
    # La infraestructura de terminal no debe exigir PySide6 al importar.
    completed = subprocess.run(
        [
            sys.executable,
            "-c",
            (
                "import sys; sys.path.insert(0, 'src'); "
                "import experimentation; "
                "assert callable(experimentation.launch); "
                "assert 'PySide6' not in sys.modules"
            ),
        ],
        cwd=str(root),
        capture_output=True,
        text=True,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr


def test_app_entrypoint_exposes_launch(root):
    import importlib.util

    spec = importlib.util.spec_from_file_location("app_entry", root / "app.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert callable(module.launch)
    import inspect

    assert "argv" in inspect.signature(module.launch).parameters
