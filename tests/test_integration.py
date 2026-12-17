"""Pruebas de integracion de la infraestructura del repositorio."""

from __future__ import annotations

import copy
import csv
import importlib
import json
import subprocess
import sys

import numpy as np
import pandas as pd
import pytest

from analysis import load_results
from experimentation import (
    SNAPSHOT_KEYS,
    SUMMARY_COLUMNS,
    TIMESERIES_COLUMNS,
    expand_experiment_plan,
    export_results,
    run_experiment_batch,
)
from mock_metrics import MockMetricsTracker
from mock_simulator import MockHeatSimulator
from mock_validation import mock_validate_config
from validation import validate_config

PACKAGES = ("simulation", "validation", "metrics", "experimentation", "analysis")


def test_packages_and_public_interfaces_import():
    for name in PACKAGES:
        module = importlib.import_module(name)
        assert module.__name__ == name

    simulation = importlib.import_module("simulation")
    for attr in ("HeatSimulator", "generate_obstacles", "central_hot_region"):
        assert hasattr(simulation, attr)

    validation = importlib.import_module("validation")
    for attr in (
        "validate_config",
        "analytical_solution",
        "calculate_rmse",
        "check_energy_conservation",
        "check_temperature_bounds",
        "check_obstacle_insulation",
        "run_convergence_study",
    ):
        assert hasattr(validation, attr)

    metrics = importlib.import_module("metrics")
    for attr in (
        "mean_temperature",
        "temperature_variance",
        "mean_thermal_gradient",
        "mean_squared_displacement",
        "homogenization_time",
        "effective_diffusivity",
        "MetricsTracker",
    ):
        assert hasattr(metrics, attr)

    experimentation = importlib.import_module("experimentation")
    for attr in (
        "expand_experiment_plan",
        "run_experiment",
        "run_experiment_batch",
        "export_results",
        "launch",
    ):
        assert hasattr(experimentation, attr)

    analysis = importlib.import_module("analysis")
    for attr in (
        "load_results",
        "calculate_statistics",
        "generate_comparison_tables",
        "generate_comparison_plots",
    ):
        assert hasattr(analysis, attr)


def test_repository_structure_files_exist(root):
    expected_files = [
        "README.md",
        "AGENTS.md",
        "pyproject.toml",
        "requirements.txt",
        ".gitignore",
        ".gitattributes",
        "app.py",
        "src/simulation/README.md",
        "src/simulation/__init__.py",
        "src/simulation/simulator.py",
        "src/simulation/obstacles.py",
        "src/simulation/initial_conditions.py",
        "src/validation/README.md",
        "src/validation/__init__.py",
        "src/validation/analytical.py",
        "src/validation/convergence.py",
        "src/validation/verification.py",
        "src/metrics/README.md",
        "src/metrics/__init__.py",
        "src/metrics/spatial.py",
        "src/metrics/temporal.py",
        "src/metrics/tracker.py",
        "src/experimentation/README.md",
        "src/experimentation/__init__.py",
        "src/experimentation/__main__.py",
        "src/experimentation/configuration.py",
        "src/experimentation/dependencies.py",
        "src/experimentation/session.py",
        "src/experimentation/preflight.py",
        "src/experimentation/runner.py",
        "src/experimentation/exporter.py",
        "src/experimentation/visualization.py",
        "src/experimentation/gui.py",
        "src/gui/README.md",
        "src/gui/__init__.py",
        "src/gui/controller.py",
        "src/gui/controls.py",
        "src/gui/metrics_panel.py",
        "src/gui/visualization.py",
        "src/gui/window.py",
        "tests/test_gui.py",
        "tests/test_controller.py",
        "tests/test_visualization.py",
        "tests/test_final_integration.py",
        "benchmarks/benchmark_batch.py",
        "benchmarks/benchmark_gui.py",
        "benchmarks/README.md",
        "results/gui_benchmarks/README.md",
        "results/gui_benchmarks/gui_performance_before.json",
        "results/gui_benchmarks/gui_performance_after.json",
        "src/analysis/README.md",
        "src/analysis/__init__.py",
        "src/analysis/statistics.py",
        "src/analysis/plots.py",
        "src/analysis/tables.py",
        "contracts/README.md",
        "contracts/model_spec.md",
        "contracts/interfaces.md",
        "contracts/validation_spec.md",
        "contracts/metrics_spec.md",
        "contracts/output_spec.md",
        "contracts/input_example.json",
        "configs/baseline.json",
        "configs/pilot.json",
        "configs/experiment_plan.json",
        "configs/validation.json",
        "configs/demo/README.md",
        "configs/demo/baseline.json",
        "configs/demo/random.json",
        "configs/demo/ordered.json",
        "configs/demo/clustered.json",
        "docs/demonstration.md",
        "scripts/verify_final_integration.py",
        "results/readiness/final_integration_report.json",
        "fixtures/README.md",
        "fixtures/generate_fixtures.py",
        "fixtures/mock_simulator.py",
        "fixtures/mock_metrics.py",
        "fixtures/mock_validation.py",
        "fixtures/sample_fields.npz",
        "fixtures/sample_summary.csv",
        "fixtures/sample_timeseries.csv",
        "fixtures/sample_configurations.json",
        "notebooks/simulation_demo.ipynb",
        "notebooks/validation.ipynb",
        "notebooks/metrics_demo.ipynb",
        "notebooks/experimentation.ipynb",
        "notebooks/analysis.ipynb",
        "tests/test_simulation.py",
        "tests/test_validation.py",
        "tests/test_metrics.py",
        "tests/test_experimentation.py",
        "tests/test_configuration.py",
        "tests/test_session.py",
        "tests/test_runner.py",
        "tests/test_exporter.py",
        "tests/test_preflight.py",
        "tests/test_cli.py",
        "tests/test_analysis.py",
        "tests/test_integration.py",
        "results/validation/.gitkeep",
        "results/experiments/.gitkeep",
        "results/experiments/synthetic/.gitkeep",
        "results/experiments/real/.gitkeep",
        "results/analysis/.gitkeep",
    ]
    missing = [path for path in expected_files if not (root / path).is_file()]
    assert missing == []


