"""Pruebas de SimulationSession: ejecucion incremental, reinicio y finalizacion (I4 V0.1)."""

from __future__ import annotations

import copy

import numpy as np
import pytest

from experimentation import (
    ExperimentDependencies,
    SimulationSession,
    get_default_config,
    set_resolution,
)
from mock_metrics import MockMetricsTracker
from mock_simulator import MockHeatSimulator
from mock_validation import mock_validate_config


def _mock_dependencies():
    return ExperimentDependencies(
        simulator_cls=MockHeatSimulator,
        tracker_cls=MockMetricsTracker,
        validate_fn=mock_validate_config,
    )


def _pilot_config(configs_dir, load_json):
    return load_json(configs_dir / "pilot.json")


def _short_config():
    config = set_resolution(get_default_config("baseline"), 5, 6, 7, dx=0.001)
    config["run_id"] = "short_rect"
    config["domain"]["domain_size"] = [0.005, 0.006, 0.007]
    config["simulation"]["dt"] = 0.001
    config["simulation"]["max_time"] = 0.012
    config["initial_conditions"]["hot_region_size"] = [0.002, 0.002, 0.002]
    config["obstacles"] = {
        "distribution": "random",
        "density": 0.10,
        "seed": 7,
        "protect_hot_region": True,
    }
    config["evaluation"]["metric_interval_steps"] = 5
    config["evaluation"]["snapshot_interval_steps"] = 4
    return config


def test_session_initializes_and_exposes_initial_state(configs_dir, load_json):
    config = _pilot_config(configs_dir, load_json)
    session = SimulationSession(config, dependencies=_mock_dependencies())

    assert session.get_iteration() == 0
    assert session.get_time() == 0.0
    assert session.is_finished is False
    assert session.finish_reason is None
    assert session.get_temperature().shape == (9, 9, 9)
    assert session.get_obstacles().dtype == np.bool_

    history = session.get_history()
    assert len(history) == 1
    assert history[0]["iteration"] == 0
    assert history[0]["time"] == 0.0
    assert session.get_current_metrics()["iteration"] == 0

    snapshots = session.get_snapshots()
    assert snapshots is not None
    assert snapshots["temperature"].shape == (1, 9, 9, 9)
    assert snapshots["iterations"].tolist() == [0]

    assert session.uses_provisional is True
    assert session.dependency_info["origins"] == {
        "simulation": "provisional",
        "metrics": "provisional",
        "validation": "provisional",
    }


def test_session_step_incremental_and_clipping_to_horizon(configs_dir, load_json):
    config = _pilot_config(configs_dir, load_json)
    config["simulation"]["max_time"] = 0.012  # 12 pasos
    config["evaluation"]["metric_interval_steps"] = 1
    config["evaluation"]["snapshot_interval_steps"] = 4
    session = SimulationSession(config, dependencies=_mock_dependencies())

    initial = session.get_temperature()
    session.step(3)
    assert session.get_iteration() == 3
    assert session.get_time() == pytest.approx(0.003)
    assert not np.array_equal(session.get_temperature(), initial)
    assert session.is_finished is False

    session.step(100)  # se recorta al horizonte maximo
    assert session.get_iteration() == 12
    assert session.get_time() == pytest.approx(0.012)
    assert session.is_finished is True
    assert session.finish_reason == "max_time"

    # Un avance posterior no modifica el estado final.
    before = session.get_temperature()
    session.step(5)
    assert session.get_iteration() == 12
    np.testing.assert_array_equal(session.get_temperature(), before)

    iterations = [record["iteration"] for record in session.get_history()]
    assert iterations == list(range(13))
    assert session.get_snapshots()["iterations"].tolist() == [0, 4, 8, 12]


