"""Pruebas de la GUI de configuracion e inicializacion (I4 V0.5).

Las pruebas del controlador se ejecutan sin PySide6. Las pruebas de widgets
omiten automaticamente si PySide6 no esta instalado y usan la plataforma
``offscreen`` para funcionar en entornos sin pantalla.
"""

from __future__ import annotations

import copy
import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from experimentation import (
    ExperimentDependencies,
    get_default_config,
    save_config,
    set_resolution,
)
from gui import GuiController, launch
from mock_metrics import MockMetricsTracker
from mock_simulator import MockHeatSimulator
from mock_validation import mock_validate_config


# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------


def _short_config() -> dict:
    config = set_resolution(get_default_config("baseline"), 5, 6, 7, dx=0.001)
    config["run_id"] = "gui_real_short"
    config["experiment_id"] = "gui_test"
    config["simulation"]["max_time"] = 0.003
    return config


def _internal_custom_config() -> dict:
    config = get_default_config("baseline")
    config["run_id"] = "gui_custom"
    config["experiment_id"] = "gui_custom"
    config["physics"]["material"] = "aluminum"
    config["physics"]["diffusivity"] = 0.000097
    config["simulation"]["dt"] = 0.0005
    config["simulation"]["max_time"] = 0.7
    config["simulation"]["stop_on_homogenization"] = True
    config["initial_conditions"]["ambient_temperature"] = 15.0
    config["initial_conditions"]["hot_temperature"] = 95.0
    config["initial_conditions"]["hot_region_size"] = [0.004, 0.004, 0.004]
    config["evaluation"]["homogenization_threshold"] = 0.02
    config["evaluation"]["temperature_range_threshold"] = 0.25
    config["evaluation"]["metric_interval_steps"] = 2
    config["evaluation"]["snapshot_interval_steps"] = 10
    config["evaluation"]["effective_diffusivity_fit_window"] = [0.0, 0.5]
    return config


def _mock_dependencies() -> ExperimentDependencies:
    return ExperimentDependencies(
        simulator_cls=MockHeatSimulator,
        tracker_cls=MockMetricsTracker,
        validate_fn=mock_validate_config,
    )


@pytest.fixture(scope="session")
def qapp():
    pytest.importorskip("PySide6")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    yield app


@pytest.fixture
def window_factory(qapp):
    pytest.importorskip("PySide6")
    from gui.window import MainWindow

    created = []

    def factory(**kwargs):
        window = MainWindow(**kwargs)
        created.append(window)
        return window

    yield factory
    for window in created:
        if window.isVisible():
            window.close()
        window.deleteLater()
    qapp.processEvents()


# ---------------------------------------------------------------------------
# Controlador (no requiere PySide6)
# ---------------------------------------------------------------------------


