"""Pruebas del controlador de simulacion interactiva (I4 V0.7)."""

from __future__ import annotations

import copy
import json

import numpy as np
import pytest

from experimentation import (
    ExperimentDependencies,
    get_default_config,
    run_experiment,
    set_resolution,
)
from gui.controller import (
    BASE_ITERATIONS_PER_TICK,
    SPEED_FACTORS,
    STATE_ERROR,
    STATE_FINISHED,
    STATE_PAUSED,
    STATE_PREPARED,
    STATE_RUNNING,
    STATE_UNPREPARED,
    GuiController,
)
from mock_metrics import MockMetricsTracker
from mock_simulator import MockHeatSimulator
from mock_validation import mock_validate_config


def _short_config(
    shape: tuple[int, int, int] = (5, 6, 7),
    *,
    distribution: str = "none",
    density: float = 0.0,
    seed: int | None = None,
    max_time: float = 0.020,
    dt: float = 0.001,
    stop_on_homogenization: bool = False,
    homogenization_threshold: float | None = None,
    snapshot_interval: int = 3,
) -> dict:
    config = set_resolution(get_default_config("baseline"), *shape, dx=0.001)
    config["run_id"] = "gui_controller_test"
    config["experiment_id"] = "gui_controller"
    config["simulation"]["max_time"] = max_time
    config["simulation"]["dt"] = dt
    config["simulation"]["stop_on_homogenization"] = stop_on_homogenization
    config["obstacles"] = {
        "distribution": distribution,
        "density": density,
        "seed": seed,
        "protect_hot_region": True,
    }
    config["evaluation"]["metric_interval_steps"] = 1
    config["evaluation"]["snapshot_interval_steps"] = snapshot_interval
    if homogenization_threshold is not None:
        config["evaluation"]["homogenization_threshold"] = homogenization_threshold
    return config


def _run_to_finish(controller: GuiController, limit: int = 1000) -> int:
    controller.start()
    ticks = 0
    while controller.state == STATE_RUNNING and ticks < limit:
        controller.advance_running()
        ticks += 1
    assert controller.state == STATE_FINISHED
    return ticks


def test_state_transitions_start_pause_resume_step_finish():
    controller = GuiController(config=_short_config(max_time=0.010))
    assert controller.state == STATE_UNPREPARED
    assert controller.state_label == "Sin preparar"

    prepared = controller.prepare_session()
    assert prepared["ok"] is True
    assert controller.state == STATE_PREPARED
    assert controller.state_label == "Preparada"
    assert controller.is_config_editable is True
    initial_temperature = controller.get_initial_temperature().copy()
    initial_mask = controller.get_obstacle_mask().copy()

    with pytest.raises(RuntimeError):
        controller.pause()
    with pytest.raises(RuntimeError):
        controller.resume()

    controller.start()
    assert controller.state == STATE_RUNNING
    assert controller.state_label == "En ejecución"
    advanced = controller.advance_running()
    assert advanced == BASE_ITERATIONS_PER_TICK
    assert controller.session.get_iteration() == advanced
    # El campo inicial capturado no cambia durante el avance.
    np.testing.assert_array_equal(
        controller.get_initial_temperature(), initial_temperature
    )
    np.testing.assert_array_equal(
        controller.get_obstacle_mask(), initial_mask
    )
    assert not np.array_equal(controller.get_current_temperature(), initial_temperature)

    controller.pause()
    assert controller.state == STATE_PAUSED
    assert controller.state_label == "Pausada"
    temperature_paused = controller.get_current_temperature()
    mask_paused = controller.get_obstacle_mask()
    assert controller.advance_running() == 0
    assert controller.session.get_iteration() == advanced
    np.testing.assert_array_equal(
        controller.get_current_temperature(), temperature_paused
    )
    np.testing.assert_array_equal(controller.get_obstacle_mask(), mask_paused)

    stepped = controller.step_once()
    assert stepped == 1
    assert controller.state == STATE_PAUSED
    assert controller.session.get_iteration() == advanced + 1

    controller.resume()
    assert controller.state == STATE_RUNNING
    controller.advance_running()  # 4 iteraciones -> 9
    assert controller.session.get_iteration() == 9
    controller.advance_running()  # se recorta al horizonte de 10 pasos
    assert controller.state == STATE_FINISHED
    assert controller.state_label == "Finalizada"
    assert controller.session.get_iteration() == 10
    assert controller.session.get_time() == pytest.approx(0.010)
    assert controller.session.get_finish_reason() == "max_time"

    with pytest.raises(RuntimeError):
        controller.start()
    with pytest.raises(RuntimeError):
        controller.pause()
    with pytest.raises(RuntimeError):
        controller.resume()
    with pytest.raises(RuntimeError):
        controller.step_once()


