"""Pruebas del preflight de preparacion experimental (I4 V0.4)."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from experimentation import (
    ExperimentDependencies,
    format_readiness_markdown,
    get_default_config,
    is_ready,
    run_preflight,
    set_resolution,
    update_config,
    write_readiness_report,
)
from mock_metrics import MockMetricsTracker
from mock_simulator import MockHeatSimulator
from mock_validation import mock_validate_config

ROOT = Path(__file__).resolve().parents[1]


def _mock_dependencies():
    return ExperimentDependencies(
        simulator_cls=MockHeatSimulator,
        tracker_cls=MockMetricsTracker,
        validate_fn=mock_validate_config,
    )


@pytest.fixture(scope="module")
def official_report():
    results_dir = ROOT / "results" / "pilot_real"
    return run_preflight(
        ROOT / "configs" / "experiment_plan.json",
        results_dir=results_dir if results_dir.is_dir() else None,
        output_dir=ROOT / "results" / "official",
    )


def test_preflight_structure_statuses_and_decision(official_report):
    report = official_report
    assert report["decision"] in {"READY", "NOT_READY"}
    assert report["decision"] == "NOT_READY"  # I2 sigue pendiente en esta entrega
    assert report["mode"] == "official"
    assert report["dependencies"]["all_real"] is True
    assert report["dependencies"]["uses_provisional"] is False
    assert is_ready(report) is False

    checks = report["checks"]
    assert len(checks) == report["summary"]["total"]
    valid_statuses = {"PASS", "WARNING", "FAIL", "NOT_CHECKED"}
    for check in checks:
        assert set(check) >= {
            "id",
            "category",
            "description",
            "status",
            "evidence",
            "responsible",
            "critical",
        }
        assert check["status"] in valid_statuses
        assert isinstance(check["evidence"], str) and check["evidence"]
        assert check["responsible"]
    for status in valid_statuses:
        assert report["summary"][status] == sum(
            1 for check in checks if check["status"] == status
        )
    assert report["summary"]["FAIL"] > 0
    assert report["summary"]["NOT_CHECKED"] > 0
    assert "dep.i2.analytical_solution" in report["blocking_checks"]
    assert "results.energy_conservation" in report["blocking_checks"]

    by_id = {check["id"]: check for check in checks}
    # Dependencias reales funcionales
    assert by_id["dep.no_mocks"]["status"] == "PASS"
    assert by_id["dep.i1.simulator"]["status"] == "PASS"
    assert by_id["dep.i1.obstacles"]["status"] == "PASS"
    assert by_id["dep.i2.validate_config"]["status"] == "PASS"
    assert by_id["dep.i3.metrics"]["status"] == "PASS"
    assert by_id["dep.i5.analysis"]["status"] == "PASS"
    # I2 pendiente detectado por funcionalidad, no solo por archivos
    for check_id in (
        "dep.i2.analytical_solution",
        "dep.i2.calculate_rmse",
        "dep.i2.check_energy_conservation",
        "dep.i2.check_temperature_bounds",
        "dep.i2.check_obstacle_insulation",
        "dep.i2.run_convergence_study",
    ):
        assert by_id[check_id]["status"] == "FAIL"
        assert "NotImplementedError" in by_id[check_id]["evidence"]
        assert by_id[check_id]["responsible"] == "I2"
    # Configuracion y geometria
    for check_id in (
        "plan.expansion_45",
        "plan.ids_seeds",
        "plan.physical_consistency",
        "plan.stability",
        "plan.geometry_coherent",
        "plan.evaluation_methodology",
        "plan.design_density_distribution",
        "geom.field_mask",
        "geom.density_target",
        "geom.reproducibility",
        "geom.initial_energy",
    ):
        assert by_id[check_id]["status"] == "PASS", (check_id, by_id[check_id])
    assert by_id["plan.fit_window"]["status"] == "WARNING"
    assert by_id["geom.connectivity"]["status"] in {"PASS", "WARNING"}
    # Resultados numericos
    assert by_id["results.energy_conservation"]["status"] == "NOT_CHECKED"
    assert by_id["results.temperature_bounds"]["status"] == "NOT_CHECKED"
    assert by_id["results.obstacle_insulation"]["status"] == "NOT_CHECKED"
    assert by_id["results.finite"]["status"] == "PASS"
    assert by_id["results.variance_gradient_nonnegative"]["status"] == "PASS"
    assert by_id["results.homogenization"]["status"] == "PASS"
    assert by_id["results.effective_diffusivity"]["status"] == "PASS"
    assert by_id["results.stochastic_reproducibility"]["status"] == "PASS"
    # Archivos y salida
    assert by_id["files.export_roundtrip"]["status"] == "PASS"
    assert by_id["files.initial_final_intervals_smoke"]["status"] == "PASS"
    assert by_id["files.storage_output"]["status"] == "PASS"


def test_preflight_markdown_and_report_files(official_report, tmp_path):
    markdown = format_readiness_markdown(official_report)
    assert "# Informe de preparacion experimental" in markdown
    assert "NOT_READY" in markdown
    assert "| ID | Categoria | Descripcion | Estado |" in markdown
    assert "dep.i2.analytical_solution" in markdown
    assert "Bloqueos" in markdown

    paths = write_readiness_report(official_report, tmp_path / "readiness")
    assert paths["json"].is_file()
    assert paths["markdown"].is_file()
    loaded = json.loads(paths["json"].read_text(encoding="utf-8"))
    assert loaded["decision"] == official_report["decision"]
    assert len(loaded["checks"]) == len(official_report["checks"])
    assert paths["markdown"].read_text(encoding="utf-8") == markdown + "\n"


def test_preflight_official_rejects_mock_dependencies():
    config = set_resolution(get_default_config("baseline"), 5, 6, 7, dx=0.001)
    config["domain"]["domain_size"] = [0.005, 0.006, 0.007]
    config["simulation"]["max_time"] = 0.002
    config["initial_conditions"]["hot_region_size"] = [0.002, 0.002, 0.002]
    config["evaluation"]["snapshot_interval_steps"] = 1
    report = run_preflight(
        config=config,
        dependencies=_mock_dependencies(),
        mode="official",
    )
    by_id = {check["id"]: check for check in report["checks"]}
    assert report["decision"] == "NOT_READY"
    assert report["dependencies"]["uses_provisional"] is True
    assert by_id["dep.no_mocks"]["status"] == "FAIL"
    assert "dep.no_mocks" in report["blocking_checks"]


def test_preflight_development_with_mocks_never_ready_and_identifies_provisional():
    config = get_default_config("baseline")
    report = run_preflight(
        plan=None,
        config=config,
        dependencies=_mock_dependencies(),
        mode="development",
    )
    by_id = {check["id"]: check for check in report["checks"]}
    assert report["decision"] == "NOT_READY"
    assert by_id["dep.no_mocks"]["status"] == "WARNING"
    assert by_id["dep.no_mocks"]["critical"] is False
    assert "dep.no_mocks" in report["blocking_checks"]
    assert report["dependencies"]["uses_provisional"] is True


def test_preflight_rejects_unstable_plan_and_existing_output(tmp_path):
    base = get_default_config("baseline")
    base = update_config(base, {"simulation.dt": 0.002})  # r inestable
    plan = {
        "base": base,
        "design": {
            "baseline": {"enabled": True, "run_id": "baseline"},
            "densities": [],
            "distributions": [],
        },
    }
    output_dir = tmp_path / "existing_output"
    output_dir.mkdir()
    (output_dir / "summary.csv").write_text("old\n", encoding="utf-8")
    report = run_preflight(
        plan,
        mode="official",
        output_dir=output_dir,
    )
    by_id = {check["id"]: check for check in report["checks"]}
    assert report["decision"] == "NOT_READY"
    assert by_id["plan.expansion_45"]["status"] == "FAIL"
    assert by_id["plan.stability"]["status"] == "FAIL"
    assert "1/6" in by_id["plan.stability"]["evidence"] or "inestable" in by_id["plan.stability"]["evidence"].lower()
    assert by_id["files.storage_output"]["status"] == "FAIL"
    assert "files.storage_output" in report["blocking_checks"]


def test_preflight_detects_invalid_non_cubic_configuration(tmp_path):
    base = set_resolution(get_default_config("baseline"), 25, 25, 25, dx=0.001)
    plan = {
        "base": base,
        "design": {
            "baseline": {"enabled": True, "run_id": "baseline"},
            "densities": [],
            "distributions": [],
        },
    }
    # Forzar una configuracion no cubica dentro del plan expandido.
    plan["base"]["domain"]["domain_size"] = [0.025, 0.025, 0.020]
    report = run_preflight(plan, mode="official", output_dir=tmp_path / "out")
    by_id = {check["id"]: check for check in report["checks"]}
    assert report["decision"] == "NOT_READY"
    assert by_id["plan.stability"]["status"] == "FAIL"
    assert by_id["plan.geometry_coherent"]["status"] == "FAIL"
