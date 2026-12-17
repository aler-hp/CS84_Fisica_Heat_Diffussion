"""Pruebas del ejecutor individual y seleccion explicita de dependencias (I4 V0.1)."""

from __future__ import annotations

import copy

import numpy as np
import pytest

from experimentation import (
    SNAPSHOT_KEYS,
    SUMMARY_COLUMNS,
    TIMESERIES_COLUMNS,
    ExperimentDependencies,
    default_real_dependencies,
    describe_dependencies,
    get_default_config,
    resolve_dependencies,
    run_experiment,
    run_experiment_batch,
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


def _pilot_short(configs_dir, load_json):
    config = load_json(configs_dir / "pilot.json")
    config["simulation"]["max_time"] = 0.01
    config["evaluation"]["metric_interval_steps"] = 1
    config["evaluation"]["snapshot_interval_steps"] = 5
    return config


def test_dependencies_real_and_mock_are_identified_explicitly():
    real = default_real_dependencies()
    assert real.all_real is True
    assert real.uses_provisional is False
    assert real.component_origins == {
        "simulation": "real",
        "metrics": "real",
        "validation": "real",
    }
    real_info = real.describe()
    assert real_info["origins"]["simulation"] == "real"
    assert real_info["components"]["simulation"].startswith("simulation.")

    mock_deps = _mock_dependencies()
    assert mock_deps.uses_provisional is True
    assert mock_deps.is_provisional is True
    assert mock_deps.all_real is False
    assert mock_deps.component_origins == {
        "simulation": "provisional",
        "metrics": "provisional",
        "validation": "provisional",
    }
    assert describe_dependencies(mock_deps)["uses_provisional"] is True


def test_resolve_dependencies_supports_objects_mappings_and_legacy_kwargs():
    from validation import validate_config

    resolved = resolve_dependencies(
        {
            "simulator": MockHeatSimulator,
            "tracker_cls": MockMetricsTracker,
            "validator": mock_validate_config,
        }
    )
    assert resolved.simulator_cls is MockHeatSimulator
    assert resolved.tracker_cls is MockMetricsTracker
    assert resolved.validate_fn is mock_validate_config

    # Componentes omitidos se completan con los reales -> combinacion mixta.
    mixed = resolve_dependencies({"simulator_cls": MockHeatSimulator})
    assert mixed.simulator_cls is MockHeatSimulator
    assert mixed.component_origins["simulation"] == "provisional"
    assert mixed.component_origins["metrics"] == "real"
    assert mixed.component_origins["validation"] == "real"
    assert mixed.uses_provisional is True
    assert mixed.all_real is False
    assert mixed.validate_fn is validate_config

    legacy = resolve_dependencies(
        None,
        simulator_cls=MockHeatSimulator,
        tracker_cls=MockMetricsTracker,
        validate_fn=mock_validate_config,
    )
    assert legacy.component_origins["simulation"] == "provisional"

    with pytest.raises(ValueError):
        resolve_dependencies({"clave_desconocida": object()})
    with pytest.raises(ValueError):
        resolve_dependencies(
            _mock_dependencies(),
            simulator_cls=MockHeatSimulator,
        )
    with pytest.raises(TypeError):
        resolve_dependencies("mocks")  # type: ignore[arg-type]


def test_run_experiment_accepts_dependencies_and_legacy_kwargs_equivalently(configs_dir, load_json):
    config = _pilot_short(configs_dir, load_json)
    via_dependencies = run_experiment(config, dependencies=_mock_dependencies())
    via_kwargs = run_experiment(
        config,
        simulator_cls=MockHeatSimulator,
        tracker_cls=MockMetricsTracker,
        validate_fn=mock_validate_config,
    )
    via_mapping = run_experiment(
        config,
        dependencies={
            "simulator_cls": MockHeatSimulator,
            "tracker_cls": MockMetricsTracker,
            "validate_fn": mock_validate_config,
        },
    )

    for result in (via_dependencies, via_kwargs, via_mapping):
        assert set(result) == {"config", "summary", "timeseries", "snapshots"}
        assert result["summary"]["status"] == "completed"
        assert result["summary"]["final_time"] == pytest.approx(0.01)
        assert [record["iteration"] for record in result["timeseries"]] == [
            0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10
        ]
        assert result["snapshots"]["iterations"].tolist() == [0, 5, 10]

    assert via_dependencies["config"] == via_kwargs["config"] == via_mapping["config"]
    assert via_dependencies["summary"] == via_kwargs["summary"] == via_mapping["summary"]
    assert via_dependencies["timeseries"] == via_kwargs["timeseries"] == via_mapping["timeseries"]
    for other in (via_kwargs, via_mapping):
        for key in ("temperature", "mask", "times", "iterations"):
            np.testing.assert_array_equal(
                via_dependencies["snapshots"][key], other["snapshots"][key]
            )
    assert config["simulation"]["max_time"] == 0.01  # no se muta la entrada


def test_run_experiment_with_all_mocks_matches_contract(configs_dir, load_json):
    config = _pilot_short(configs_dir, load_json)
    result = run_experiment(config, dependencies=_mock_dependencies())
    assert result["config"] == config
    assert result["summary"]["run_id"] == "pilot_random_20_seed42"
    assert result["summary"]["density_actual"] == pytest.approx(0.20, abs=0.02)
    assert set(result["snapshots"]) == {"temperature", "mask", "times", "iterations"}
    assert result["snapshots"]["temperature"].shape == (3, 9, 9, 9)


def test_run_experiment_supports_mixed_real_and_mock_dependencies(configs_dir, load_json):
    config = _pilot_short(configs_dir, load_json)
    config["simulation"]["max_time"] = 0.005
    config["evaluation"]["snapshot_interval_steps"] = 5

    # Simulador mock + validacion y metricas reales.
    mixed = ExperimentDependencies(
        simulator_cls=MockHeatSimulator,
        tracker_cls=None,
        validate_fn=None,
    )
    resolved = resolve_dependencies(mixed)
    assert resolved.component_origins == {
        "simulation": "provisional",
        "metrics": "real",
        "validation": "real",
    }
    result = run_experiment(config, dependencies=mixed)
    assert result["summary"]["status"] == "completed"
    assert len(result["timeseries"]) == 6
    assert result["snapshots"]["temperature"].shape == (2, 9, 9, 9)
    assert result["summary"]["initial_variance"] > result["summary"]["final_variance"]

    # Simulador real + tracker y validador mock.
    config_real = set_resolution(get_default_config("baseline"), 5, 6, 7, dx=0.001)
    config_real["run_id"] = "mixed_real_sim"
    config_real["domain"]["domain_size"] = [0.005, 0.006, 0.007]
    config_real["simulation"]["max_time"] = 0.003
    config_real["initial_conditions"]["hot_region_size"] = [0.002, 0.002, 0.002]
    config_real["evaluation"]["metric_interval_steps"] = 1
    config_real["evaluation"]["snapshot_interval_steps"] = 2
    real_sim_mix = ExperimentDependencies(
        simulator_cls=None,
        tracker_cls=MockMetricsTracker,
        validate_fn=mock_validate_config,
    )
    result_real = run_experiment(config_real, dependencies=real_sim_mix)
    assert result_real["summary"]["status"] == "completed"
    assert result_real["snapshots"]["temperature"].shape == (3, 5, 6, 7)
    assert result_real["snapshots"]["iterations"].tolist() == [0, 2, 3]


def test_run_experiment_uses_real_components_by_default():
    config = set_resolution(get_default_config("baseline"), 5, 6, 7, dx=0.001)
    config["run_id"] = "default_real"
    config["domain"]["domain_size"] = [0.005, 0.006, 0.007]
    config["simulation"]["max_time"] = 0.003
    config["initial_conditions"]["hot_region_size"] = [0.002, 0.002, 0.002]
    config["evaluation"]["metric_interval_steps"] = 1
    config["evaluation"]["snapshot_interval_steps"] = 2

    result = run_experiment(config)
    assert result["summary"]["status"] == "completed"
    assert set(result) == {"config", "summary", "timeseries", "snapshots"}
    assert result["summary"]["nx"] == 5
    assert result["summary"]["ny"] == 6
    assert result["summary"]["nz"] == 7
    assert result["summary"]["final_time"] == pytest.approx(0.003)
    assert [record["iteration"] for record in result["timeseries"]] == [0, 1, 2, 3]
    assert result["snapshots"]["iterations"].tolist() == [0, 2, 3]


def test_run_experiment_invalid_config_returns_failed_contract(configs_dir, load_json):
    config = _pilot_short(configs_dir, load_json)

    def rejecting(_config):
        return {
            "valid": False,
            "errors": ["error de prueba"],
            "warnings": [],
            "derived_parameters": {},
        }

    result = run_experiment(config, validate_fn=rejecting)
    assert result["summary"]["status"] == "failed"
    assert result["summary"]["run_id"] == "pilot_random_20_seed42"
    assert result["timeseries"] == []
    assert result["snapshots"] is None
    assert "error de prueba" in result["error"]
    assert result["config"] == config

    # Configuracion fisicamente invalida detectada por I2 real.
    invalid = copy.deepcopy(config)
    invalid["simulation"]["dt"] = 0.01
    invalid_result = run_experiment(invalid)
    assert invalid_result["summary"]["status"] == "failed"
    assert "invalida" in invalid_result["error"].lower() or "1/6" in invalid_result["error"]


def test_run_experiment_execution_error_is_not_hidden_by_mocks(configs_dir, load_json):
    config = _pilot_short(configs_dir, load_json)

    class BrokenSimulator(MockHeatSimulator):
        @classmethod
        def from_config(cls, config):
            raise RuntimeError("fallo de simulacion")

    result = run_experiment(
        config,
        simulator_cls=BrokenSimulator,
        tracker_cls=MockMetricsTracker,
        validate_fn=mock_validate_config,
    )
    assert result["summary"]["status"] == "failed"
    assert "fallo de simulacion" in result["error"]
    assert result["timeseries"] == []
    assert result["snapshots"] is None


# ---------------------------------------------------------------------------
# Ejecucion automatizada por lotes (I4 V0.2)
# ---------------------------------------------------------------------------


def _reduced_plan(configs_dir, load_json, *, distributions=None, baseline_enabled=True):
    plan = copy.deepcopy(load_json(configs_dir / "experiment_plan.json"))
    plan["base"]["domain"] = {
        "domain_size": [0.009, 0.009, 0.009],
        "grid_shape": [9, 9, 9],
    }
    plan["base"]["initial_conditions"]["hot_region_size"] = [0.003, 0.003, 0.003]
    plan["base"]["simulation"]["max_time"] = 0.01
    plan["base"]["evaluation"]["metric_interval_steps"] = 1
    plan["base"]["evaluation"]["snapshot_interval_steps"] = 5
    if distributions is None:
        distributions = [
            {"name": "random", "repetitions": 2, "seeds": [42, 43]},
            {"name": "ordered", "repetitions": 1, "seeds": [None]},
            {"name": "grouped", "repetitions": 2, "seeds": [42, 43]},
        ]
    plan["design"] = {
        "baseline": {
            "enabled": baseline_enabled,
            "run_id": "baseline",
            "experiment_id": "baseline",
        },
        "densities": [0.10],
        "distributions": distributions,
    }
    return plan


def test_run_experiment_batch_expands_runs_and_reports_progress(configs_dir, load_json):
    plan = _reduced_plan(configs_dir, load_json)
    events = []
    results = run_experiment_batch(
        plan,
        dependencies=_mock_dependencies(),
        progress_callback=events.append,
        verbose=False,
    )

    expected_ids = [
        "baseline",
        "random_10_seed42",
        "random_10_seed43",
        "ordered_10",
        "grouped_10_seed42",
        "grouped_10_seed43",
    ]
    assert len(results) == len(expected_ids) == 6
    assert [result["summary"]["run_id"] for result in results] == expected_ids
    assert all(result["summary"]["status"] == "completed" for result in results)

    for result in results:
        assert set(result) == {"config", "summary", "timeseries", "snapshots"}
        assert set(result["summary"]) == set(SUMMARY_COLUMNS)
        assert result["summary"]["final_time"] == pytest.approx(0.01)
        assert result["summary"]["nx"] == 9
        assert len(result["timeseries"]) == 11
        assert set(result["timeseries"][0]) == set(TIMESERIES_COLUMNS)
        assert set(result["snapshots"]) == set(SNAPSHOT_KEYS)
        assert result["snapshots"]["temperature"].shape == (3, 9, 9, 9)
        assert result["snapshots"]["iterations"].tolist() == [0, 5, 10]

    # Los resultados y configuraciones quedan separados entre si.
    results[0]["config"]["obstacles"]["density"] = 0.99
    results[0]["summary"]["status"] = "mutado"
    assert results[1]["config"]["obstacles"]["density"] == 0.10
    assert results[1]["summary"]["status"] == "completed"

    assert len(events) == 6
    assert [event["index"] for event in events] == [1, 2, 3, 4, 5, 6]
    assert [event["zero_based_index"] for event in events] == [0, 1, 2, 3, 4, 5]
    assert all(event["total"] == 6 for event in events)
    assert [event["run_id"] for event in events] == expected_ids
    assert [event["status"] for event in events] == ["completed"] * 6
    assert [event["completed"] for event in events] == [1, 2, 3, 4, 5, 6]
    assert [event["failed"] for event in events] == [0] * 6
    assert all(event["elapsed"] >= 0.0 for event in events)
    assert all(event["result"] is results[index] for index, event in enumerate(events))
    assert events[0]["dependencies"]["uses_provisional"] is True
    assert events[0]["dependencies"]["origins"] == {
        "simulation": "provisional",
        "metrics": "provisional",
        "validation": "provisional",
    }


def test_run_experiment_batch_reports_verbose_progress_and_provenance(
    configs_dir, load_json, capsys
):
    plan = _reduced_plan(
        configs_dir,
        load_json,
        baseline_enabled=True,
        distributions=[{"name": "ordered", "repetitions": 1, "seeds": [None]}],
    )
    results = run_experiment_batch(plan, dependencies=_mock_dependencies(), verbose=True)
    assert len(results) == 2
    output = capsys.readouterr().out
    assert "Dependencias del lote" in output
    assert "uses_provisional=True" in output
    assert "provisional" in output
    assert "[1/2] baseline: completed" in output
    assert "[2/2] ordered_10: completed" in output
    assert "Lote finalizado: 2 completados, 0 fallidos (total=2)." in output

    run_experiment_batch(plan, dependencies=_mock_dependencies(), verbose=False)
    assert capsys.readouterr().out == ""


def test_run_experiment_batch_continues_after_failed_simulation(configs_dir, load_json):
    plan = _reduced_plan(
        configs_dir,
        load_json,
        baseline_enabled=True,
        distributions=[{"name": "ordered", "repetitions": 1, "seeds": [None]}],
    )
    plan["design"]["baseline"]["run_id"] = "bad_base"

    class FailOnRunIdSimulator(MockHeatSimulator):
        @classmethod
        def from_config(cls, config):
            if config.get("run_id") == "bad_base":
                raise RuntimeError("fallo controlado")
            return super().from_config(config)

    dependencies = ExperimentDependencies(
        simulator_cls=FailOnRunIdSimulator,
        tracker_cls=MockMetricsTracker,
        validate_fn=mock_validate_config,
    )
    events = []
    results = run_experiment_batch(
        plan,
        dependencies=dependencies,
        progress_callback=events.append,
        verbose=False,
    )

    assert len(results) == 2
    failed, completed = results
    assert failed["summary"]["run_id"] == "bad_base"
    assert failed["summary"]["status"] == "failed"
    assert set(failed["summary"]) == set(SUMMARY_COLUMNS)
    assert failed["timeseries"] == []
    assert failed["snapshots"] is None
    assert "fallo controlado" in failed["error"]
    assert completed["summary"]["run_id"] == "ordered_10"
    assert completed["summary"]["status"] == "completed"
    assert completed["snapshots"] is not None

    assert [event["status"] for event in events] == ["failed", "completed"]
    assert [event["completed"] for event in events] == [0, 1]
    assert [event["failed"] for event in events] == [1, 1]
    assert "fallo controlado" in events[0]["error"]
    assert events[1]["error"] is None


def test_run_experiment_batch_isolates_unexpected_runner_exception(
    configs_dir, load_json, monkeypatch
):
    import experimentation.runner as runner_module

    plan = _reduced_plan(
        configs_dir,
        load_json,
        baseline_enabled=True,
        distributions=[{"name": "ordered", "repetitions": 1, "seeds": [None]}],
    )
    original_run = runner_module.run_experiment

    def flaky_run(config, dependencies=None, **kwargs):
        if config.get("run_id") == "baseline":
            raise RuntimeError("excepcion inesperada")
        return original_run(config, dependencies=dependencies, **kwargs)

    monkeypatch.setattr(runner_module, "run_experiment", flaky_run)
    events = []
    results = run_experiment_batch(
        plan,
        dependencies=_mock_dependencies(),
        progress_callback=events.append,
        verbose=False,
    )
    assert [result["summary"]["status"] for result in results] == ["failed", "completed"]
    assert "excepcion inesperada" in results[0]["error"]
    assert results[0]["summary"]["run_id"] == "baseline"
    assert set(results[0]["summary"]) == set(SUMMARY_COLUMNS)
    assert results[0]["timeseries"] == []
    assert results[0]["snapshots"] is None
    assert [event["status"] for event in events] == ["failed", "completed"]


def test_run_experiment_batch_accepts_expanded_list_and_dependencies(configs_dir, load_json):
    config = _pilot_short(configs_dir, load_json)
    second = copy.deepcopy(config)
    second["run_id"] = "pilot_random_20_seed43"
    second["obstacles"]["seed"] = 43
    events = []
    results = run_experiment_batch(
        [config, second],
        dependencies=_mock_dependencies(),
        progress_callback=events.append,
        verbose=False,
    )
    assert [result["summary"]["run_id"] for result in results] == [
        "pilot_random_20_seed42",
        "pilot_random_20_seed43",
    ]
    assert all(result["summary"]["status"] == "completed" for result in results)
    assert [event["status"] for event in events] == ["completed", "completed"]
    assert config["run_id"] == "pilot_random_20_seed42"


def test_run_experiment_batch_rejects_invalid_plan_and_config_items(configs_dir, load_json):
    with pytest.raises(ValueError):
        run_experiment_batch({"base": {}}, verbose=False)
    with pytest.raises(TypeError):
        run_experiment_batch(["no_es_config"], verbose=False)
    with pytest.raises(TypeError):
        run_experiment_batch("plan_como_texto", verbose=False)  # type: ignore[arg-type]


def test_run_experiment_batch_exports_progressively_with_failure(
    configs_dir, load_json, tmp_path
):
    from analysis import load_results

    plan = _reduced_plan(
        configs_dir,
        load_json,
        baseline_enabled=True,
        distributions=[{"name": "ordered", "repetitions": 1, "seeds": [None]}],
    )
    plan["design"]["baseline"]["run_id"] = "failed_baseline"

    class FailOnRunIdSimulator(MockHeatSimulator):
        @classmethod
        def from_config(cls, config):
            if config.get("run_id") == "failed_baseline":
                raise RuntimeError("fallo de exportacion controlado")
            return super().from_config(config)

    dependencies = ExperimentDependencies(
        simulator_cls=FailOnRunIdSimulator,
        tracker_cls=MockMetricsTracker,
        validate_fn=mock_validate_config,
    )
    output_dir = tmp_path / "batch_export"
    results = run_experiment_batch(
        plan,
        dependencies=dependencies,
        verbose=False,
        export_dir=output_dir,
        export_origin="synthetic",
        progressive_export=True,
        drop_snapshots_after_export=True,
    )
    assert [result["summary"]["status"] for result in results] == [
        "failed",
        "completed",
    ]
    # Los snapshots del resultado completado se exportaron y se liberaron en memoria.
    assert all(result["snapshots"] is None for result in results)

    loaded = load_results(output_dir)
    assert loaded["summary"].shape[0] == 2
    assert set(loaded["summary"]["status"]) == {"failed", "completed"}
    assert loaded["metadata"]["origin"] == "synthetic"
    assert loaded["metadata"]["dependencies"]["uses_provisional"] is True
    assert loaded["metadata"]["uses_provisional"] is True
    assert loaded["metadata"]["batch"] == {"total": 2, "completed": 1, "failed": 1}
    snapshot_files = sorted((output_dir / "snapshots").glob("*.npz"))
    assert [path.name for path in snapshot_files] == ["ordered_10.npz"]
    assert len(loaded["timeseries"]) == 11

    # No se sobrescribe un directorio con resultados previos sin autorizacion.
    with pytest.raises(FileExistsError):
        run_experiment_batch(
            plan,
            dependencies=dependencies,
            verbose=False,
            export_dir=output_dir,
            export_origin="synthetic",
            progressive_export=True,
        )