def test_step_once_from_prepared_and_stop_on_homogenization():
    controller = GuiController(config=_short_config(max_time=0.010))
    controller.prepare_session()
    assert controller.step_once() == 1
    assert controller.state == STATE_PREPARED
    assert controller.session.get_iteration() == 1
    assert controller.step_once() == 1
    assert controller.session.get_iteration() == 2

    homogenizing = GuiController(
        config=_short_config(
            max_time=0.010,
            stop_on_homogenization=True,
            homogenization_threshold=1.0e6,
        )
    )
    homogenizing.prepare_session()
    assert homogenizing.step_once() == 1
    assert homogenizing.state == STATE_FINISHED
    assert homogenizing.session.get_finish_reason() == "homogenization"
    assert homogenizing.metrics_snapshot()["finish_reason"] == "homogenization"


def test_speed_scales_iterations_per_tick_without_changing_dt():
    controller = GuiController(config=_short_config(max_time=0.100))
    controller.prepare_session()
    dt_before = controller.config["simulation"]["dt"]
    revision_before = controller.revision

    expected = {0.25: 1, 0.5: 2, 1.0: 4, 2.0: 8, 4.0: 16}
    for factor in SPEED_FACTORS:
        controller.set_speed(factor)
        assert controller.speed == pytest.approx(factor)
        assert controller.iterations_per_tick() == expected[factor]
    assert controller.config["simulation"]["dt"] == dt_before
    assert controller.revision == revision_before
    assert controller.session.dt == pytest.approx(dt_before)

    with pytest.raises(ValueError):
        controller.set_speed(3.0)
    with pytest.raises(ValueError):
        controller.set_speed(0.0)

    slow = GuiController(config=_short_config(max_time=0.100))
    slow.prepare_session()
    slow.set_speed(0.25)
    slow.start()
    assert slow.advance_running() == 1
    assert slow.session.get_time() == pytest.approx(0.001)

    fast = GuiController(config=_short_config(max_time=0.100))
    fast.prepare_session()
    fast.set_speed(4.0)
    fast.start()
    assert fast.advance_running() == 16
    assert fast.session.get_time() == pytest.approx(0.016)
    assert fast.session.dt == pytest.approx(dt_before)


def test_reset_recovers_exact_field_and_mask_without_regenerating_obstacles():
    config = _short_config(
        shape=(6, 7, 8),
        distribution="random",
        density=0.20,
        seed=42,
        max_time=0.010,
    )
    controller = GuiController(config=config)
    controller.prepare_session()
    initial_temperature = controller.get_initial_temperature().copy()
    initial_mask = controller.get_obstacle_mask().copy()
    assert initial_mask.any()

    controller.start()
    controller.advance_running()
    temperature_after_first = controller.get_current_temperature().copy()
    assert not np.array_equal(temperature_after_first, initial_temperature)
    np.testing.assert_array_equal(controller.get_obstacle_mask(), initial_mask)

    reset_info = controller.reset()
    assert controller.state == STATE_PREPARED
    assert reset_info["iteration"] == 0
    assert reset_info["time"] == pytest.approx(0.0)
    np.testing.assert_array_equal(
        controller.get_current_temperature(), initial_temperature
    )
    np.testing.assert_array_equal(controller.get_obstacle_mask(), initial_mask)
    np.testing.assert_array_equal(
        controller.get_initial_temperature(), initial_temperature
    )

    # Repetir el mismo avance produce exactamente la misma evolucion.
    controller.start()
    controller.advance_running()
    np.testing.assert_array_equal(
        controller.get_current_temperature(), temperature_after_first
    )
    np.testing.assert_array_equal(controller.get_obstacle_mask(), initial_mask)