def test_session_records_always_initial_and_final_for_non_multiple_intervals():
    config = _short_config()  # 12 pasos, metrica cada 5, snapshot cada 4
    session = SimulationSession(config, dependencies=_mock_dependencies())
    session.step(3)
    session.step(4)
    assert session.is_finished is False
    session.step(5)

    history = session.get_history()
    iterations = [record["iteration"] for record in history]
    assert iterations == [0, 5, 10, 12]
    assert history[-1]["time"] == pytest.approx(0.012)

    snapshots = session.get_snapshots()
    # Estado inicial, multiplos de 4 dentro del avance y final no multiple (12 si es multiple de 4 -> ya estaba).
    assert snapshots["iterations"].tolist() == [0, 4, 8, 12]
    assert snapshots["temperature"].shape == (4, 5, 6, 7)
    assert snapshots["mask"].shape == (5, 6, 7)
    assert snapshots["times"][-1] == pytest.approx(0.012)

    # Caso donde el estado final no coincide con el intervalo de snapshot (12 pasos, intervalo 5).
    config2 = copy.deepcopy(config)
    config2["evaluation"]["snapshot_interval_steps"] = 5
    session2 = SimulationSession(config2, dependencies=_mock_dependencies())
    session2.run()
    snapshots2 = session2.get_snapshots()
    assert snapshots2["iterations"].tolist() == [0, 5, 10, 12]
    history2 = session2.get_history()
    assert [record["iteration"] for record in history2] == [0, 5, 10, 12]


def test_session_without_snapshots_returns_none(configs_dir, load_json):
    config = _pilot_config(configs_dir, load_json)
    config["simulation"]["max_time"] = 0.005
    config["evaluation"]["metric_interval_steps"] = 2
    config["evaluation"]["snapshot_interval_steps"] = None
    session = SimulationSession(config, dependencies=_mock_dependencies())
    session.run()
    assert session.get_snapshots() is None
    assert session.get_results()["snapshots"] is None
    # metricas: 0, 2, 4 y final 5
    assert [record["iteration"] for record in session.get_history()] == [0, 2, 4, 5]


def test_incremental_execution_matches_full_execution(configs_dir, load_json):
    config = _pilot_config(configs_dir, load_json)
    config["simulation"]["max_time"] = 0.025
    config["evaluation"]["metric_interval_steps"] = 3
    config["evaluation"]["snapshot_interval_steps"] = 7

    full = SimulationSession(config, dependencies=_mock_dependencies())
    full.run_to_completion()

    incremental = SimulationSession(config, dependencies=_mock_dependencies())
    for chunk in (1, 4, 0, 6, 2, 5, 3, 10):
        incremental.step(chunk)
        assert set(incremental.get_state()) >= {
            "iteration",
            "time",
            "finished",
            "finish_reason",
            "temperature",
            "obstacles",
            "metrics",
        }
    assert incremental.is_finished is True
    assert incremental.get_iteration() == full.get_iteration() == 25
    assert incremental.finish_reason == full.finish_reason

    full_results = full.get_results()
    incremental_results = incremental.get_results()
    assert full_results["config"] == incremental_results["config"]
    assert full_results["summary"] == incremental_results["summary"]
    assert full_results["timeseries"] == incremental_results["timeseries"]
    for key in ("temperature", "mask", "times", "iterations"):
        np.testing.assert_array_equal(
            full_results["snapshots"][key], incremental_results["snapshots"][key]
        )


def test_session_reset_restores_initial_state_and_allows_repeat(configs_dir, load_json):
    config = _pilot_config(configs_dir, load_json)
    config["simulation"]["max_time"] = 0.010
    config["evaluation"]["metric_interval_steps"] = 2
    config["evaluation"]["snapshot_interval_steps"] = 5
    session = SimulationSession(config, dependencies=_mock_dependencies())
    initial_temperature = session.get_temperature()
    initial_obstacles = session.get_obstacles()
    session.run()
    first_results = session.get_results()

    session.reset()
    assert session.get_iteration() == 0
    assert session.get_time() == 0.0
    assert session.is_finished is False
    assert session.finish_reason is None
    np.testing.assert_array_equal(session.get_temperature(), initial_temperature)
    np.testing.assert_array_equal(session.get_obstacles(), initial_obstacles)
    assert len(session.get_history()) == 1
    assert session.get_history()[0]["iteration"] == 0
    assert session.get_snapshots()["iterations"].tolist() == [0]

    session.run()
    repeated_results = session.get_results()
    assert repeated_results["config"] == first_results["config"]
    assert repeated_results["summary"] == first_results["summary"]
    assert repeated_results["timeseries"] == first_results["timeseries"]
    for key in ("temperature", "mask", "times", "iterations"):
        np.testing.assert_array_equal(
            repeated_results["snapshots"][key], first_results["snapshots"][key]
        )


