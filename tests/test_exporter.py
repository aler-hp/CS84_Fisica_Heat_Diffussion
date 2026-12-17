"""Pruebas de exportacion de resultados experimentales (I4 V0.3)."""

from __future__ import annotations

import copy
import csv
import json

import numpy as np
import pytest

from analysis import calculate_statistics, generate_comparison_tables, load_results
from experimentation import (
    SNAPSHOT_KEYS,
    SUMMARY_COLUMNS,
    TIMESERIES_COLUMNS,
    ExperimentDependencies,
    ProgressiveExporter,
    ensure_output_available,
    export_results,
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


def _pilot_short(configs_dir, load_json, run_id=None, seed=None):
    config = copy.deepcopy(load_json(configs_dir / "pilot.json"))
    config["simulation"]["max_time"] = 0.01
    config["evaluation"]["metric_interval_steps"] = 1
    config["evaluation"]["snapshot_interval_steps"] = 5
    if run_id is not None:
        config["run_id"] = run_id
    if seed is not None:
        config["obstacles"]["seed"] = seed
    return config


def _assert_results_equal(left, right):
    assert left["config"] == right["config"]
    assert left["summary"] == right["summary"]
    assert left["timeseries"] == right["timeseries"]
    if left["snapshots"] is None:
        assert right["snapshots"] is None
        return
    assert set(left["snapshots"]) == set(right["snapshots"])
    for key in SNAPSHOT_KEYS:
        np.testing.assert_array_equal(left["snapshots"][key], right["snapshots"][key])


def test_export_single_result_roundtrip_and_i5_compatibility(configs_dir, load_json, tmp_path):
    config = _pilot_short(configs_dir, load_json)
    deps = _mock_dependencies()
    result = run_experiment(config, dependencies=deps)
    before = copy.deepcopy(result)
    output_dir = tmp_path / "single"

    paths = export_results(result, output_dir, origin="synthetic", dependencies=deps)
    _assert_results_equal(result, before)  # la exportacion no muta resultados

    assert paths["summary_csv"] == output_dir / "summary.csv"
    assert paths["timeseries_csv"] == output_dir / "timeseries.csv"
    assert paths["configurations_json"] == output_dir / "configurations.json"
    assert paths["metadata_json"] == output_dir / "metadata.json"
    assert paths["snapshots_dir"] == output_dir / "snapshots"

    with paths["summary_csv"].open(encoding="utf-8", newline="") as handle:
        rows = list(csv.reader(handle))
    assert tuple(rows[0]) == SUMMARY_COLUMNS
    assert len(rows) == 2
    summary_row = dict(zip(rows[0], rows[1]))
    assert summary_row["run_id"] == config["run_id"]
    assert summary_row["status"] == "completed"
    assert summary_row["homogenized"] in {"true", "false"}
    # Campos no disponibles vacios, nunca cero.
    assert summary_row["effective_diffusivity"] == ""
    assert summary_row["effective_diffusivity_r2"] == ""
    if not result["summary"]["homogenized"]:
        assert summary_row["homogenization_time"] == ""
    assert "\r" not in paths["summary_csv"].read_text(encoding="utf-8")

    with paths["timeseries_csv"].open(encoding="utf-8", newline="") as handle:
        ts_rows = list(csv.reader(handle))
    assert tuple(ts_rows[0]) == TIMESERIES_COLUMNS
    assert len(ts_rows) == 1 + len(result["timeseries"])
    assert all(len(row) == len(TIMESERIES_COLUMNS) for row in ts_rows)

    configurations = json.loads(paths["configurations_json"].read_text(encoding="utf-8"))
    assert configurations == [config]

    metadata = json.loads(paths["metadata_json"].read_text(encoding="utf-8"))
    assert metadata["origin"] == "synthetic"
    assert metadata["format_version"] == "1.0"
    assert metadata["schema_version"] == "1.0"
    assert metadata["result_count"] == 1
    assert metadata["snapshot_keys"] == list(SNAPSHOT_KEYS)
    assert metadata["units"]["dx"] == "m"
    assert metadata["dependencies"]["origins"] == {
        "simulation": "provisional",
        "metrics": "provisional",
        "validation": "provisional",
    }
    assert metadata["dependencies"]["uses_provisional"] is True
    assert metadata["uses_provisional"] is True
    assert "sintetic" in metadata["notes"].lower()
    assert "provisional" in metadata["notes"].lower()

    snapshot_path = paths["snapshots_dir"] / f"{config['run_id']}.npz"
    assert snapshot_path.is_file()
    with np.load(snapshot_path) as data:
        assert set(data.files) == set(SNAPSHOT_KEYS)
        assert data["temperature"].dtype == np.float64
        assert data["mask"].dtype == np.bool_
        assert data["times"].dtype == np.float64
        assert data["iterations"].dtype == np.int64
        for key in SNAPSHOT_KEYS:
            np.testing.assert_array_equal(data[key], result["snapshots"][key])

    # Compatibilidad con I5 (sin modificar su codigo).
    loaded = load_results(output_dir)
    assert loaded["summary"].shape[0] == 1
    assert loaded["summary"].iloc[0]["run_id"] == config["run_id"]
    assert bool(loaded["summary"].iloc[0]["status"] == "completed")
    assert len(loaded["timeseries"]) == len(result["timeseries"])
    assert loaded["configurations"] == [config]
    assert loaded["metadata"]["origin"] == "synthetic"
    assert loaded["paths"]["snapshots"] == output_dir / "snapshots"


def test_export_batch_individual_configs_and_failed_simulation(configs_dir, load_json, tmp_path):
    deps = _mock_dependencies()
    good_config = _pilot_short(configs_dir, load_json)
    good = run_experiment(good_config, dependencies=deps)

    failed_config = _pilot_short(configs_dir, load_json, run_id="failed_run")

    def selective_validator(config):
        if config.get("run_id") == "failed_run":
            return {
                "valid": False,
                "errors": ["fallo controlado de validacion"],
                "warnings": [],
                "derived_parameters": {},
            }
        return mock_validate_config(config)

    failed = run_experiment(
        failed_config,
        simulator_cls=MockHeatSimulator,
        tracker_cls=MockMetricsTracker,
        validate_fn=selective_validator,
    )
    assert failed["summary"]["status"] == "failed"

    output_dir = tmp_path / "batch"
    export_results([good, failed], output_dir, origin="synthetic", dependency_info=deps)

    with (output_dir / "summary.csv").open(encoding="utf-8", newline="") as handle:
        rows = list(csv.reader(handle))
    assert len(rows) == 3
    by_id = {
        row[0]: dict(zip(rows[0], row))
        for row in rows[1:]
    }
    assert set(by_id) == {good_config["run_id"], "failed_run"}
    assert by_id[good_config["run_id"]]["status"] == "completed"
    failed_row = by_id["failed_run"]
    assert failed_row["status"] == "failed"
    for column in (
        "initial_variance",
        "final_variance",
        "final_gradient",
        "final_time",
        "homogenization_time",
        "effective_diffusivity",
    ):
        assert failed_row[column] == ""

    with (output_dir / "timeseries.csv").open(encoding="utf-8", newline="") as handle:
        ts_rows = list(csv.reader(handle))
    timeseries_ids = {row[0] for row in ts_rows[1:]}
    assert timeseries_ids == {good_config["run_id"]}
    assert len(ts_rows) == 1 + len(good["timeseries"])

    configurations = json.loads(
        (output_dir / "configurations.json").read_text(encoding="utf-8")
    )
    assert configurations == [good_config, failed_config]
    assert (output_dir / "snapshots" / f"{good_config['run_id']}.npz").is_file()
    assert not (output_dir / "snapshots" / "failed_run.npz").exists()

    loaded = load_results(output_dir)
    assert set(loaded["summary"]["status"]) == {"completed", "failed"}
    assert loaded["summary"].loc[loaded["summary"]["run_id"] == "failed_run", "final_variance"].isna().all()
    stats = calculate_statistics(loaded["summary"])
    assert not stats.empty
    tables = generate_comparison_tables(loaded["summary"])
    assert isinstance(tables, dict) and tables


def test_export_metadata_real_and_provisional_provenance(tmp_path):
    real_deps = resolve_dependencies(None)
    real_info = real_deps.describe()
    assert real_info["all_real"] is True

    config = set_resolution(get_default_config("baseline"), 5, 6, 7, dx=0.001)
    config["run_id"] = "real_short"
    config["domain"]["domain_size"] = [0.005, 0.006, 0.007]
    config["simulation"]["max_time"] = 0.002
    config["initial_conditions"]["hot_region_size"] = [0.002, 0.002, 0.002]
    config["evaluation"]["snapshot_interval_steps"] = 1
    result = run_experiment(config, dependencies=real_deps)

    real_dir = tmp_path / "real"
    export_results(
        result,
        real_dir,
        origin="experimental",
        metadata={"dataset": "prueba_real"},
        dependency_info=real_info,
    )
    metadata_real = json.loads((real_dir / "metadata.json").read_text(encoding="utf-8"))
    assert metadata_real["origin"] == "experimental"
    assert metadata_real["dataset"] == "prueba_real"
    assert metadata_real["dependencies"]["origins"] == {
        "simulation": "real",
        "metrics": "real",
        "validation": "real",
    }
    assert metadata_real["uses_provisional"] is False
    assert "provisional" not in metadata_real["notes"].lower()

    # Procedencia pasada mediante metadata["dependencies"] y origen experimental
    # con componentes provisionales: debe quedar advertida explicitamente.
    provisional_dir = tmp_path / "provisional"
    mock_info = _mock_dependencies().describe()
    export_results(
        result,
        provisional_dir,
        origin="experimental",
        metadata={"dependencies": mock_info},
    )
    metadata_prov = json.loads(
        (provisional_dir / "metadata.json").read_text(encoding="utf-8")
    )
    assert metadata_prov["uses_provisional"] is True
    assert "provisional" in metadata_prov["notes"].lower()
    assert "no son evidencia fisica" in metadata_prov["notes"].lower()


def test_export_rejects_accidental_overwrite_and_allows_explicit_overwrite(
    configs_dir, load_json, tmp_path
):
    config = _pilot_short(configs_dir, load_json)
    result = run_experiment(config, dependencies=_mock_dependencies())
    output_dir = tmp_path / "no_overwrite"

    export_results(result, output_dir, origin="synthetic")
    original_summary = (output_dir / "summary.csv").read_bytes()
    original_timeseries = (output_dir / "timeseries.csv").read_bytes()
    original_configs = (output_dir / "configurations.json").read_bytes()
    original_snapshot = (
        output_dir / "snapshots" / f"{config['run_id']}.npz"
    ).read_bytes()

    with pytest.raises(FileExistsError):
        export_results(result, output_dir, origin="synthetic")
    assert (output_dir / "summary.csv").read_bytes() == original_summary
    assert (output_dir / "timeseries.csv").read_bytes() == original_timeseries
    assert (output_dir / "configurations.json").read_bytes() == original_configs
    assert (
        output_dir / "snapshots" / f"{config['run_id']}.npz"
    ).read_bytes() == original_snapshot

    with pytest.raises(FileExistsError):
        ensure_output_available(output_dir)
    ensure_output_available(output_dir, overwrite=True)

    export_results(result, output_dir, origin="synthetic", overwrite=True)
    assert (output_dir / "summary.csv").read_bytes() == original_summary

    # Un directorio con snapshots previos tambien se considera ocupado.
    snapshots_only = tmp_path / "snapshots_only"
    (snapshots_only / "snapshots").mkdir(parents=True)
    (snapshots_only / "snapshots" / "old.npz").write_bytes(b"old")
    with pytest.raises(FileExistsError):
        export_results(result, snapshots_only, origin="synthetic")


def test_progressive_exporter_matches_batch_export_and_finalizes(configs_dir, load_json, tmp_path):
    deps = _mock_dependencies()
    config1 = _pilot_short(configs_dir, load_json)
    config2 = _pilot_short(
        configs_dir, load_json, run_id="pilot_random_20_seed43", seed=43
    )
    result1 = run_experiment(config1, dependencies=deps)
    result2 = run_experiment(config2, dependencies=deps)

    reference_dir = tmp_path / "reference"
    export_results([result1, result2], reference_dir, origin="synthetic", dependencies=deps)

    progressive_dir = tmp_path / "progressive"
    exporter = ProgressiveExporter(
        progressive_dir, origin="synthetic", dependencies=deps
    )
    exporter.export_result(result1)
    assert not (progressive_dir / "metadata.json").exists()
    exporter.export_result(result2)
    paths = exporter.finalize()

    assert paths["summary_csv"] == progressive_dir / "summary.csv"
    assert (progressive_dir / "summary.csv").read_bytes() == (
        reference_dir / "summary.csv"
    ).read_bytes()
    assert (progressive_dir / "timeseries.csv").read_bytes() == (
        reference_dir / "timeseries.csv"
    ).read_bytes()
    assert (progressive_dir / "configurations.json").read_bytes() == (
        reference_dir / "configurations.json"
    ).read_bytes()

    reference_metadata = json.loads(
        (reference_dir / "metadata.json").read_text(encoding="utf-8")
    )
    progressive_metadata = json.loads(
        (progressive_dir / "metadata.json").read_text(encoding="utf-8")
    )
    reference_metadata.pop("generated_at")
    progressive_metadata.pop("generated_at")
    assert progressive_metadata == reference_metadata

    for result in (result1, result2):
        run_id = result["config"]["run_id"]
        with np.load(reference_dir / "snapshots" / f"{run_id}.npz") as ref_data, np.load(
            progressive_dir / "snapshots" / f"{run_id}.npz"
        ) as prog_data:
            for key in SNAPSHOT_KEYS:
                np.testing.assert_array_equal(ref_data[key], prog_data[key])

    with pytest.raises(RuntimeError):
        exporter.export_result(result1)

    # El bloque context manager tambien finaliza automaticamente.
    context_dir = tmp_path / "context"
    with ProgressiveExporter(context_dir, origin="synthetic", dependencies=deps) as exp:
        exp.export_result(result1)
    assert (context_dir / "metadata.json").is_file()
    loaded = load_results(context_dir)
    assert loaded["summary"].shape[0] == 1


def test_run_experiment_single_export_does_not_break_contract(configs_dir, load_json, tmp_path):
    config = _pilot_short(configs_dir, load_json)
    deps = _mock_dependencies()
    output_dir = tmp_path / "single_runner_export"
    result = run_experiment(
        config,
        dependencies=deps,
        export_dir=output_dir,
        export_origin="synthetic",
        export_metadata={"source": "single-runner-test"},
    )
    assert set(result) == {"config", "summary", "timeseries", "snapshots"}
    assert result["summary"]["status"] == "completed"
    assert (output_dir / "summary.csv").is_file()
    loaded = load_results(output_dir)
    assert loaded["summary"].shape[0] == 1
    metadata = json.loads((output_dir / "metadata.json").read_text(encoding="utf-8"))
    assert metadata["source"] == "single-runner-test"
    assert metadata["dependencies"]["uses_provisional"] is True
    assert metadata["uses_provisional"] is True

    with pytest.raises(FileExistsError):
        run_experiment(
            config,
            dependencies=deps,
            export_dir=output_dir,
            export_origin="synthetic",
        )