def test_config_edits_blocked_running_or_paused_and_allowed_after_reset_or_discard(
    tmp_path, monkeypatch
):
    config_path = tmp_path / "config.json"
    config_path.write_text(
        json.dumps(_short_config(max_time=0.050)), encoding="utf-8"
    )
    controller = GuiController(config=_short_config(max_time=0.050))
    controller.prepare_session()
    controller.start()

    blocked_callbacks = [
        lambda: controller.set_density(0.1),
        lambda: controller.set_distribution("random"),
        lambda: controller.set_max_time(0.06),
        lambda: controller.set_grid(5, 5, 5),
        lambda: controller.apply_updates({"simulation.max_time": 0.06}),
        lambda: controller.load_config_file(config_path),
        lambda: controller.reset_defaults(),
    ]
    for callback in blocked_callbacks:
        with pytest.raises(RuntimeError):
            callback()
    assert controller.state == STATE_RUNNING
    assert controller.session is not None

    controller.pause()
    for callback in blocked_callbacks:
        with pytest.raises(RuntimeError):
            callback()
    assert controller.state == STATE_PAUSED
    assert controller.session is not None

    controller.reset()
    assert controller.state == STATE_PREPARED
    assert controller.is_config_editable is True
    controller.set_max_time(0.060)
    assert controller.config["simulation"]["max_time"] == pytest.approx(0.060)
    assert controller.session is None
    assert controller.state == STATE_UNPREPARED

    controller.prepare_session()
    controller.start()
    controller.pause()
    controller.discard_session()
    assert controller.session is None
    assert controller.state == STATE_UNPREPARED
    assert controller.is_config_editable is True
    controller.set_distribution("random")
    assert controller.config["obstacles"]["distribution"] == "random"


def test_metrics_snapshot_uses_i3_history_and_leaves_unavailable_as_none():
    config = _short_config(
        shape=(6, 7, 8),
        distribution="ordered",
        density=0.15,
        max_time=0.008,
        snapshot_interval=4,
    )
    controller = GuiController(config=config)
    controller.prepare_session()
    initial_snapshot = controller.metrics_snapshot()
    assert initial_snapshot["prepared"] is True
    assert initial_snapshot["iteration"] == 0
    assert initial_snapshot["time"] == pytest.approx(0.0)
    assert initial_snapshot["progress"] == pytest.approx(0.0)
    assert initial_snapshot["temperature_min"] == pytest.approx(20.0)
    assert initial_snapshot["temperature_max"] == pytest.approx(80.0)
    # Sin ventana de ajuste, D_eff no esta disponible y no se representa como 0.
    assert initial_snapshot["effective_diffusivity"] is None
    assert initial_snapshot["homogenized"] is False

    _run_to_finish(controller)
    session = controller.session
    snapshot = controller.metrics_snapshot()
    current = session.get_current_metrics()
    summary = session.get_metrics_summary()
    assert snapshot["iteration"] == session.get_iteration() == 8
    assert snapshot["max_iterations"] == session.max_steps == 8
    assert snapshot["time"] == pytest.approx(0.008)
    assert snapshot["max_time"] == pytest.approx(0.008)
    assert snapshot["progress"] == pytest.approx(1.0)
    for key in (
        "temperature_min",
        "temperature_max",
        "temperature_mean",
        "temperature_variance",
        "thermal_gradient",
    ):
        assert snapshot[key] == current[key]
    assert snapshot["homogenized"] == summary["homogenized"]
    assert snapshot["homogenization_time"] == summary["homogenization_time"]
    assert snapshot["effective_diffusivity"] == summary["effective_diffusivity"]
    assert snapshot["effective_diffusivity"] is None
    history = controller.get_metrics_history()
    assert history == session.get_history()
    assert [record["iteration"] for record in history] == [0, 1, 2, 3, 4, 5, 6, 7, 8]


