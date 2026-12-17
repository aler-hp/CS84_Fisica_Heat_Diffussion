"""Pruebas de integracion definitiva y escenarios de demostracion (I4 V0.9)."""

from __future__ import annotations

import copy
import json
import os
from pathlib import Path

import numpy as np
import pytest

from experimentation.configuration import load_config
from experimentation.dependencies import describe_dependencies
from gui.controller import GuiController
from simulation import HeatSimulator
from validation import validate_config

ROOT = Path(__file__).resolve().parents[1]
DEMO_DIR = ROOT / "configs" / "demo"
DEMO_CASES = (
    ("baseline.json", "none", 0.0, None, "demo_baseline"),
    ("random.json", "random", 0.20, 42, "demo_random_20_seed42"),
    ("ordered.json", "ordered", 0.20, None, "demo_ordered_20"),
    ("clustered.json", "grouped", 0.20, 42, "demo_clustered_20_seed42"),
)


@pytest.fixture(scope="session")
def qapp():
    pytest.importorskip("PySide6")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    os.environ.setdefault("PYVISTA_OFF_SCREEN", "true")
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    yield app


def test_real_dependencies_default_is_all_real_without_mocks():
    dependencies = describe_dependencies()
    assert dependencies["origins"] == {
        "simulation": "real",
        "metrics": "real",
        "validation": "real",
    }
    assert dependencies["uses_provisional"] is False
    assert dependencies["all_real"] is True


def test_demo_configs_match_official_conditions_and_are_reproducible():
    plan = json.loads(
        (ROOT / "configs" / "experiment_plan.json").read_text(encoding="utf-8")
    )
    base = plan["base"]
    shared_sections = (
        "domain",
        "physics",
        "simulation",
        "initial_conditions",
        "evaluation",
    )
    for filename, distribution, density, seed, run_id in DEMO_CASES:
        config = load_config(DEMO_DIR / filename)
        validation = validate_config(config)
        assert validation["valid"] is True, (filename, validation["errors"])
        for section in shared_sections:
            assert config[section] == base[section], (filename, section)
        assert config["run_id"] == run_id
        assert config["experiment_id"] == "demo"
        obstacles = config["obstacles"]
        assert obstacles["distribution"] == distribution
        assert obstacles["density"] == pytest.approx(density)
        assert obstacles["seed"] == seed
        assert obstacles["protect_hot_region"] is True

        simulator = HeatSimulator.from_config(copy.deepcopy(config))
        mask = simulator.get_obstacles()
        total = int(mask.size)
        hot = config["initial_conditions"]["hot_region_size"]
        dx = config["domain"]["domain_size"][0] / config["domain"]["grid_shape"][0]
        protected = 1
        for size in hot:
            protected *= max(1, int(round(float(size) / dx)))
        expected_blocked = 0 if distribution == "none" else min(
            int(round(density * total)), total - protected
        )
        assert int(mask.sum()) == expected_blocked
        if distribution != "none":
            other = HeatSimulator.from_config(copy.deepcopy(config)).get_obstacles()
            np.testing.assert_array_equal(mask, other)
        assert not mask[simulator.get_temperature() == 80.0].any()


def test_demo_scenarios_prepare_in_gui_with_real_components(qapp):
    from gui.window import MainWindow

    for filename, _distribution, _density, _seed, run_id in DEMO_CASES:
        config = load_config(DEMO_DIR / filename)
        controller = GuiController(config=config)
        window = MainWindow(
            controller=controller,
            compute_interval_ms=100000,
            render_interval_ms=100000,
        )
        window.show()
        qapp.processEvents()
        prepared = window.prepare_simulation()
        qapp.processEvents()
        assert prepared["ok"] is True, (filename, prepared.get("error"))
        session = controller.session
        assert session is not None
        assert session.config["run_id"] == run_id
        assert session.uses_provisional is False
        assert session.dependency_info["all_real"] is True
        if window.visualization_panel is not None:
            viewer = window.visualization_panel.viewer
            assert viewer.is_initialized is True
            assert viewer.shape == (25, 25, 25)
            assert viewer.temperature_range == pytest.approx((20.0, 80.0))
            assert viewer.scalar_bar_actor is not None
            assert viewer.field_mesh is not None
            assert viewer.obstacle_mesh is not None or config["obstacles"]["distribution"] == "none"
        window.simulation_panel.step_button.click()
        qapp.processEvents()
        assert controller.session.get_iteration() == 1
        assert window.metrics_panel.iteration_label.text().startswith("1 /")
        window.close()
        window.deleteLater()
        qapp.processEvents()


def test_final_integration_report_is_ready_and_consistent():
    report_path = ROOT / "results" / "readiness" / "final_integration_report.json"
    assert report_path.is_file()
    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert report["decision"] == "READY"
    assert report["blocking_checks"] == []
    assert report["real_modules"]["all_real"] is True
    for key in ("i1", "i2", "i3", "i5"):
        assert report["real_modules"][key]["passed"] is True
    assert all(item["valid"] and item["reproducible"] for item in report["demo_scenarios"])
    assert report["gui_demo_scenarios"]["executed"] is True
    assert all(
        item["prepared"] and item["viewer_initialized"]
        for item in report["gui_demo_scenarios"]["scenarios"]
    )
    assert report["end_to_end"]["numerical_equivalence_passed"] is True
    assert report["end_to_end"]["export"]["execution_mode"] == "interactive"
    assert report["end_to_end"]["export"]["uses_provisional"] is False
    assert report["end_to_end"]["i5_load_and_analysis"]["passed"] is True
    assert report["existing_results_and_official_batch"]["scientific_results_remain_valid"] is True
    assert (
        report["existing_results_and_official_batch"]["official_45_batch"][
            "plan_preflight_decision"
        ]
        == "READY"
    )
    assert report["terminal_isolation"]["passed"] is True
    assert report["manual_graphical_check"]["status"] == "not_performed_in_automated_environment"


def test_demo_documentation_and_configs_structure_exist():
    assert (ROOT / "docs" / "demonstration.md").is_file()
    assert (DEMO_DIR / "README.md").is_file()
    for filename, *_ in DEMO_CASES:
        assert (DEMO_DIR / filename).is_file()
    assert (ROOT / "scripts" / "verify_final_integration.py").is_file()