def test_import_gui_package_does_not_require_pyside6(root):
    completed = subprocess.run(
        [
            sys.executable,
            "-c",
            (
                "import sys; sys.path.insert(0, 'src'); "
                "import gui; "
                "assert callable(gui.launch); "
                "assert 'PySide6' not in sys.modules"
            ),
        ],
        cwd=str(root),
        capture_output=True,
        text=True,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr


def test_controller_loads_baseline_default():
    controller = GuiController()
    assert controller.config == get_default_config("baseline")
    assert controller.current_path is None
    assert controller.session is None
    assert controller.is_prepared is False
    summary = controller.grid_summary()
    assert summary["grid_shape"] == (25, 25, 25)
    assert summary["total_cells"] == 25**3
    assert summary["dx"] == pytest.approx(0.001)
    physical = controller.physical_summary()
    assert physical["material"] == "copper"
    assert physical["ambient_temperature"] == 20.0
    assert physical["hot_temperature"] == 80.0
    assert controller.get_initial_temperature() is None
    assert controller.get_obstacle_mask() is None


def test_controller_distribution_controls_normalize_config():
    controller = GuiController()
    controller.set_distribution("random")
    config = controller.config
    assert config["obstacles"]["distribution"] == "random"
    assert config["obstacles"]["density"] == pytest.approx(0.10)
    assert config["obstacles"]["seed"] == 42

    controller.set_density(0.25)
    controller.set_seed(123)
    assert controller.config["obstacles"]["density"] == pytest.approx(0.25)
    assert controller.config["obstacles"]["seed"] == 123

    controller.set_distribution("ordered")
    assert controller.config["obstacles"]["seed"] is None
    assert controller.config["obstacles"]["density"] == pytest.approx(0.25)
    # En distribuciones deterministas la semilla no se conserva.
    controller.set_seed(9)
    assert controller.config["obstacles"]["seed"] is None

    controller.set_distribution("none")
    assert controller.config["obstacles"]["density"] == 0.0
    assert controller.config["obstacles"]["seed"] is None

    controller.set_distribution("grouped")
    assert controller.config["obstacles"]["density"] == pytest.approx(0.10)
    assert controller.config["obstacles"]["seed"] == 42

    with pytest.raises(ValueError):
        controller.set_distribution("desconocida")
    with pytest.raises(ValueError):
        controller.set_density(1.5)
    with pytest.raises(ValueError):
        controller.set_seed(None)
    with pytest.raises(ValueError):
        controller.set_max_time(0.0)
    controller.set_distribution("none")
    with pytest.raises(ValueError):
        controller.set_density(0.2)


def test_controller_rectangular_grid_preserves_dx_and_internal_parameters():
    controller = GuiController()
    original = controller.config
    controller.set_grid(9, 12, 15)
    updated = controller.config

    assert updated["domain"]["grid_shape"] == [9, 12, 15]
    assert updated["domain"]["domain_size"] == pytest.approx(
        [0.009, 0.012, 0.015]
    )
    assert controller.grid_summary()["total_cells"] == 9 * 12 * 15
    assert controller.grid_summary()["dx"] == pytest.approx(0.001)
    # Parametros internos no editables desde la GUI.
    assert updated["physics"] == original["physics"]
    assert updated["initial_conditions"] == original["initial_conditions"]
    assert updated["evaluation"] == original["evaluation"]
    assert updated["simulation"]["dt"] == original["simulation"]["dt"]
    assert updated["simulation"]["stop_on_homogenization"] == original[
        "simulation"
    ]["stop_on_homogenization"]

    controller.set_max_time(0.25)
    after_time = controller.config
    assert after_time["simulation"]["max_time"] == pytest.approx(0.25)
    assert after_time["physics"] == original["physics"]
    assert after_time["initial_conditions"] == original["initial_conditions"]
    assert after_time["evaluation"] == original["evaluation"]

    with pytest.raises(ValueError):
        controller.set_grid(0, 5, 5)
    with pytest.raises(ValueError):
        controller.set_grid(5, 5.5, 5)  # type: ignore[arg-type]


def test_controller_detects_invalid_configuration_and_does_not_prepare():
    controller = GuiController()
    controller.apply_updates({"simulation.dt": 0.01})  # r inestable
    result = controller.validate()
    assert result["valid"] is False
    assert any("inestable" in message.lower() for message in result["errors"])

    prepared = controller.prepare_session()
    assert prepared["ok"] is False
    assert prepared["status"] == "invalid"
    assert controller.session is None
    assert controller.get_initial_temperature() is None

    seen = []

    def rejecting(config):
        seen.append(config)
        return {
            "valid": False,
            "errors": ["error de prueba"],
            "warnings": [],
            "derived_parameters": {},
        }

    custom = GuiController(validate_fn=rejecting)
    assert custom.validate()["valid"] is False
    assert seen
    assert custom.prepare_session()["ok"] is False
    assert custom.session is None


def test_controller_load_save_preserves_internal_parameters(tmp_path):
    custom = _internal_custom_config()
    source = tmp_path / "custom.json"
    save_config(custom, source)

    controller = GuiController()
    loaded = controller.load_config_file(source)
    assert loaded == custom
    assert controller.config == custom
    assert controller.current_path == source

    controller.set_distribution("random")
    controller.set_density(0.15)
    controller.set_seed(11)
    controller.set_max_time(0.6)
    controller.set_grid(10, 11, 12)
    target = tmp_path / "nested" / "modified.json"
    written = controller.save_config_file(target)
    assert written == target
    assert controller.current_path == target

    saved = json.loads(target.read_text(encoding="utf-8"))
    assert saved["physics"] == custom["physics"]
    assert saved["initial_conditions"] == custom["initial_conditions"]
    assert saved["evaluation"] == custom["evaluation"]
    assert saved["simulation"]["dt"] == custom["simulation"]["dt"]
    assert saved["simulation"]["stop_on_homogenization"] is True
    assert saved["simulation"]["max_time"] == pytest.approx(0.6)
    assert saved["domain"]["grid_shape"] == [10, 11, 12]
    assert saved["domain"]["domain_size"] == pytest.approx(
        [0.010, 0.011, 0.012]
    )
    assert saved["obstacles"]["distribution"] == "random"
    assert saved["obstacles"]["density"] == pytest.approx(0.15)
    assert saved["obstacles"]["seed"] == 11

    reloaded = GuiController()
    assert reloaded.load_config_file(target) == saved


def test_controller_prepares_session_without_advancing_and_invalidates_on_edit():
    controller = GuiController(config=_short_config())
    events = []
    controller.add_listener(lambda event, payload: events.append((event, payload)))

    result = controller.prepare_session()
    assert result["ok"] is True
    assert result["status"] == "prepared"
    assert controller.is_prepared is True
    session = controller.session
    assert session is not None
    assert session.get_iteration() == 0
    assert session.get_time() == 0.0
    assert session.uses_provisional is False
    assert session.dependency_info["all_real"] is True
    assert any(event == "session_prepared" for event, _ in events)

    temperature = controller.get_initial_temperature()
    mask = controller.get_obstacle_mask()
    assert temperature.shape == (5, 6, 7)
    assert temperature.dtype == np.float64
    assert float(temperature.min()) == pytest.approx(20.0)
    assert float(temperature.max()) == pytest.approx(80.0)
    assert mask.shape == (5, 6, 7)
    assert mask.dtype == np.bool_
    assert not mask.any()
    info = controller.session_info()
    assert info["prepared"] is True
    assert info["grid_shape"] == (5, 6, 7)
    assert info["total_cells"] == 210
    assert info["obstacle_cells"] == 0
    assert info["obstacle_fraction"] == 0.0
    assert info["free_temperature_min"] == pytest.approx(20.0)
    assert info["free_temperature_max"] == pytest.approx(80.0)

    revision = controller.revision
    controller.set_max_time(0.004)
    assert controller.revision == revision + 1
    assert controller.session is None
    assert controller.is_prepared is False
    assert controller.get_initial_temperature() is None
    assert controller.get_obstacle_mask() is None
    assert any(event == "config_changed" for event, _ in events)
    changed_events = [payload for event, payload in events if event == "config_changed"]
    assert changed_events[-1]["invalidated_session"] is True


def test_controller_prepares_rectangular_domain_with_obstacles():
    config = _short_config()
    controller = GuiController(config=config)
    controller.set_distribution("random")
    controller.set_density(0.10)
    controller.set_seed(42)
    controller.set_max_time(0.003)
    result = controller.prepare_session()
    assert result["ok"] is True
    session = controller.session
    assert session is not None
    temperature = controller.get_initial_temperature()
    mask = controller.get_obstacle_mask()
    assert temperature.shape == mask.shape == (5, 6, 7)
    assert mask.dtype == np.bool_
    assert mask.any()
    assert session.get_iteration() == 0
    assert session.get_time() == 0.0


def test_controller_with_mock_dependencies_identifies_provisional():
    controller = GuiController(
        config=_short_config(), dependencies=_mock_dependencies()
    )
    controller.set_distribution("random")
    controller.set_density(0.10)
    controller.set_seed(42)
    result = controller.prepare_session()
    assert result["ok"] is True
    session = controller.session
    assert session is not None
    assert session.uses_provisional is True
    info = controller.session_info()
    assert info["uses_provisional"] is True
    assert info["dependency_info"]["origins"] == {
        "simulation": "provisional",
        "metrics": "provisional",
        "validation": "provisional",
    }
    assert controller.dependency_summary()["uses_provisional"] is True
    assert controller.get_initial_temperature().shape == (5, 6, 7)
    assert controller.get_obstacle_mask().shape == (5, 6, 7)


def test_interactive_validation_does_not_run_official_preflight(monkeypatch):
    import experimentation.preflight as preflight

    def forbidden(*args, **kwargs):
        raise AssertionError("La GUI no debe invocar el preflight oficial")

    monkeypatch.setattr(preflight, "run_preflight", forbidden)
    controller = GuiController(config=_short_config())
    controller.set_distribution("random")
    controller.set_density(0.10)
    controller.set_seed(7)
    validation = controller.validate()
    assert validation["valid"] is True
    assert controller.prepare_session()["ok"] is True


# ---------------------------------------------------------------------------
# Widgets PySide6
# ---------------------------------------------------------------------------


def test_window_opens_closes_and_has_three_resizable_regions(window_factory, qapp):
    window = window_factory()
    window.show()
    qapp.processEvents()

    from PySide6.QtWidgets import QPlainTextEdit, QSplitter

    assert window.isVisible()
    assert "Difusión térmica" in window.windowTitle()
    assert isinstance(window.horizontal_splitter, QSplitter)
    assert isinstance(window.vertical_splitter, QSplitter)
    assert window.horizontal_splitter.count() == 3
    assert window.vertical_splitter.count() == 2
    assert window.config_panel is not None
    assert window.simulation_panel is not None
    assert window.metrics_panel is not None
    if window.visualization_panel is not None:
        assert hasattr(window.visualization_panel, "viewer")
        assert hasattr(window.visualization_panel, "controls")
    else:
        assert window.visualization_fallback is not None
    assert isinstance(window.messages_view, QPlainTextEdit)
    assert window.messages_view.isReadOnly()
    # Menu de archivo con cargar, guardar y restablecer.
    assert window.action_load.text().startswith("Cargar")
    assert window.action_save.text().startswith("Guardar")
    assert "Restablecer" in window.action_reset.text()

    window.close()
    qapp.processEvents()
    assert not window.isVisible()
    assert window._listener not in window.controller._listeners


def test_default_baseline_loaded_in_controls(window_factory, qapp):
    window = window_factory()
    window.show()
    qapp.processEvents()
    panel = window.config_panel
    config = window.controller.config

    assert panel.distribution_combo.currentData() == "none"
    assert panel.density_spin.value() == 0.0
    assert panel.density_slider.value() == 0
    assert panel.density_spin.isEnabled() is False
    assert panel.density_slider.isEnabled() is False
    assert panel.seed_spin.isEnabled() is False
    assert panel.max_time_spin.value() == pytest.approx(2.0)
    assert panel.nx_spin.value() == config["domain"]["grid_shape"][0] == 25
    assert panel.ny_spin.value() == 25
    assert panel.nz_spin.value() == 25
    assert panel.advanced_section.is_expanded() is False
    assert panel.advanced_section.content.isHidden() is True
    assert "15625" in panel.grid_info_label.text()
    assert "0.025" in panel.grid_info_label.text()
    physical_text = panel.physical_summary_label.text()
    assert "copper" in physical_text
    assert "0.00011625" in physical_text
    assert "20" in physical_text and "80" in physical_text
    assert "reales" in window.dependencies_label.text().lower()
    assert "sin preparar" in window.status_label.text().lower()

    # No existen controles editables para parametros internos.
    from PySide6.QtWidgets import QDoubleSpinBox, QSpinBox

    assert len(panel.findChildren(QDoubleSpinBox)) == 2  # densidad y max_time
    assert len(panel.findChildren(QSpinBox)) == 7  # semilla, Nx/Ny/Nz y región caliente X/Y/Z


def test_controls_synchronize_with_configuration_and_distribution_state(
    window_factory, qapp
):
    window = window_factory()
    window.show()
    qapp.processEvents()
    panel = window.config_panel
    controller = window.controller

    index = panel.distribution_combo.findData("random")
    panel.distribution_combo.setCurrentIndex(index)
    qapp.processEvents()
    config = controller.config
    assert config["obstacles"]["distribution"] == "random"
    assert config["obstacles"]["density"] == pytest.approx(0.10)
    assert config["obstacles"]["seed"] == 42
    assert panel.density_spin.isEnabled() is True
    assert panel.density_slider.isEnabled() is True
    assert panel.seed_spin.isEnabled() is True
    assert panel.density_spin.value() == pytest.approx(10.0)

    panel.density_spin.setValue(25.0)
    qapp.processEvents()
    assert controller.config["obstacles"]["density"] == pytest.approx(0.25)
    assert panel.density_slider.value() == 250

    panel.density_slider.setValue(500)
    qapp.processEvents()
    assert controller.config["obstacles"]["density"] == pytest.approx(0.50)
    assert panel.density_spin.value() == pytest.approx(50.0)

    panel.seed_spin.setValue(123)
    qapp.processEvents()
    assert controller.config["obstacles"]["seed"] == 123

    panel.max_time_spin.setValue(0.5)
    qapp.processEvents()
    assert controller.config["simulation"]["max_time"] == pytest.approx(0.5)

    panel.distribution_combo.setCurrentIndex(
        panel.distribution_combo.findData("ordered")
    )
    qapp.processEvents()
    assert controller.config["obstacles"]["distribution"] == "ordered"
    assert controller.config["obstacles"]["seed"] is None
    assert controller.config["obstacles"]["density"] == pytest.approx(0.50)
    assert panel.seed_spin.isEnabled() is False
    assert panel.density_spin.isEnabled() is True

    panel.distribution_combo.setCurrentIndex(
        panel.distribution_combo.findData("none")
    )
    qapp.processEvents()
    assert controller.config["obstacles"]["density"] == 0.0
    assert controller.config["obstacles"]["seed"] is None
    assert panel.density_spin.value() == 0.0
    assert panel.density_slider.value() == 0
    assert panel.density_spin.isEnabled() is False
    assert panel.seed_spin.isEnabled() is False


def test_advanced_section_collapsible_and_rectangular_domain(
    window_factory, qapp
):
    window = window_factory()
    window.show()
    qapp.processEvents()
    panel = window.config_panel
    controller = window.controller
    internal_before = copy.deepcopy(controller.config)

    assert not panel.advanced_section.is_expanded()
    assert panel.advanced_section.content.isHidden()
    panel.advanced_section.header_button.click()
    qapp.processEvents()
    assert panel.advanced_section.is_expanded()
    assert not panel.advanced_section.content.isHidden()

    panel.nx_spin.setValue(9)
    panel.ny_spin.setValue(12)
    panel.nz_spin.setValue(15)
    qapp.processEvents()
    config = controller.config
    assert config["domain"]["grid_shape"] == [9, 12, 15]
    assert config["domain"]["domain_size"] == pytest.approx(
        [0.009, 0.012, 0.015]
    )
    info = panel.grid_info_label.text()
    assert "1620" in info
    assert "0.009" in info and "0.012" in info and "0.015" in info
    assert config["physics"] == internal_before["physics"]
    assert config["initial_conditions"] == internal_before["initial_conditions"]
    assert config["evaluation"] == internal_before["evaluation"]
    assert config["simulation"]["dt"] == internal_before["simulation"]["dt"]

    panel.advanced_section.header_button.click()
    qapp.processEvents()
    assert not panel.advanced_section.is_expanded()
    assert panel.advanced_section.content.isHidden()


def test_window_load_save_json_and_invalid_file_handling(
    window_factory, qapp, tmp_path
):
    custom = _internal_custom_config()
    source = tmp_path / "custom.json"
    save_config(custom, source)
    window = window_factory()
    window.show()
    qapp.processEvents()

    assert window.load_config_file(source) is True
    qapp.processEvents()
    assert window.controller.config == custom
    panel = window.config_panel
    assert panel.max_time_spin.value() == pytest.approx(0.7)
    physical_text = panel.physical_summary_label.text()
    assert "aluminum" in physical_text
    assert "15" in physical_text and "95" in physical_text
    assert "0.0005" in physical_text

    panel.max_time_spin.setValue(0.55)
    qapp.processEvents()
    target = tmp_path / "saved.json"
    assert window.save_config_file(target) is True
    qapp.processEvents()
    saved = json.loads(target.read_text(encoding="utf-8"))
    assert saved["physics"] == custom["physics"]
    assert saved["initial_conditions"] == custom["initial_conditions"]
    assert saved["evaluation"] == custom["evaluation"]
    assert saved["simulation"]["dt"] == custom["simulation"]["dt"]
    assert saved["simulation"]["max_time"] == pytest.approx(0.55)
    assert "guardada" in window.messages_view.toPlainText().lower()

    malformed = tmp_path / "malformed.json"
    malformed.write_text("{ esto no es JSON", encoding="utf-8")
    before = window.controller.config
    assert window.load_config_file(malformed) is False
    assert window.controller.config == before
    messages = window.messages_view.toPlainText().lower()
    assert "no se pudo cargar" in messages


def test_window_reset_action_restores_baseline(window_factory, qapp):
    window = window_factory()
    window.show()
    qapp.processEvents()
    window.config_panel.max_time_spin.setValue(0.5)
    qapp.processEvents()
    assert window.controller.config["simulation"]["max_time"] == pytest.approx(0.5)

    window.action_reset.trigger()
    qapp.processEvents()
    assert window.controller.config == get_default_config("baseline")
    assert window.config_panel.max_time_spin.value() == pytest.approx(2.0)
    assert "restablecida" in window.messages_view.toPlainText().lower()


def test_window_validation_and_invalid_config_messages(
    window_factory, qapp, tmp_path
):
    window = window_factory()
    window.show()
    qapp.processEvents()

    valid_result = window.validate_configuration()
    qapp.processEvents()
    assert valid_result["valid"] is True
    assert "correcta" in window.validation_label.text().lower()
    messages = window.messages_view.toPlainText().lower()
    assert "validación interactiva correcta" in messages

    invalid = get_default_config("baseline")
    invalid["simulation"]["dt"] = 0.01
    invalid_path = tmp_path / "invalid.json"
    save_config(invalid, invalid_path)
    assert window.load_config_file(invalid_path) is True
    qapp.processEvents()
    assert "sin validar" in window.validation_label.text().lower()

    result = window.prepare_simulation()
    qapp.processEvents()
    assert result["ok"] is False
    assert window.controller.session is None
    assert "inválida" in window.validation_label.text().lower()
    messages = window.messages_view.toPlainText().lower()
    assert "inestable" in messages
    assert "no se prepar" in messages
    assert window.initial_temperature() is None
    assert window.obstacle_mask() is None


def test_window_prepares_session_queries_initial_state_and_invalidates(
    window_factory, qapp
):
    controller = GuiController(config=_short_config())
    window = window_factory(controller=controller)
    window.show()
    qapp.processEvents()

    result = window.prepare_simulation()
    qapp.processEvents()
    assert result["ok"] is True
    assert controller.session is not None
    assert controller.session.get_iteration() == 0
    assert controller.session.get_time() == 0.0
    assert "preparada" in window.status_label.text().lower()
    message = window.messages_view.toPlainText()
    assert "Sesión preparada" in message
    assert "campo inicial" in message
    assert "máscara de obstáculos" in message
    assert "componentes reales" in message

    temperature = window.initial_temperature()
    mask = window.obstacle_mask()
    assert temperature.shape == (5, 6, 7)
    assert float(temperature.min()) == pytest.approx(20.0)
    assert float(temperature.max()) == pytest.approx(80.0)
    assert mask.shape == (5, 6, 7)
    assert mask.dtype == np.bool_

    # Modificar un parametro invalida la sesion preparada.
    window.config_panel.max_time_spin.setValue(0.004)
    qapp.processEvents()
    assert controller.session is None
    assert "sin preparar" in window.status_label.text().lower()
    assert "sesión invalidada" in window.messages_view.toPlainText().lower()
    assert window.initial_temperature() is None
    assert window.obstacle_mask() is None


def test_window_identifies_provisional_dependencies(window_factory, qapp):
    controller = GuiController(
        config=_short_config(), dependencies=_mock_dependencies()
    )
    window = window_factory(controller=controller)
    window.show()
    qapp.processEvents()

    dep_text = window.dependencies_label.text().lower()
    assert "provisional" in dep_text
    assert "evidencia física" in dep_text

    result = window.prepare_simulation()
    qapp.processEvents()
    assert result["ok"] is True
    assert controller.session.uses_provisional is True
    messages = window.messages_view.toPlainText().lower()
    assert "provisional" in messages
    assert "evidencia física" in messages


def _short_interactive_config(
    *,
    shape: tuple[int, int, int] = (5, 6, 7),
    max_time: float = 0.012,
    distribution: str = "none",
    density: float = 0.0,
    seed: int | None = None,
) -> dict:
    config = set_resolution(get_default_config("baseline"), *shape, dx=0.001)
    config["run_id"] = "gui_real_short"
    config["experiment_id"] = "gui_test"
    config["simulation"]["max_time"] = max_time
    config["obstacles"] = {
        "distribution": distribution,
        "density": density,
        "seed": seed,
        "protect_hot_region": True,
    }
    return config


def _camera_vector(camera) -> np.ndarray:
    return np.asarray(
        [
            *camera.position,
            *camera.focal_point,
            *camera.up,
            float(camera.view_angle),
        ],
        dtype=float,
    )


def _wait_until(predicate, timeout_ms: int = 4000) -> bool:
    import time

    from PySide6.QtTest import QTest

    deadline = time.monotonic() + timeout_ms / 1000.0
    while not predicate() and time.monotonic() < deadline:
        QTest.qWait(5)
    return bool(predicate())


def test_simulation_controls_state_transitions_and_config_block(
    window_factory, qapp
):
    controller = GuiController(
        config=_short_interactive_config(max_time=0.012)
    )
    window = window_factory(controller=controller)
    window.show()
    qapp.processEvents()
    panel = window.simulation_panel
    config_panel = window.config_panel

    assert controller.state == "unprepared"
    assert panel.play_pause_button.isEnabled() is False
    assert panel.play_pause_button.icon().isNull() is False
    assert panel.step_button.isEnabled() is False
    assert panel.restart_button.isEnabled() is False
    assert panel.export_button.isEnabled() is False
    assert panel.speed_combo.isEnabled() is True
    # Existe un único botón dinámico de reproducción (los alias apuntan a él).
    assert panel.start_button is panel.play_pause_button
    assert panel.pause_button is panel.play_pause_button
    assert panel.resume_button is panel.play_pause_button

    window.prepare_simulation()
    qapp.processEvents()
    assert controller.state == "prepared"
    assert panel.play_pause_button.isEnabled() is True
    assert panel.play_pause_button.toolTip() == "Iniciar simulación"
    assert panel.step_button.isEnabled() is True
    assert panel.restart_button.isEnabled() is True
    assert panel.export_button.isEnabled() is False
    assert config_panel.is_editable is True
    assert window.action_prepare.isEnabled() is True

    panel.play_pause_button.click()
    qapp.processEvents()
    assert controller.state == "running"
    assert window._compute_timer.isActive() is True
    assert window._render_timer.isActive() is True
    assert panel.play_pause_button.isEnabled() is True
    assert panel.play_pause_button.toolTip() == "Pausar simulación"
    assert panel.step_button.isEnabled() is False
    assert panel.export_button.isEnabled() is False
    # Parametros fisicos/geometricos bloqueados en ejecucion.
    assert config_panel.is_editable is False
    assert config_panel.max_time_spin.isEnabled() is False
    assert config_panel.distribution_combo.isEnabled() is False
    assert config_panel.prepare_button.isEnabled() is False
    assert window.action_load.isEnabled() is False
    assert window.action_reset.isEnabled() is False
    # Los controles visuales siguen habilitados.
    if window.visualization_panel is not None:
        assert window.visualization_panel.controls.view_combo.isEnabled() is True

    panel.play_pause_button.click()
    qapp.processEvents()
    assert controller.state == "paused"
    assert window._compute_timer.isActive() is False
    assert window._render_timer.isActive() is False
    assert panel.play_pause_button.isEnabled() is True
    assert panel.play_pause_button.toolTip() == "Reanudar simulación"
    assert panel.step_button.isEnabled() is True
    assert config_panel.is_editable is False
    iteration_paused = controller.session.get_iteration()
    time_paused = controller.session.get_time()
    temperature_paused = controller.get_current_temperature()
    _wait_until(lambda: False, timeout_ms=120)
    assert controller.session.get_iteration() == iteration_paused
    assert controller.session.get_time() == pytest.approx(time_paused)
    np.testing.assert_array_equal(
        controller.get_current_temperature(), temperature_paused
    )

    panel.step_button.click()
    qapp.processEvents()
    assert controller.state == "paused"
    assert controller.session.get_iteration() == iteration_paused + 1
    assert config_panel.is_editable is False

    panel.play_pause_button.click()
    qapp.processEvents()
    assert controller.state == "running"
    assert window._compute_timer.isActive() is True
    assert panel.play_pause_button.toolTip() == "Pausar simulación"
    panel.play_pause_button.click()
    qapp.processEvents()
    assert controller.state == "paused"

    panel.restart_button.click()
    qapp.processEvents()
    assert controller.state == "prepared"
    assert controller.session.get_iteration() == 0
    assert controller.session.get_time() == pytest.approx(0.0)
    assert config_panel.is_editable is True
    assert panel.play_pause_button.isEnabled() is True
    assert panel.play_pause_button.toolTip() == "Iniciar simulación"
    assert window.metrics_panel.iteration_label.text().startswith("0 /")

    window.action_discard.trigger()
    qapp.processEvents()
    assert controller.state == "unprepared"
    assert controller.session is None
    assert config_panel.is_editable is True
    assert "sin preparar" in window.status_label.text().lower()
    if window.visualization_panel is not None:
        assert window.visualization_panel.viewer.is_initialized is False
    assert window.metrics_panel.time_label.text() == "—"


def test_timer_execution_finishes_updates_metrics_and_keeps_visual_controls(
    window_factory, qapp
):
    from PySide6.QtTest import QTest

    controller = GuiController(
        config=_short_interactive_config(
            max_time=0.030,
            distribution="random",
            density=0.15,
            seed=42,
        )
    )
    window = window_factory(
        controller=controller,
        compute_interval_ms=15,
        render_interval_ms=20,
        graph_interval_s=0.0,
    )
    window.show()
    qapp.processEvents()
    window.prepare_simulation()
    qapp.processEvents()

    panel = window.simulation_panel
    panel.speed_combo.setCurrentIndex(panel.speed_combo.findData(0.5))
    qapp.processEvents()
    assert controller.speed == pytest.approx(0.5)
    assert controller.config["simulation"]["dt"] == pytest.approx(0.001)

    panel.start_button.click()
    assert _wait_until(lambda: controller.session.get_iteration() >= 2, 2000)
    assert controller.state == "running"

    viewer = window.visualization_panel.viewer if window.visualization_panel else None
    if viewer is not None:
        window.visualization_panel.controls.view_combo.setCurrentIndex(
            window.visualization_panel.controls.view_combo.findData("XY")
        )
        window.visualization_panel.controls.opacity_slider.setValue(60)
        qapp.processEvents()
        assert viewer.mode == "slice"
        assert viewer.opacity == pytest.approx(0.6)
        camera = viewer.plotter.camera
        camera_before = _camera_vector(camera)
        geometry_before = viewer.geometry_revision

    updates_before = viewer.temperature_update_count if viewer is not None else 0
    assert _wait_until(
        lambda: viewer is None or viewer.temperature_update_count > updates_before,
        2000,
    )
    if viewer is not None:
        assert viewer.mode == "slice"
        assert viewer.geometry_revision == geometry_before
        camera_after = _camera_vector(camera)
        np.testing.assert_allclose(camera_after, camera_before)

    # Acelerar para terminar de forma automatica y no bloqueante.
    panel.speed_combo.setCurrentIndex(panel.speed_combo.findData(4.0))
    qapp.processEvents()
    assert _wait_until(lambda: controller.state == "finished", 4000)
    qapp.processEvents()
    assert controller.state == "finished"
    assert window._compute_timer.isActive() is False
    assert window._render_timer.isActive() is False
    assert panel.export_button.isEnabled() is True
    assert window.action_export.isEnabled() is True
    assert window.config_panel.is_editable is True
    assert "finalizada" in window.status_label.text().lower()

    metrics = window.metrics_panel
    snapshot = controller.metrics_snapshot()
    assert snapshot["time"] == pytest.approx(0.030)
    assert snapshot["progress"] == pytest.approx(1.0)
    assert metrics.time_label.text().startswith("0.0300 s")
    assert metrics.iteration_label.text().endswith("/ 30")
    assert metrics.progress_bar.value() == 100
    assert metrics.homogenization_label.text() in {"Homogeneizada", "No homogeneizada"}
    if snapshot["homogenization_time"] is None:
        assert metrics.homogenization_time_label.text() == "—"
    assert metrics.effective_diffusivity_label.text() == "No disponible"
    assert metrics.graph_update_count > 0
    assert metrics.history_length == len(controller.get_metrics_history())
    variance_data = metrics.variance_line.get_ydata()
    gradient_data = metrics.gradient_line.get_ydata()
    history = controller.get_metrics_history()
    assert len(variance_data) == len(history)
    assert len(gradient_data) == len(history)
    assert float(variance_data[0]) == pytest.approx(
        history[0]["temperature_variance"]
    )
    assert float(gradient_data[-1]) == pytest.approx(
        history[-1]["thermal_gradient"]
    )
    messages = window.messages_view.toPlainText().lower()
    assert "simulación iniciada" in messages
    assert "simulación finalizada" in messages


def test_manual_step_and_pause_keep_camera_and_reset_restores_exact_state(
    window_factory, qapp
):
    config = _short_interactive_config(
        max_time=0.010,
        distribution="random",
        density=0.15,
        seed=7,
    )
    controller = GuiController(config=config)
    window = window_factory(
        controller=controller,
        compute_interval_ms=30,
        render_interval_ms=30,
        graph_interval_s=0.0,
    )
    window.show()
    qapp.processEvents()
    window.prepare_simulation()
    qapp.processEvents()

    initial_temperature = window.initial_temperature().copy()
    initial_mask = window.obstacle_mask().copy()
    viewer = window.visualization_panel.viewer if window.visualization_panel else None
    if viewer is not None:
        camera = viewer.plotter.camera
        viewer.rotate_camera(25.0)
        camera_rotated = _camera_vector(camera)

    window.simulation_panel.step_button.click()
    qapp.processEvents()
    assert controller.state == "prepared"
    assert controller.session.get_iteration() == 1
    assert window.metrics_panel.iteration_label.text().startswith("1 /")
    if viewer is not None:
        np.testing.assert_allclose(_camera_vector(camera), camera_rotated)
    assert not np.array_equal(controller.get_current_temperature(), initial_temperature)

    window.simulation_panel.start_button.click()
    assert _wait_until(lambda: controller.session.get_iteration() > 1, 2000)
    window.simulation_panel.pause_button.click()
    qapp.processEvents()
    assert controller.state == "paused"
    paused_iteration = controller.session.get_iteration()
    paused_time = controller.session.get_time()
    window.simulation_panel.step_button.click()
    qapp.processEvents()
    assert controller.session.get_iteration() == paused_iteration + 1

    window.simulation_panel.reset_button.click()
    qapp.processEvents()
    assert controller.state == "prepared"
    assert controller.session.get_iteration() == 0
    assert controller.session.get_time() == pytest.approx(0.0)
    np.testing.assert_array_equal(controller.get_current_temperature(), initial_temperature)
    np.testing.assert_array_equal(controller.get_obstacle_mask(), initial_mask)
    if viewer is not None:
        np.testing.assert_allclose(_camera_vector(camera), camera_rotated)
    assert window.metrics_panel.iteration_label.text().startswith("0 /")
    assert window.metrics_panel.progress_bar.value() == 0
    assert "reiniciada" in window.messages_view.toPlainText().lower()


def test_window_export_results_interactive_and_rejects_overwrite(
    window_factory, qapp, tmp_path
):
    controller = GuiController(config=_short_interactive_config(max_time=0.008))
    window = window_factory(
        controller=controller,
        compute_interval_ms=15,
        render_interval_ms=20,
        graph_interval_s=0.0,
    )
    window.show()
    qapp.processEvents()
    window.prepare_simulation()
    qapp.processEvents()
    assert window.export_results_to(tmp_path / "before_finish") is None
    assert not (tmp_path / "before_finish").exists()

    window.simulation_panel.speed_combo.setCurrentIndex(
        window.simulation_panel.speed_combo.findData(4.0)
    )
    qapp.processEvents()
    window.simulation_panel.start_button.click()
    assert _wait_until(lambda: controller.state == "finished", 3000)
    qapp.processEvents()
    assert window.action_export.isEnabled() is True

    output = tmp_path / "gui_export"
    paths = window.export_results_to(output)
    qapp.processEvents()
    assert paths is not None
    metadata = json.loads((output / "metadata.json").read_text(encoding="utf-8"))
    assert metadata["origin"] == "experimental"
    assert metadata["interactive"] is True
    assert metadata["execution_mode"] == "interactive"
    assert metadata["source"] == "gui_interactive"
    assert "exportados" in window.messages_view.toPlainText().lower()

    before = (output / "summary.csv").read_bytes()
    assert window.export_results_to(output) is None
    qapp.processEvents()
    assert (output / "summary.csv").read_bytes() == before
    assert "no se pudieron exportar" in window.messages_view.toPlainText().lower()


def test_metrics_panel_formats_unavailable_values_and_throttles_graphs(qapp):
    from gui.metrics_panel import MetricsPanel

    panel = MetricsPanel(graph_interval_s=100.0)
    history = [
        {
            "time": 0.0,
            "temperature_variance": 10.0,
            "thermal_gradient": 5.0,
        },
        {
            "time": 1.0,
            "temperature_variance": 4.0,
            "thermal_gradient": 2.0,
        },
    ]
    snapshot = {
        "prepared": True,
        "time": 1.0,
        "max_time": 2.0,
        "iteration": 10,
        "max_iterations": 20,
        "progress": 0.5,
        "temperature_mean": 30.0,
        "temperature_min": 20.0,
        "temperature_max": 40.0,
        "temperature_variance": 4.0,
        "thermal_gradient": 2.0,
        "homogenized": False,
        "homogenization_time": None,
        "effective_diffusivity": None,
        "effective_diffusivity_r2": None,
    }
    panel.update_metrics(snapshot, history=history, force=True)
    assert panel.time_label.text() == "1.0000 s / 2.0000 s"
    assert panel.iteration_label.text() == "10 / 20"
    assert panel.progress_label.text() == "50.0 %"
    assert panel.progress_bar.value() == 50
    assert panel.temperature_min_label.text() == "20.000 °C"
    assert panel.temperature_max_label.text() == "40.000 °C"
    assert panel.temperature_mean_label.text() == "30.000 °C"
    assert panel.variance_label.text() == "4.0000 K²"
    assert panel.gradient_label.text() == "2.0000 K/m"
    assert panel.homogenization_label.text() == "No homogeneizada"
    assert panel.homogenization_time_label.text() == "—"
    assert panel.effective_diffusivity_label.text() == "No disponible"
    assert panel.graph_update_count == 1
    np.testing.assert_allclose(panel.variance_line.get_xdata(), [0.0, 1.0])
    np.testing.assert_allclose(panel.variance_line.get_ydata(), [10.0, 4.0])
    np.testing.assert_allclose(panel.gradient_line.get_ydata(), [5.0, 2.0])

    # Segunda llamada sin force: etiquetas si, grafica limitada.
    updated = dict(snapshot)
    updated["temperature_mean"] = 31.0
    updated["homogenized"] = True
    updated["homogenization_time"] = 0.75
    updated["effective_diffusivity"] = 0.0002
    updated["effective_diffusivity_r2"] = 0.98
    panel.update_metrics(updated, history=history, force=False)
    assert panel.temperature_mean_label.text() == "31.000 °C"
    assert panel.homogenization_label.text() == "Homogeneizada"
    assert panel.homogenization_time_label.text() == "0.7500 s"
    assert "0.0002" in panel.effective_diffusivity_label.text()
    assert "R²" in panel.effective_diffusivity_label.text()
    assert panel.graph_update_count == 1
    assert panel.label_update_count == 2

    panel.update_metrics(updated, history=history, force=True)
    assert panel.graph_update_count == 2
    full_redraws_after_scale = panel.graph_full_redraw_count

    # Nuevos puntos dentro de la misma escala usan blitting (sin redibujado total).
    for offset in range(1, 4):
        next_snapshot = dict(updated)
        next_snapshot["time"] = 1.0 + offset * 0.1
        next_history = history + [
            {
                "time": 1.0 + offset * 0.1,
                "temperature_variance": 3.0,
                "thermal_gradient": 1.5,
            }
        ]
        panel.update_metrics(next_snapshot, history=next_history, force=True)
    assert panel.graph_update_count == 5
    assert panel.graph_full_redraw_count == full_redraws_after_scale

    # Valores faltantes no se representan como cero.
    panel.clear()
    assert panel.time_label.text() == "—"
    assert panel.iteration_label.text() == "—"
    assert panel.progress_label.text() == "—"
    assert panel.variance_label.text() == "—"
    assert panel.gradient_label.text() == "—"
    assert panel.homogenization_time_label.text() == "—"
    assert panel.effective_diffusivity_label.text() == "No disponible"
    assert panel.history_length == 0


def test_metrics_panel_can_be_collapsed_and_restored(window_factory, qapp):
    controller = GuiController(config=_short_interactive_config(max_time=0.010))
    window = window_factory(controller=controller)
    window.show()
    qapp.processEvents()
    window.prepare_simulation()
    qapp.processEvents()

    assert window.metrics_visible is True
    assert window.metrics_scroll.isHidden() is False
    assert window.action_toggle_metrics.isChecked() is True
    if window.visualization_panel is not None:
        assert window.visualization_panel.controls.metrics_button.isChecked() is True
        window.visualization_panel.controls.metrics_button.click()
        qapp.processEvents()
        assert window.metrics_visible is False
        assert window.metrics_scroll.isHidden() is True
        assert window.action_toggle_metrics.isChecked() is False
        assert window.visualization_panel.controls.metrics_button.isChecked() is False
        assert controller.session is not None

        window.action_toggle_metrics.setChecked(True)
        qapp.processEvents()
        assert window.metrics_visible is True
        assert window.metrics_scroll.isHidden() is False
        assert window.visualization_panel.controls.metrics_button.isChecked() is True

    window.set_metrics_visible(False)
    qapp.processEvents()
    assert window.metrics_visible is False
    window.set_metrics_visible(True)
    qapp.processEvents()
    assert window.metrics_visible is True


def test_large_grid_warnings_do_not_block_configuration(window_factory, qapp):
    window = window_factory()
    window.show()
    qapp.processEvents()
    window.controller.set_grid(50, 50, 50)
    qapp.processEvents()
    info = window.config_panel.grid_info_label.text()
    assert "125000" in info
    assert "Malla grande" in info

    window.controller.set_grid(100, 100, 100)
    qapp.processEvents()
    info = window.config_panel.grid_info_label.text()
    assert "1000000" in info
    assert "Malla muy grande" in info
    # Solo es una advertencia: la configuracion sigue siendo editable/valida.
    assert window.config_panel.is_editable is True
    assert window.controller.config["domain"]["grid_shape"] == [100, 100, 100]


def test_async_worker_path_handles_pause_reset_and_close(window_factory, qapp):
    import time

    config = _short_interactive_config(
        shape=(5, 6, 7), max_time=0.050, distribution="random", density=0.10, seed=5
    )
    controller = GuiController(config=config)
    window = window_factory(
        controller=controller,
        compute_interval_ms=5,
        render_interval_ms=5,
        compute_time_budget_s=0.001,
        async_cell_threshold=1,
    )
    window.show()
    qapp.processEvents()
    window.prepare_simulation()
    qapp.processEvents()
    session = controller.session
    original_step = session.step

    def slow_step(n: int = 1):
        time.sleep(0.04)
        return original_step(n)

    session.step = slow_step  # type: ignore[method-assign]
    window.simulation_panel.start_button.click()
    assert _wait_until(lambda: window.async_blocks_started >= 1, 2000)
    assert controller.state == "running"
    window.pause_simulation()
    assert _wait_until(lambda: controller.state == "paused", 2000)
    paused_iteration = controller.session.get_iteration()
    paused_time = controller.session.get_time()
    _wait_until(lambda: False, timeout_ms=150)
    assert controller.session.get_iteration() == paused_iteration
    assert controller.session.get_time() == pytest.approx(paused_time)
    assert window._advance_thread is None

    window.reset_simulation()
    qapp.processEvents()
    assert controller.state == "prepared"
    assert controller.session.get_iteration() == 0
    assert controller.session.get_time() == pytest.approx(0.0)
    session.step = original_step  # type: ignore[method-assign]


def test_close_during_running_stops_timers_and_releases_resources(
    window_factory, qapp
):
    import time

    controller = GuiController(
        config=_short_interactive_config(max_time=0.050)
    )
    window = window_factory(
        controller=controller,
        compute_interval_ms=10,
        render_interval_ms=10,
    )
    window.show()
    qapp.processEvents()
    window.prepare_simulation()
    qapp.processEvents()
    window.simulation_panel.start_button.click()
    assert _wait_until(
        lambda: controller.session is not None
        and controller.session.get_iteration() >= 1,
        2000,
    )
    window.close()
    qapp.processEvents()
    assert window._compute_timer.isActive() is False
    assert window._render_timer.isActive() is False
    assert window._listener not in controller._listeners
    if window.visualization_panel is not None:
        assert window.visualization_panel.viewer.is_initialized is False
    assert window.metrics_panel.time_label.text() == "—"


def test_repeated_prepare_reset_discard_does_not_accumulate(
    window_factory, qapp
):
    config = _short_interactive_config(
        shape=(5, 6, 7), max_time=0.010, distribution="ordered", density=0.15
    )
    controller = GuiController(config=config)
    window = window_factory(
        controller=controller,
        compute_interval_ms=10,
        render_interval_ms=10,
        graph_interval_s=0.0,
    )
    window.show()
    qapp.processEvents()
    actor_counts: list[int] = []
    for _ in range(3):
        prepared = window.prepare_simulation()
        qapp.processEvents()
        assert prepared["ok"] is True
        assert len(controller._listeners) == 1
        if window.visualization_panel is not None:
            viewer = window.visualization_panel.viewer
            actor_counts.append(len(viewer.plotter.renderer.actors))
            assert len(list(viewer.plotter.scalar_bars.keys())) == 1
            assert len(viewer.plotter.renderer.actors) <= 5
        window.step_simulation()
        qapp.processEvents()
        window.reset_simulation()
        qapp.processEvents()
        assert controller.state == "prepared"
        assert controller.session.get_iteration() == 0
        assert len(controller.get_metrics_history()) == 1
        window.discard_session()
        qapp.processEvents()
        assert controller.state == "unprepared"
        assert controller.session is None
        if window.visualization_panel is not None:
            assert window.visualization_panel.viewer.is_initialized is False
        assert window.metrics_panel.time_label.text() == "—"
    if actor_counts:
        assert max(actor_counts) == min(actor_counts)

    # Cambios repetidos de configuracion no dejan sesiones ni errores residuals.
    for distribution in ("random", "ordered", "grouped", "none"):
        controller.set_distribution(distribution)
        qapp.processEvents()
        assert controller.state == "unprepared"
        assert controller.session is None
    assert controller.config["obstacles"]["distribution"] == "none"


def test_gui_launch_message_when_pyside6_missing(monkeypatch, capsys):
    import builtins

    original_import = builtins.__import__

    def blocking_import(name, *args, **kwargs):
        if name == "PySide6" or name.startswith("PySide6."):
            raise ImportError("PySide6 no disponible")
        return original_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", blocking_import)
    code = launch([])
    assert code == 1
    output = capsys.readouterr().out.lower()
    assert "pyside6" in output
    assert "pip install" in output

# ---------------------------------------------------------------------------
# Rediseño visual V0.9.1
# ---------------------------------------------------------------------------


def test_v091_dark_theme_palette_and_stylesheet(window_factory, qapp):
    from gui.theme import PALETTE, build_stylesheet

    expected = {
        "bg": "#191D24",
        "panel": "#232932",
        "viewer": "#10151D",
        "control": "#303844",
        "border": "#38414D",
        "text": "#E1E7EF",
        "text_muted": "#A5B0BF",
        "accent": "#79ADF0",
        "primary": "#376EB5",
    }
    for key, value in expected.items():
        assert PALETTE[key] == value
    qss = build_stylesheet()
    for token in (
        *expected.values(),
        "QMenu",
        "QComboBox",
        "QSlider",
        "QSpinBox",
        "QToolTip",
        "QScrollBar",
        "QPushButton",
    ):
        assert token in qss

    window = window_factory()
    window.show()
    qapp.processEvents()
    assert window.styleSheet() == qss
    if window.visualization_panel is not None:
        background = window.visualization_panel.viewer.plotter.renderer.GetBackground()
        expected_rgb = (
            int(expected["viewer"][1:3], 16) / 255.0,
            int(expected["viewer"][3:5], 16) / 255.0,
            int(expected["viewer"][5:7], 16) / 255.0,
        )
        assert background == pytest.approx(expected_rgb, abs=1e-3)


def test_v091_three_panel_layout_and_playback_bar(window_factory, qapp):
    window = window_factory()
    window.resize(1280, 820)
    window.show()
    qapp.processEvents()

    assert window.horizontal_splitter.count() == 3
    sizes = window.horizontal_splitter.sizes()
    total = sum(sizes)
    assert total > 0
    ratios = [size / total for size in sizes]
    assert 0.18 <= ratios[0] <= 0.205
    assert 0.57 <= ratios[1] <= 0.63
    assert 0.18 <= ratios[2] <= 0.23
    assert window.horizontal_splitter.widget(0) is window.config_scroll
    assert window.config_scroll.widget().objectName() == "leftPanel"
    assert window.horizontal_splitter.widget(1) is window.center_frame
    assert window.center_frame.objectName() == "centerPanel"
    assert window.metrics_scroll.widget() is window.metrics_panel
    assert window.playback_panel is window.simulation_panel
    assert window.playback_panel.objectName() == "playbackBar"
    if window.visualization_panel is not None:
        center_layout = window.center_frame.layout()
        assert center_layout.indexOf(window.visualization_panel) >= 0
        assert center_layout.indexOf(window.playback_panel) > center_layout.indexOf(
            window.visualization_panel
        )

    # Barra de reproducción y alias únicos de progreso/tiempo/iteración.
    panel = window.playback_panel
    assert panel.time_label is window.metrics_panel.time_label
    assert panel.iteration_label is window.metrics_panel.iteration_label
    assert panel.progress_bar is window.metrics_panel.progress_bar
    assert panel.progress_label is window.metrics_panel.progress_label
    assert hasattr(window.action_export, "trigger")
    assert panel.export_button.toolTip()
    for button in (
        panel.restart_button,
        panel.play_pause_button,
        panel.step_button,
        panel.export_button,
    ):
        assert button.icon().isNull() is False
        assert button.toolTip()


def test_v091_collapsible_sections_and_single_prepare_button(
    window_factory, qapp
):
    from PySide6.QtWidgets import QPushButton

    window = window_factory()
    window.show()
    qapp.processEvents()
    panel = window.config_panel
    assert panel.advanced_section.is_expanded() is False
    assert panel.advanced_section.content.isHidden() is True
    assert panel.physical_section.is_expanded() is False
    assert panel.physical_section.content.isHidden() is True
    assert panel.physical_section.header_button.text() == "Condiciones físicas"
    panel.physical_section.header_button.click()
    qapp.processEvents()
    assert panel.physical_section.is_expanded() is True
    assert panel.physical_section.content.isHidden() is False
    panel.physical_section.header_button.click()
    qapp.processEvents()
    assert panel.physical_section.is_expanded() is False

    buttons = panel.findChildren(QPushButton)
    assert buttons == [panel.prepare_button]
    assert not hasattr(panel, "validate_button")
    assert "Preparar simulación" in panel.prepare_button.text()
    assert panel.prepare_button.objectName() == "primaryButton"
    assert panel.prepare_button.toolTip()


def test_v091_auto_prepare_baseline_without_running(window_factory, qapp):
    window = window_factory(auto_prepare=True)
    window.show()
    qapp.processEvents()
    assert window.controller.state == "prepared"
    assert window.controller.session is not None
    assert window._compute_timer.isActive() is False
    assert window._render_timer.isActive() is False
    assert "preparada" in window.status_label.text().lower()
    assert "correcta" in window.validation_label.text().lower()
    assert window.playback_panel.play_pause_button.isEnabled() is True
    assert (
        window.playback_panel.play_pause_button.toolTip()
        == "Iniciar simulación"
    )
    if window.visualization_panel is not None:
        viewer = window.visualization_panel.viewer
        assert viewer.is_initialized is True
        assert viewer.volume_mesh is not None
        assert viewer.display_mode == "thermal"
    assert window.metrics_panel.temperature_mean_label.text() != "—"
    assert window.metrics_panel.history_length >= 1


def test_v091_status_bar_log_panel_and_critical_alert(
    window_factory, qapp, tmp_path
):
    window = window_factory()
    window.show()
    qapp.processEvents()
    assert window.status_label.isVisible() is True
    assert window.validation_label.isVisible() is True
    assert window.dependencies_label.isVisible() is True
    assert window.log_toggle_button.isVisible() is True
    assert window.log_panel.isHidden() is True
    assert window.vertical_splitter.count() == 2

    window.log_toggle_button.click()
    qapp.processEvents()
    assert window.log_panel.isHidden() is False
    assert window.log_visible is True
    assert window.messages_view.isVisible() is True
    assert window.action_toggle_log.isChecked() is True
    window.log_close_button.click()
    qapp.processEvents()
    assert window.log_panel.isHidden() is True
    assert window.action_toggle_log.isChecked() is False
    window.action_toggle_log.trigger()
    qapp.processEvents()
    assert window.log_visible is True

    valid = _short_interactive_config(max_time=0.012)
    invalid = copy.deepcopy(valid)
    invalid["simulation"]["dt"] = 0.01
    invalid_path = tmp_path / "invalid_v091.json"
    save_config(invalid, invalid_path)
    valid_path = tmp_path / "valid_v091.json"
    save_config(valid, valid_path)

    assert window.load_config_file(invalid_path) is True
    qapp.processEvents()
    assert window.alert_banner.isHidden() is True
    result = window.prepare_simulation()
    qapp.processEvents()
    assert result["ok"] is False
    # El error crítico queda visible aunque el registro esté contraído.
    window.set_log_visible(False)
    qapp.processEvents()
    assert window.log_panel.isHidden() is True
    assert window.alert_banner.isHidden() is False
    assert "inestable" in window.alert_banner.text().lower()
    assert window.alert_banner.isVisible() is True

    assert window.load_config_file(valid_path) is True
    qapp.processEvents()
    assert window.alert_banner.isHidden() is True


def test_v091_metrics_panel_empty_graph_state(qapp):
    from gui.metrics_panel import MetricsPanel

    panel = MetricsPanel(graph_interval_s=100.0)
    panel.show()
    qapp.processEvents()
    assert panel.variance_empty_text.get_visible() is True
    assert panel.gradient_empty_text.get_visible() is True
    assert panel.variance_empty_text.get_text() == "Sin datos"
    snapshot = {
        "prepared": True,
        "time": 0.0,
        "max_time": 2.0,
        "iteration": 0,
        "max_iterations": 2000,
        "progress": 0.0,
        "temperature_min": 20.0,
        "temperature_max": 80.0,
        "temperature_mean": 20.5,
        "temperature_variance": 28.0,
        "thermal_gradient": 200.0,
        "homogenized": False,
        "homogenization_time": None,
        "effective_diffusivity": None,
    }
    panel.update_metrics(snapshot, history=[], force=True)
    assert panel.variance_empty_text.get_visible() is True
    panel.update_metrics(
        snapshot,
        history=[
            {
                "time": 0.0,
                "temperature_variance": 28.0,
                "thermal_gradient": 200.0,
            }
        ],
        force=True,
    )
    assert panel.variance_empty_text.get_visible() is False
    assert panel.gradient_empty_text.get_visible() is False
    assert len(panel.variance_line.get_xdata()) == 1
    panel.clear()
    qapp.processEvents()
    assert panel.variance_empty_text.get_visible() is True
    assert len(panel.variance_line.get_xdata()) == 0
    panel.close()

def test_v091_thermal_controls_modes_badge_and_obstacle_opacity(
    window_factory, qapp
):
    controller = GuiController(
        config=_short_interactive_config(
            max_time=0.012,
            distribution="random",
            density=0.15,
            seed=42,
        )
    )
    window = window_factory(controller=controller, auto_prepare=True)
    window.show()
    qapp.processEvents()
    assert window.visualization_panel is not None
    controls = window.visualization_panel.controls
    viewer = window.visualization_panel.viewer
    assert controls.display_mode == "thermal"
    assert controls.thermal_controls.isHidden() is False
    assert controls.transparent_controls.isHidden() is True
    assert viewer.obstacle_actor is not None

    controls.display_mode_combo.setCurrentIndex(
        controls.display_mode_combo.findData("transparent")
    )
    qapp.processEvents()
    assert viewer.display_mode == "transparent"
    assert controls.transparent_controls.isHidden() is False
    assert controls.thermal_controls.isHidden() is True
    controls.opacity_slider.setValue(42)
    qapp.processEvents()
    assert viewer.opacity == pytest.approx(0.42)
    assert viewer.field_actor.GetProperty().GetOpacity() == pytest.approx(0.42)
    obstacle_field_opacity = viewer.field_actor.GetProperty().GetOpacity()
    controls.obstacle_opacity_slider.setValue(30)
    qapp.processEvents()
    assert viewer.obstacle_opacity == pytest.approx(0.30)
    assert viewer.obstacle_actor.GetProperty().GetOpacity() == pytest.approx(0.30)
    assert viewer.field_actor.GetProperty().GetOpacity() == pytest.approx(
        obstacle_field_opacity
    )
    controls.obstacles_checkbox.setChecked(False)
    qapp.processEvents()
    assert viewer.obstacle_actor.GetVisibility() == 0
    assert viewer.field_actor.GetVisibility() == 1

    controls.display_mode_combo.setCurrentIndex(
        controls.display_mode_combo.findData("thermal")
    )
    qapp.processEvents()
    assert viewer.display_mode == "thermal"
    assert controls.thermal_controls.isHidden() is False
    controls.thermal_behavior_combo.setCurrentIndex(
        controls.thermal_behavior_combo.findData("adaptive")
    )
    qapp.processEvents()
    assert viewer.thermal_behavior == "adaptive"
    assert controls.thermal_mode_badge.text() == "Adaptativo"
    assert controls.thermal_mode_badge.objectName() == "adaptiveBadge"
    controls.sensitivity_slider.setValue(200)
    qapp.processEvents()
    assert viewer.thermal_sensitivity == pytest.approx(2.0)
    assert controls.sensitivity_label.text() == "200 %"
    # Los controles visuales no modifican la configuración ni la sesión.
    assert controller.state == "prepared"
    assert controller.revision >= 0

# ---------------------------------------------------------------------------
# Refinamiento V0.9.2
# ---------------------------------------------------------------------------


def test_v092_compact_view_buttons_grid_obstacles_and_panel_toggle(
    window_factory, qapp
):
    window = window_factory(auto_prepare=True)
    window.resize(1280, 820)
    window.show()
    qapp.processEvents()
    assert window.visualization_panel is not None
    controls = window.visualization_panel.controls
    viewer = window.visualization_panel.viewer

    # La barra tiene dos filas compactas y botones de vista visibles.
    assert controls.layout().count() == 2
    assert controls.view_combo.isVisible() is False
    assert controls.view_3d_button.isChecked() is True
    for button in (
        controls.view_3d_button,
        controls.view_xy_button,
        controls.view_xz_button,
        controls.view_yz_button,
    ):
        assert button.isVisible() is True
        assert button.isEnabled() is True
        assert button.toolTip()
    assert controls.slice_slider.isVisible() is False
    assert controls.slice_label.isVisible() is False

    # Sin obstáculos, los controles de obstáculos quedan deshabilitados.
    assert controls.obstacles_available is False
    assert controls.obstacles_checkbox.isEnabled() is False
    assert controls.obstacle_opacity_slider.isEnabled() is False
    assert "no contiene obstáculos" in controls.obstacles_checkbox.toolTip().lower()
    assert viewer.obstacle_actor is None

    # Botones compactos de corte y selector de posición visible solo en cortes.
    controls.view_xy_button.click()
    qapp.processEvents()
    assert viewer.mode == "slice"
    assert viewer.slice_axis == "XY"
    assert controls.current_view_mode() == "XY"
    assert controls.view_xy_button.isChecked() is True
    assert controls.slice_slider.isVisible() is True
    assert controls.slice_label.isVisible() is True
    assert " / " in controls.slice_label.text()
    controls.slice_slider.setValue(3)
    qapp.processEvents()
    assert viewer.slice_index == 3
    assert "3 /" in controls.slice_label.text()
    controls.view_xz_button.click()
    qapp.processEvents()
    assert viewer.slice_axis == "XZ"
    controls.view_3d_button.click()
    qapp.processEvents()
    assert viewer.mode == "full"
    assert controls.slice_slider.isVisible() is False
    assert controls.slice_label.isVisible() is False

    # Cuadrícula conmutable sin perder los ejes ni el indicador de orientación.
    bounds_actor = viewer.bounds_axes_actor
    assert bounds_actor is not None
    assert viewer.grid_visible is True
    assert bounds_actor.GetDrawXGridlines() is True
    controls.grid_toggle_button.click()
    qapp.processEvents()
    assert viewer.grid_visible is False
    assert bounds_actor.GetDrawXGridlines() is False
    assert bounds_actor.GetVisibility() == 1
    assert window.action_toggle_grid.isChecked() is False
    window.action_toggle_grid.trigger()
    qapp.processEvents()
    assert viewer.grid_visible is True
    assert controls.grid_toggle_button.isChecked() is True
    assert bounds_actor.GetDrawXGridlines() is True

    # Ocultar el panel izquierdo amplía el visor y se puede restaurar.
    assert window.config_visible is True
    assert controls.config_toggle_button.isChecked() is True
    before_width = window.center_frame.width()
    controls.config_toggle_button.click()
    qapp.processEvents()
    assert window.config_visible is False
    assert window.config_scroll.isHidden() is True
    assert window.action_toggle_config.isChecked() is False
    assert window.center_frame.width() > before_width
    window.action_toggle_config.trigger()
    qapp.processEvents()
    assert window.config_visible is True
    assert window.config_scroll.isHidden() is False
    assert controls.config_toggle_button.isChecked() is True
    assert window.action_toggle_config.shortcut().toString() == "Ctrl+B"


def test_v092_obstacle_controls_enabled_with_obstacles(
    window_factory, qapp
):
    controller = GuiController(
        config=_short_interactive_config(
            max_time=0.012,
            distribution="random",
            density=0.20,
            seed=42,
        )
    )
    window = window_factory(controller=controller, auto_prepare=True)
    window.show()
    qapp.processEvents()
    controls = window.visualization_panel.controls
    viewer = window.visualization_panel.viewer
    assert viewer.obstacle_actor is not None
    assert controls.obstacles_available is True
    assert controls.obstacles_checkbox.isEnabled() is True
    assert controls.obstacle_opacity_slider.isEnabled() is True
    assert controls.obstacle_opacity == pytest.approx(0.55)
    assert viewer.obstacle_opacity == pytest.approx(0.55)
    controls.obstacles_checkbox.setChecked(False)
    qapp.processEvents()
    assert controls.obstacle_opacity_slider.isEnabled() is False
    assert viewer.obstacle_actor.GetVisibility() == 0
    controls.obstacles_checkbox.setChecked(True)
    qapp.processEvents()
    assert controls.obstacle_opacity_slider.isEnabled() is True
    controls.obstacle_opacity_slider.setValue(35)
    qapp.processEvents()
    assert viewer.obstacle_actor.GetProperty().GetOpacity() == pytest.approx(0.35)
    assert viewer.obstacle_actor.GetProperty().GetColor() == pytest.approx(
        (139 / 255.0, 149 / 255.0, 165 / 255.0), abs=1e-3
    )


def test_v092_metrics_sans_serif_tabular_and_scientific_values(qapp):
    from PySide6.QtGui import QFontInfo

    from gui.metrics_panel import MetricsPanel

    panel = MetricsPanel(graph_interval_s=100.0)
    panel.show()
    qapp.processEvents()
    label = panel.temperature_mean_label
    assert "Segoe UI" in label.styleSheet()
    assert "15px" in label.styleSheet()
    assert QFontInfo(label.font()).fixedPitch() is False
    assert len(label.font().featureTags()) >= 1
    snapshot = {
        "prepared": True,
        "time": 0.1,
        "max_time": 2.0,
        "iteration": 100,
        "max_iterations": 2000,
        "progress": 0.05,
        "temperature_mean": 20.48,
        "temperature_min": 20.0,
        "temperature_max": 21.0,
        "temperature_variance": 1.25e-7,
        "thermal_gradient": 2.5e-5,
        "homogenized": True,
        "homogenization_time": 0.3305,
        "effective_diffusivity": 5e-8,
        "effective_diffusivity_r2": 0.99,
    }
    panel.update_metrics(snapshot, history=[], force=True)
    assert panel.variance_label.text() == "1.250e-07 K²"
    assert panel.gradient_label.text() == "2.500e-05 K/m"
    assert "e" in panel.effective_diffusivity_label.text().lower()
    assert panel.temperature_mean_label.text() == "20.480 °C"
    assert panel.homogenization_label.text() == "Homogeneizada"
    assert panel.homogenization_time_label.text() == "0.3305 s"
    zero_snapshot = dict(snapshot)
    zero_snapshot["temperature_variance"] = 0.0
    zero_snapshot["thermal_gradient"] = 0.0
    panel.update_metrics(zero_snapshot, history=[], force=True)
    assert panel.variance_label.text() == "0.0000 K²"
    assert panel.gradient_label.text() == "0.0000 K/m"
    panel.close()

# ---------------------------------------------------------------------------
# V0.9.3: región caliente avanzada y fuente térmica permanente
# ---------------------------------------------------------------------------


def _source_config(*, max_time: float = 0.010, density: float = 0.15) -> dict:
    config = _short_interactive_config(
        shape=(7, 7, 7),
        max_time=max_time,
        distribution="random",
        density=density,
        seed=42,
    )
    config["initial_conditions"]["hot_region_size"] = [0.005, 0.005, 0.005]
    config["initial_conditions"]["maintain_hot_temperature"] = True
    return config


def test_v093_advanced_hot_region_controls_sync_and_prepare(
    window_factory, qapp
):
    from PySide6.QtWidgets import QCheckBox, QSpinBox

    window = window_factory()
    window.show()
    qapp.processEvents()
    panel = window.config_panel
    assert panel.advanced_section.is_expanded() is False
    assert panel.advanced_section.content.isHidden() is True
    assert isinstance(panel.hot_region_x_spin, QSpinBox)
    assert isinstance(panel.hot_region_y_spin, QSpinBox)
    assert isinstance(panel.hot_region_z_spin, QSpinBox)
    assert panel.hot_region_x_spin.value() == 5
    assert panel.hot_region_y_spin.value() == 5
    assert panel.hot_region_z_spin.value() == 5
    assert isinstance(panel.maintain_hot_temperature_checkbox, QCheckBox)
    assert panel.maintain_hot_temperature_checkbox.isChecked() is False
    assert panel.maintain_hot_temperature_checkbox.text() == (
        "Mantener temperatura de la región caliente"
    )
    assert panel.source_indicator.isHidden() is True
    assert panel.hot_x_spin is panel.hot_region_x_spin
    assert panel.hot_y_spin is panel.hot_region_y_spin
    assert panel.hot_z_spin is panel.hot_region_z_spin

    panel.advanced_section.header_button.click()
    qapp.processEvents()
    panel.hot_region_x_spin.setValue(3)
    panel.hot_region_y_spin.setValue(5)
    panel.hot_region_z_spin.setValue(7)
    qapp.processEvents()
    assert window.controller.config["initial_conditions"][
        "hot_region_size"
    ] == pytest.approx([0.003, 0.005, 0.007])
    assert window.controller.state == "unprepared"
    panel.maintain_hot_temperature_checkbox.setChecked(True)
    qapp.processEvents()
    assert window.controller.config["initial_conditions"][
        "maintain_hot_temperature"
    ] is True
    assert panel.source_indicator.isHidden() is False
    assert "fuente térmica" in panel.source_indicator.text().lower()

    prepared = window.prepare_simulation()
    qapp.processEvents()
    assert prepared["ok"] is True
    controller = window.controller
    assert controller.session is not None
    assert controller.session.maintain_hot_temperature is True
    assert controller.session.simulator.maintain_hot_temperature is True
    assert controller.session.simulator.fixed_temperature == pytest.approx(80.0)
    fixed_mask = controller.session.simulator.fixed_temperature_mask
    assert fixed_mask is not None
    assert int(fixed_mask.sum()) == 3 * 5 * 7
    temperature = controller.get_initial_temperature()
    assert int((temperature == 80.0).sum()) == 3 * 5 * 7
    if window.visualization_panel is not None:
        np.testing.assert_allclose(
            window.visualization_panel.viewer.current_temperature, temperature
        )
    assert (
        window.metrics_panel.effective_diffusivity_label.text()
        == "No aplicable (fuente térmica)"
    )
    assert window.metrics_panel.source_warning_label.isHidden() is False
    messages = window.messages_view.toPlainText().lower()
    assert "conservación de energía" in messages
    assert "fuente térmica permanente" in messages

    # Paso manual: la región fija permanece a 80 °C y el entorno se calienta.
    window.step_simulation()
    qapp.processEvents()
    stepped = controller.get_current_temperature()
    np.testing.assert_allclose(stepped[fixed_mask], 80.0, rtol=0.0, atol=1e-12)
    assert np.any(stepped[(~fixed_mask) & (temperature == 20.0)] > 20.0)
    if window.visualization_panel is not None:
        np.testing.assert_allclose(
            window.visualization_panel.viewer.current_temperature, stepped
        )


def test_v093_source_locks_editing_and_pause_resume_reset(
    window_factory, qapp
):
    controller = GuiController(config=_source_config(max_time=0.050))
    window = window_factory(controller=controller)
    window.show()
    qapp.processEvents()
    panel = window.config_panel
    assert window.prepare_simulation()["ok"] is True
    qapp.processEvents()
    assert (
        window.metrics_panel.effective_diffusivity_label.text()
        == "No aplicable (fuente térmica)"
    )
    window.start_simulation()
    qapp.processEvents()
    assert controller.state == "running"
    for widget in (
        panel.hot_region_x_spin,
        panel.hot_region_y_spin,
        panel.hot_region_z_spin,
        panel.maintain_hot_temperature_checkbox,
    ):
        assert widget.isEnabled() is False
    with pytest.raises(RuntimeError):
        controller.set_maintain_hot_temperature(False)
    with pytest.raises(RuntimeError):
        controller.set_hot_region_cells(3, 3, 3)
    controller.advance_running(max_iterations=2, time_budget_s=1.0)
    window.pause_simulation()
    qapp.processEvents()
    assert controller.state == "paused"
    assert panel.hot_region_x_spin.isEnabled() is False
    assert panel.maintain_hot_temperature_checkbox.isEnabled() is False
    window.resume_simulation()
    qapp.processEvents()
    assert controller.state == "running"
    controller.advance_running(max_iterations=1, time_budget_s=1.0)
    window.pause_simulation()
    qapp.processEvents()
    masked_temp = controller.get_current_temperature()
    # Reinicio: recupera campo inicial y mantiene la fuente activa.
    window.reset_simulation()
    qapp.processEvents()
    assert controller.state == "prepared"
    assert controller.session.get_iteration() == 0
    fixed_mask = controller.session.simulator.fixed_temperature_mask
    reset_temp = controller.get_current_temperature()
    np.testing.assert_allclose(reset_temp[fixed_mask], 80.0, rtol=0.0, atol=1e-12)
    assert int((reset_temp == 80.0).sum()) == 125
    assert panel.hot_region_x_spin.isEnabled() is True
    assert panel.maintain_hot_temperature_checkbox.isEnabled() is True
    assert controller.session.simulator.maintain_hot_temperature is True
    assert masked_temp.shape == reset_temp.shape


def test_v093_load_save_reset_hot_region_and_invalid_gui_values(
    window_factory, qapp, tmp_path
):
    custom = _internal_custom_config()
    custom["initial_conditions"]["hot_region_size"] = [0.002, 0.003, 0.004]
    custom["initial_conditions"]["maintain_hot_temperature"] = True
    source = tmp_path / "source_custom.json"
    save_config(custom, source)
    window = window_factory()
    window.show()
    qapp.processEvents()
    assert window.load_config_file(source) is True
    qapp.processEvents()
    panel = window.config_panel
    assert panel.hot_region_x_spin.value() == 2  # dx = 0.001
    assert panel.hot_region_y_spin.value() == 3
    assert panel.hot_region_z_spin.value() == 4
    assert panel.hot_region_x_spin.maximum() == 25
    assert panel.maintain_hot_temperature_checkbox.isChecked() is True
    assert panel.source_indicator.isHidden() is False

    target = tmp_path / "source_saved.json"
    assert window.save_config_file(target) is True
    saved = json.loads(target.read_text(encoding="utf-8"))
    assert saved["initial_conditions"] == custom["initial_conditions"]

    # Restablecer vuelve al caso base sin fuente y con región 5x5x5.
    window.action_reset.trigger()
    qapp.processEvents()
    assert panel.hot_region_x_spin.value() == 5
    assert panel.maintain_hot_temperature_checkbox.isChecked() is False
    assert panel.source_indicator.isHidden() is True
    assert window.controller.config == get_default_config("baseline")

    # Reducir la malla recorta la región caliente y actualiza los máximos.
    panel.advanced_section.set_expanded(True)
    panel.hot_region_z_spin.setValue(7)
    qapp.processEvents()
    panel.nz_spin.setValue(4)
    qapp.processEvents()
    config = window.controller.config
    assert config["domain"]["grid_shape"] == [25, 25, 4]
    assert panel.hot_region_z_spin.maximum() == 4
    assert panel.hot_region_z_spin.value() == 4
    assert config["initial_conditions"]["hot_region_size"][2] == pytest.approx(
        0.004
    )

    controller = window.controller
    with pytest.raises(ValueError):
        controller.set_hot_region_cells(0, 5, 5)
    with pytest.raises(ValueError):
        controller.set_hot_region_cells(25, 25, 5)
    with pytest.raises(ValueError):
        controller.set_maintain_hot_temperature("sí")  # type: ignore[arg-type]
    # La configuración no cambió tras los rechazos.
    assert controller.config["initial_conditions"]["hot_region_size"][2] == pytest.approx(
        0.004
    )


def test_v093_gui_terminal_equivalence_for_fixed_source(qapp):
    from experimentation import run_experiment

    config = _source_config(max_time=0.006, density=0.15)
    config["evaluation"]["snapshot_interval_steps"] = 6
    terminal = run_experiment(config)
    assert terminal["summary"]["status"] == "completed", terminal.get("error")
    controller = GuiController(config=config)
    assert controller.prepare_session()["ok"] is True
    controller.start()
    controller.advance_running(max_iterations=6, time_budget_s=1.0)
    assert controller.state == "finished"
    gui_temperature = controller.get_current_temperature()
    assert gui_temperature is not None
    np.testing.assert_allclose(
        gui_temperature,
        terminal["snapshots"]["temperature"][-1],
        rtol=0.0,
        atol=1e-12,
    )
    assert controller.session.get_time() == pytest.approx(
        terminal["summary"]["final_time"]
    )
    # La exportación interactiva identifica la fuente y sigue fuera del lote oficial.
    output = Path(__import__("tempfile").mkdtemp(prefix="gui_source_export_"))
    paths = controller.export_results(output)
    metadata = json.loads(paths["metadata_json"].read_text(encoding="utf-8"))
    assert metadata["official_batch"] is False
    assert metadata["maintain_hot_temperature"] is True
    assert "fuente térmica permanente" in metadata["notes"].lower()