def test_session_stops_on_homogenization_before_max_time(configs_dir, load_json):
    config = _pilot_config(configs_dir, load_json)
    config["simulation"]["max_time"] = 0.5  # 500 pasos
    config["simulation"]["stop_on_homogenization"] = True
    config["evaluation"]["homogenization_threshold"] = 100.0
    config["evaluation"]["metric_interval_steps"] = 10
    config["evaluation"]["snapshot_interval_steps"] = 25
    session = SimulationSession(config, dependencies=_mock_dependencies())
    session.run()

    assert session.is_finished is True
    assert session.finish_reason == "homogenization"
    assert 0 < session.get_iteration() < session.max_steps
    assert session.get_time() < config["simulation"]["max_time"]
    history = session.get_history()
    assert history[-1]["temperature_variance"] <= 100.0
    assert history[-1]["time"] == pytest.approx(session.get_time())
    # El snapshot final se registra aunque no coincida con el intervalo.
    snapshots = session.get_snapshots()
    assert snapshots["iterations"][-1] == session.get_iteration()
    assert snapshots["times"][-1] == pytest.approx(session.get_time())


def test_session_without_stop_condition_uses_full_horizon(configs_dir, load_json):
    config = _pilot_config(configs_dir, load_json)
    config["simulation"]["max_time"] = 0.05
    config["simulation"]["stop_on_homogenization"] = False
    config["evaluation"]["homogenization_threshold"] = 1.0e6
    session = SimulationSession(config, dependencies=_mock_dependencies())
    session.run()
    assert session.get_iteration() == session.max_steps == 50
    assert session.finish_reason == "max_time"
    assert session.get_time() == pytest.approx(0.05)


def test_session_invalid_config_raises_configuration_error(configs_dir, load_json):
    config = _pilot_config(configs_dir, load_json)

    def rejecting(_config):
        return {
            "valid": False,
            "errors": ["densidad fuera de rango"],
            "warnings": [],
            "derived_parameters": {},
        }

    with pytest.raises(ValueError) as excinfo:
        SimulationSession(config, validate_fn=rejecting)
    assert "densidad fuera de rango" in str(excinfo.value)

    invalid = copy.deepcopy(config)
    invalid["simulation"]["dt"] = 0.01  # r inestable con la validacion real
    with pytest.raises(ValueError):
        SimulationSession(invalid)


def test_session_rejects_invalid_step_counts(configs_dir, load_json):
    config = _pilot_config(configs_dir, load_json)
    session = SimulationSession(config, dependencies=_mock_dependencies())
    with pytest.raises(TypeError):
        session.step(True)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        session.step(1.5)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        session.step(-1)


def test_session_runs_real_components_on_rectangular_domain():
    config = set_resolution(get_default_config("baseline"), 5, 6, 7, dx=0.001)
    config["run_id"] = "real_rect"
    config["domain"]["domain_size"] = [0.005, 0.006, 0.007]
    config["simulation"]["max_time"] = 0.003
    config["initial_conditions"]["hot_region_size"] = [0.002, 0.002, 0.002]
    config["evaluation"]["metric_interval_steps"] = 1
    config["evaluation"]["snapshot_interval_steps"] = 2

    session = SimulationSession(config)
    assert session.uses_provisional is False
    assert session.dependency_info["all_real"] is True
    session.step(4)  # se recorta a 3 pasos
    assert session.get_iteration() == 3
    assert session.get_temperature().shape == (5, 6, 7)
    assert session.is_finished is True
    results = session.get_results()
    assert results["summary"]["status"] == "completed"
    assert results["summary"]["nx"] == 5
    assert results["summary"]["ny"] == 6
    assert results["summary"]["nz"] == 7
    assert results["snapshots"]["iterations"].tolist() == [0, 2, 3]