def test_all_configuration_files_load(configs_dir, contracts_dir, load_json):
    baseline = load_json(configs_dir / "baseline.json")
    pilot = load_json(configs_dir / "pilot.json")
    plan = load_json(configs_dir / "experiment_plan.json")
    validation_bundle = load_json(configs_dir / "validation.json")
    input_example = load_json(contracts_dir / "input_example.json")

    assert validate_config(baseline)["valid"] is True
    assert validate_config(pilot)["valid"] is True
    assert validate_config(input_example)["valid"] is True
    assert baseline["obstacles"]["distribution"] == "none"
    assert baseline["obstacles"]["density"] == 0.0
    assert pilot["domain"]["grid_shape"] == [9, 9, 9]

    assert "base" in plan and "design" in plan
    assert len(expand_experiment_plan(plan)) == 45

    assert validate_config(validation_bundle["configs"]["stable"])["valid"] is True
    assert validate_config(validation_bundle["configs"]["unstable"])["valid"] is False
    assert len(validation_bundle["configs"]["convergence"]) == 3
    for config in validation_bundle["configs"]["convergence"]:
        assert validate_config(config)["valid"] is True


def test_fixtures_reproducible_with_generator(root, fixtures_dir, tmp_path):
    output_dir = tmp_path / "regenerated"
    completed = subprocess.run(
        [
            sys.executable,
            str(fixtures_dir / "generate_fixtures.py"),
            "--output-dir",
            str(output_dir),
        ],
        cwd=str(root),
        capture_output=True,
        text=True,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr
    assert "sintetic" in completed.stdout.lower()

    for name in ("sample_summary.csv", "sample_timeseries.csv", "sample_configurations.json"):
        assert (output_dir / name).read_bytes() == (fixtures_dir / name).read_bytes(), name

    with np.load(fixtures_dir / "sample_fields.npz") as original, np.load(
        output_dir / "sample_fields.npz"
    ) as regenerated:
        assert set(original.files) == set(regenerated.files)
        for key in original.files:
            np.testing.assert_array_equal(original[key], regenerated[key])


def test_sample_fields_required_keys(sample_fields):
    required = {
        "uniform_field",
        "hot_region_field",
        "free_mask",
        "isolated_obstacles_mask",
        "barrier_mask",
        "barrier_field",
        "reference_field",
        "reference_mask",
        "metrics_uniform_field",
        "metrics_two_level_field",
        "metrics_obstacle_field",
        "barrier_field",
        "homogenization_series_times",
        "non_homogenization_series_times",
        "synthetic_moment_times",
    }
    assert required <= set(sample_fields)
    assert sample_fields["uniform_field"].dtype == np.float64
    assert sample_fields["uniform_field"].shape == (5, 5, 5)
    assert sample_fields["free_mask"].dtype == np.bool_
    assert not sample_fields["free_mask"].any()
    assert sample_fields["isolated_obstacles_mask"].dtype == np.bool_
    assert int(sample_fields["isolated_obstacles_mask"].sum()) == 3
    barrier = sample_fields["barrier_mask"]
    assert barrier.dtype == np.bool_
    assert barrier[2].all() and not barrier[0].any() and not barrier[4].any()
    assert sample_fields["reference_field"].shape == (25, 25, 25)
    assert sample_fields["hot_region_field"].shape == (9, 9, 9)


def test_synthetic_csv_contract_and_cross_file_integrity(fixtures_dir):
    with (fixtures_dir / "sample_summary.csv").open(encoding="utf-8", newline="") as handle:
        summary_rows = list(csv.reader(handle))
    with (fixtures_dir / "sample_timeseries.csv").open(encoding="utf-8", newline="") as handle:
        ts_rows = list(csv.reader(handle))

    assert tuple(summary_rows[0]) == SUMMARY_COLUMNS
    assert tuple(ts_rows[0]) == TIMESERIES_COLUMNS
    assert len(summary_rows) == 46  # cabecera + 45 ejecuciones

    summary_by_run = {row[0]: dict(zip(SUMMARY_COLUMNS, row)) for row in summary_rows[1:]}
    assert len(summary_by_run) == 45
    assert all(row["status"] in {"completed", "failed"} for row in summary_by_run.values())
    assert all(row["homogenized"] in {"true", "false"} for row in summary_by_run.values())
    assert any(row["homogenized"] == "true" for row in summary_by_run.values())
    assert any(row["homogenized"] == "false" for row in summary_by_run.values())
    assert any(row["effective_diffusivity"] == "" for row in summary_by_run.values())
    assert any(row["effective_diffusivity"] != "" for row in summary_by_run.values())
    assert all("None" not in value for row in summary_rows for value in row)

    ts_run_ids = {row[0] for row in ts_rows[1:]}
    assert ts_run_ids == set(summary_by_run)
    assert len(ts_rows) - 1 == 45 * 2001

    # Las configuraciones sinteticas coinciden con el plan expandido.
    configurations = json.loads(
        (fixtures_dir / "sample_configurations.json").read_text(encoding="utf-8")
    )
    assert [config["run_id"] for config in configurations] == list(summary_by_run)
    for config in configurations:
        assert set(config) == {
            "schema_version",
            "experiment_id",
            "run_id",
            "domain",
            "physics",
            "simulation",
            "initial_conditions",
            "obstacles",
            "evaluation",
        }


def test_provisional_full_flow_with_mocks_and_export(configs_dir, load_json, root, tmp_path):
    """Flujo provisional completo: plan -> 45 ejecuciones mock -> export -> analisis."""
    plan = load_json(configs_dir / "experiment_plan.json")
    plan = copy.deepcopy(plan)
    plan["base"]["simulation"]["max_time"] = 0.01
    plan["base"]["evaluation"]["snapshot_interval_steps"] = 5

    results = run_experiment_batch(
        plan,
        simulator_cls=MockHeatSimulator,
        tracker_cls=MockMetricsTracker,
        validate_fn=mock_validate_config,
    )
    assert len(results) == 45
    assert all(result["summary"]["status"] == "completed" for result in results)
    assert len({result["summary"]["run_id"] for result in results}) == 45

    output_dir = tmp_path / "results" / "experiments" / "synthetic" / "provisional_flow"
    export_results(results, output_dir, origin="synthetic")
    loaded = load_results(output_dir)
    summary = loaded["summary"]
    timeseries = loaded["timeseries"]

    assert summary.shape[0] == 45
    assert summary["run_id"].is_unique
    assert (summary["status"] == "completed").all()
    assert np.allclose(summary["final_time"], 0.01)
    assert loaded["metadata"]["origin"] == "synthetic"
    assert len(loaded["configurations"]) == 45
    assert loaded["paths"]["snapshots"] is not None

    # Estado inicial + 10 pasos con intervalo de metrica 1 = 11 registros por ejecucion.
    assert timeseries.shape[0] == 45 * 11
    assert set(timeseries["run_id"]) == set(summary["run_id"])
    assert (timeseries.groupby("run_id").size() == 11).all()

    snapshot_files = sorted((output_dir / "snapshots").glob("*.npz"))
    assert len(snapshot_files) == 45
    with np.load(output_dir / "snapshots" / "baseline.npz") as data:
        assert set(data.files) == set(SNAPSHOT_KEYS)
        assert data["temperature"].shape == (3, 25, 25, 25)
        assert data["mask"].shape == (25, 25, 25)
        assert data["iterations"].tolist() == [0, 5, 10]
        assert data["temperature"].dtype == np.float64
        assert data["mask"].dtype == np.bool_

    # Los CSV exportados usan booleanos en minuscula, coma decimal y sin CRLF.
    raw_summary = (output_dir / "summary.csv").read_text(encoding="utf-8")
    assert "false" in raw_summary
    if summary["homogenized"].any():
        assert "true" in raw_summary
    assert "True" not in raw_summary and "False" not in raw_summary
    assert "\r" not in raw_summary
    metadata = json.loads((output_dir / "metadata.json").read_text(encoding="utf-8"))
    assert metadata["result_count"] == 45
    assert metadata["format_version"] == "1.0"


def test_notebooks_are_valid_and_have_required_sections(root):
    notebooks_dir = root / "notebooks"
    names = [
        "simulation_demo.ipynb",
        "validation.ipynb",
        "metrics_demo.ipynb",
        "experimentation.ipynb",
        "analysis.ipynb",
    ]
    for name in names:
        path = notebooks_dir / name
        notebook = json.loads(path.read_text(encoding="utf-8"))
        assert notebook["nbformat"] == 4
        assert notebook.get("nbformat_minor") in (4, 5)
        assert isinstance(notebook["cells"], list) and len(notebook["cells"]) >= 5
        assert "metadata" in notebook and "kernelspec" in notebook["metadata"]
        sources = []
        types = []
        for cell in notebook["cells"]:
            assert cell["cell_type"] in {"markdown", "code"}
            types.append(cell["cell_type"])
            source = cell["source"]
            sources.append("".join(source) if isinstance(source, list) else source)
        assert "markdown" in types and "code" in types
        combined = "\n".join(sources).lower()
        assert "introducci" in combined
        assert "instalaci" in combined
        assert "import" in combined
        assert "todo" in combined
        assert "resultado" in combined
        assert "colab" in combined
        for code_index in [i for i, t in enumerate(types) if t == "code"]:
            assert notebook["cells"][code_index].get("outputs") == []
            assert notebook["cells"][code_index].get("execution_count") is None


def test_validation_no_longer_marked_pending(root):
    """Las pruebas de I2 deben ejecutarse sin marcas de plantilla pendiente."""
    text = (root / "tests/test_validation.py").read_text(encoding="utf-8")
    assert "I2 pendiente" not in text
    assert "raises=NotImplementedError" not in text


def test_pilot_real_export_is_compatible_with_i5_and_contract(root):
    pilot_dir = root / "results" / "pilot_real"
    if not pilot_dir.is_dir():
        pytest.skip("results/pilot_real no generado en este entorno")
    loaded = load_results(pilot_dir)
    summary = loaded["summary"]
    timeseries = loaded["timeseries"]
    assert summary.shape[0] == 7
    assert tuple(summary.columns) == SUMMARY_COLUMNS
    assert tuple(timeseries.columns) == TIMESERIES_COLUMNS
    assert timeseries.shape[0] == 7 * 2001
    assert (summary["status"] == "completed").all()
    assert len(loaded["configurations"]) == 7
    assert [config["run_id"] for config in loaded["configurations"]] == list(summary["run_id"])
    metadata = loaded["metadata"]
    assert metadata["origin"] == "experimental"
    assert metadata["uses_provisional"] is False
    assert metadata["all_real"] is True
    assert metadata["dependencies"]["origins"] == {
        "simulation": "real",
        "metrics": "real",
        "validation": "real",
    }
    assert metadata["is_definitive"] is False
    assert "piloto" in metadata["notes"].lower()
    snapshot_files = sorted((pilot_dir / "snapshots").glob("*.npz"))
    assert len(snapshot_files) == 7
    for path in snapshot_files:
        with np.load(path) as data:
            assert set(data.files) == set(SNAPSHOT_KEYS)
            assert data["temperature"].shape[1:] == (25, 25, 25)
            assert data["mask"].shape == (25, 25, 25)
            assert data["iterations"].tolist()[0] == 0
            assert data["iterations"].tolist()[-1] == 2000
    baseline = timeseries[timeseries["run_id"] == "baseline"].sort_values("iteration")
    first = baseline.iloc[0]
    assert first["temperature_mean"] == pytest.approx(20.48)
    assert first["temperature_variance"] == pytest.approx(28.5696)
    assert first["thermal_gradient"] == pytest.approx(200.0)


def test_readiness_reports_exist_and_are_structured(root):
    readiness_dir = root / "results" / "readiness"
    json_path = readiness_dir / "readiness_report.json"
    md_path = readiness_dir / "readiness_report.md"
    if not json_path.is_file():
        pytest.skip("results/readiness no generado en este entorno")
    assert md_path.is_file()
    report = json.loads(json_path.read_text(encoding="utf-8"))
    assert report["decision"] == "READY"
    assert report["blocking_checks"] == []
    assert report["summary"]["FAIL"] == 0
    assert report["summary"]["NOT_CHECKED"] == 0
    assert report["format_version"] == "1.0"
    assert report["summary"]["total"] == len(report["checks"])
    allowed = {"PASS", "WARNING", "FAIL", "NOT_CHECKED"}
    assert all(check["status"] in allowed for check in report["checks"])
    markdown = md_path.read_text(encoding="utf-8")
    assert "Informe de preparacion experimental" in markdown
    assert "READY" in markdown