@pytest.mark.parametrize(
    "distribution,seed",
    [("none", None), ("random", 42), ("ordered", None), ("grouped", 42)],
)
def test_interactive_results_match_terminal_run_experiment(
    distribution, seed
):
    config = _short_config(
        shape=(5, 6, 7),
        distribution=distribution,
        density=0.20 if distribution != "none" else 0.0,
        seed=seed,
        max_time=0.008,
        snapshot_interval=3,
    )
    terminal = run_experiment(copy.deepcopy(config))
    assert terminal["summary"]["status"] == "completed"

    controller = GuiController(config=copy.deepcopy(config))
    controller.prepare_session()
    _run_to_finish(controller)
    interactive = controller.session.get_results()

    assert interactive["config"] == terminal["config"]
    assert interactive["summary"] == terminal["summary"]
    assert interactive["timeseries"] == terminal["timeseries"]
    for key in ("temperature", "mask", "times", "iterations"):
        np.testing.assert_array_equal(
            interactive["snapshots"][key], terminal["snapshots"][key]
        )


def test_controller_enters_error_state_on_invalid_prepare_and_runtime_failure():
    invalid = GuiController(config=_short_config())
    invalid.apply_updates({"simulation.dt": 0.01})
    result = invalid.prepare_session()
    assert result["ok"] is False
    assert invalid.state == STATE_ERROR
    assert invalid.state_label == "Error"
    assert invalid.last_error is not None
    # Desde Error se pueden corregir los parametros.
    assert invalid.is_config_editable is True
    invalid.set_max_time(0.010)
    assert invalid.state == STATE_UNPREPARED

    runtime = GuiController(config=_short_config(max_time=0.020))
    runtime.prepare_session()
    runtime.start()
    assert runtime.session is not None
    original_step = runtime.session.step

    def failing_step(*args, **kwargs):
        raise RuntimeError("fallo simulado de avance")

    runtime.session.step = failing_step  # type: ignore[method-assign]
    try:
        assert runtime.advance_running() == 0
        assert runtime.state == STATE_ERROR
        assert "fallo simulado" in (runtime.last_error or "")
        with pytest.raises(RuntimeError):
            runtime.pause()
    finally:
        runtime.session.step = original_step  # type: ignore[method-assign]


def test_time_budgeted_block_and_async_completion_paths():
    controller = GuiController(config=_short_config(max_time=0.050))
    controller.prepare_session()
    blocked = controller.compute_advance_block(10, time_budget_s=0.0)
    assert blocked["advanced"] == 1
    assert blocked["error"] is None
    assert controller.session.get_iteration() == 1
    # complete_async_advance aplica el resultado y notifica como en ejecucion.
    controller.start()
    events: list[str] = []
    controller.add_listener(lambda event, _payload: events.append(event))
    advanced = controller.complete_async_advance(
        {
            "advanced": 2,
            "finished": False,
            "finish_reason": None,
            "iteration": 3,
            "time": 0.003,
            "error": None,
        }
    )
    assert advanced == 2
    assert "simulation_advanced" in events
    assert controller.state == STATE_RUNNING

    controller.session.step = lambda *_args, **_kwargs: (_ for _ in ()).throw(
        RuntimeError("fallo de hilo")
    )  # type: ignore[method-assign]
    failed = controller.compute_advance_block(1, time_budget_s=None)
    assert failed["error"] is not None
    controller.complete_async_advance(failed)
    assert controller.state == STATE_ERROR
    assert "fallo de hilo" in (controller.last_error or "")


def test_temperature_getter_returns_independent_copy_and_static_info():
    controller = GuiController(config=_short_config(max_time=0.010))
    controller.prepare_session()
    temperature = controller.get_current_temperature()
    assert temperature is not None
    before = controller.get_current_temperature()
    temperature[:] = -5.0
    after = controller.get_current_temperature()
    np.testing.assert_array_equal(before, after)
    snapshot = controller.metrics_snapshot()
    assert snapshot["grid_shape"] == (5, 6, 7)
    assert snapshot["total_cells"] == 5 * 6 * 7
    assert snapshot["obstacle_cells"] == 0
    assert snapshot["obstacle_fraction"] == 0.0


def test_export_only_finished_and_marks_interactive_without_overwriting(tmp_path):
    controller = GuiController(
        config=_short_config(
            shape=(5, 6, 7),
            distribution="random",
            density=0.15,
            seed=7,
            max_time=0.008,
        )
    )
    with pytest.raises(RuntimeError):
        controller.export_results(tmp_path / "not_prepared")
    controller.prepare_session()
    with pytest.raises(RuntimeError):
        controller.export_results(tmp_path / "prepared_not_finished")
    controller.start()
    with pytest.raises(RuntimeError):
        controller.export_results(tmp_path / "running")
    controller.pause()
    with pytest.raises(RuntimeError):
        controller.export_results(tmp_path / "paused")
    controller.reset()
    _run_to_finish(controller)

    output = tmp_path / "interactive_run"
    events = []
    controller.add_listener(lambda event, payload: events.append(event))
    paths = controller.export_results(output)
    assert events.count("export_completed") == 1
    for key in (
        "summary_csv",
        "timeseries_csv",
        "configurations_json",
        "metadata_json",
        "snapshots_dir",
    ):
        assert paths[key].exists()
    metadata = json.loads((output / "metadata.json").read_text(encoding="utf-8"))
    assert metadata["origin"] == "experimental"
    assert metadata["execution_mode"] == "interactive"
    assert metadata["interactive"] is True
    assert metadata["source"] == "gui_interactive"
    assert metadata["official_batch"] is False
    assert "interactiva" in metadata["notes"].lower()
    assert metadata["result_count"] == 1
    summary_header = (output / "summary.csv").read_text(encoding="utf-8").splitlines()[0]
    assert summary_header.startswith("run_id,experiment_id,distribution")

    # No sobrescribe un directorio con resultados previos.
    before = {
        path.name: path.read_bytes()
        for path in output.iterdir()
        if path.is_file()
    }
    with pytest.raises(FileExistsError):
        controller.export_results(output)
    after = {
        path.name: path.read_bytes()
        for path in output.iterdir()
        if path.is_file()
    }
    assert after == before


def test_export_with_mock_dependencies_identifies_provisional_synthetic(tmp_path):
    dependencies = ExperimentDependencies(
        simulator_cls=MockHeatSimulator,
        tracker_cls=MockMetricsTracker,
        validate_fn=mock_validate_config,
    )
    controller = GuiController(
        config=_short_config(max_time=0.008), dependencies=dependencies
    )
    controller.prepare_session()
    _run_to_finish(controller)
    output = tmp_path / "interactive_mock"
    controller.export_results(output)
    metadata = json.loads((output / "metadata.json").read_text(encoding="utf-8"))
    assert metadata["origin"] == "synthetic"
    assert metadata["uses_provisional"] is True
    assert metadata["interactive"] is True
    assert metadata["execution_mode"] == "interactive"
    assert "provisional" in metadata["notes"].lower()
