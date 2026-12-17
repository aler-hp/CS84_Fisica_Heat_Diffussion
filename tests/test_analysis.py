"""Pruebas del modulo de analisis sobre datos sinteticos y exportados."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from analysis import (
    calculate_statistics,
    generate_comparison_plots,
    generate_comparison_tables,
    load_results,
)


@pytest.fixture(scope="module")
def synthetic_results(fixtures_dir):
    return load_results(fixtures_dir)


def test_load_synthetic_results(synthetic_results):
    summary = synthetic_results["summary"]
    timeseries = synthetic_results["timeseries"]

    assert isinstance(summary, pd.DataFrame)
    assert isinstance(timeseries, pd.DataFrame)
    assert summary.shape[0] == 45
    assert summary["run_id"].is_unique
    assert synthetic_results["metadata"] is None
    assert isinstance(synthetic_results["configurations"], list)
    assert len(synthetic_results["configurations"]) == 45
    assert synthetic_results["paths"]["summary"].name == "sample_summary.csv"
    assert synthetic_results["paths"]["timeseries"].name == "sample_timeseries.csv"


def test_summary_columns_types_and_missing_values(synthetic_results):
    summary = synthetic_results["summary"]
    expected_columns = [
        "run_id",
        "experiment_id",
        "distribution",
        "density_requested",
        "density_actual",
        "seed",
        "nx",
        "ny",
        "nz",
        "dx",
        "dt",
        "diffusivity",
        "final_time",
        "homogenization_threshold",
        "homogenized",
        "homogenization_time",
        "effective_diffusivity",
        "effective_diffusivity_r2",
        "initial_variance",
        "final_variance",
        "final_gradient",
        "status",
    ]
    assert list(summary.columns) == expected_columns
    assert summary["homogenized"].dtype == bool
    assert set(summary["distribution"]) == {"none", "random", "ordered", "grouped"}
    assert set(summary["status"]) == {"completed"}
    assert summary["homogenized"].sum() > 0
    assert (~summary["homogenized"]).sum() > 0
    assert summary["effective_diffusivity"].isna().sum() > 0
    assert summary["effective_diffusivity"].notna().sum() > 0
    # Una ejecucion no homogenizada conserva final_time pero no tiene tiempo de homogenizacion.
    not_homogenized = summary[~summary["homogenized"]]
    assert not_homogenized["final_time"].notna().all()
    assert not_homogenized["homogenization_time"].isna().all()
    homogenized = summary[summary["homogenized"]]
    assert homogenized["homogenization_time"].notna().all()
    assert (homogenized["homogenization_time"] <= homogenized["final_time"]).all()
    # La difusividad y su r2 estan presentes o ausentes a la vez.
    assert (
        summary["effective_diffusivity"].isna()
        == summary["effective_diffusivity_r2"].isna()
    ).all()
    # Variabilidad entre repeticiones: random no produce valores identicos.
    random_05 = summary[
        (summary["distribution"] == "random")
        & np.isclose(summary["density_requested"], 0.05)
    ]
    assert random_05["density_actual"].nunique() > 1
    assert random_05["final_variance"].nunique() > 1


def test_timeseries_columns_and_integrity_with_summary(synthetic_results):
    summary = synthetic_results["summary"]
    timeseries = synthetic_results["timeseries"]

    expected_columns = [
        "run_id",
        "iteration",
        "time",
        "temperature_mean",
        "temperature_min",
        "temperature_max",
        "temperature_variance",
        "thermal_gradient",
        "mean_squared_displacement",
    ]
    assert list(timeseries.columns) == expected_columns
    assert set(timeseries["run_id"]) == set(summary["run_id"])
    assert timeseries[timeseries["iteration"] == 0].shape[0] == 45
    assert (timeseries["temperature_min"] <= timeseries["temperature_mean"] + 1e-9).all()
    assert (timeseries["temperature_mean"] <= timeseries["temperature_max"] + 1e-9).all()
    assert (timeseries["time"] >= 0.0).all()
    assert (timeseries["temperature_variance"] >= 0.0).all()
    assert (timeseries["mean_squared_displacement"] >= 0.0).all()

    grouped = timeseries.groupby("run_id", sort=False)
    assert grouped.size().nunique() == 1
    assert int(grouped.size().iloc[0]) == 2001

    first = grouped.first()
    last = grouped.last()
    assert (first["iteration"] == 0).all()
    assert np.allclose(first["time"], 0.0)
    assert (last["iteration"] == 2000).all()
    assert np.allclose(last["time"], 2.0)

    indexed = summary.set_index("run_id")
    assert np.allclose(first["temperature_variance"], indexed.loc[first.index, "initial_variance"])
    assert np.allclose(last["temperature_variance"], indexed.loc[last.index, "final_variance"])
    assert np.allclose(last["thermal_gradient"], indexed.loc[last.index, "final_gradient"])

    threshold = indexed.loc[summary["run_id"], "homogenization_threshold"].to_numpy()
    assert np.allclose(threshold, 0.01)

    # Coherencia de homogenizacion entre resumen y series temporales.
    for run_id, group in grouped:
        row = indexed.loc[run_id]
        reached = group[group["temperature_variance"] <= row["homogenization_threshold"]]
        if row["homogenized"]:
            assert not reached.empty, run_id
            first_crossing = float(reached.iloc[0]["time"])
            assert first_crossing == pytest.approx(float(row["homogenization_time"]))
        else:
            assert reached.empty, run_id
            assert pd.isna(row["homogenization_time"])


def test_synthetic_configurations_match_summary(synthetic_results):
    summary = synthetic_results["summary"].set_index("run_id")
    configurations = synthetic_results["configurations"]
    assert len(configurations) == 45
    for config in configurations:
        run_id = config["run_id"]
        assert run_id in summary.index
        row = summary.loc[run_id]
        assert row["distribution"] == config["obstacles"]["distribution"]
        assert row["density_requested"] == pytest.approx(config["obstacles"]["density"])
        seed = config["obstacles"]["seed"]
        if seed is None:
            assert pd.isna(row["seed"])
        else:
            assert row["seed"] == pytest.approx(seed)
        assert (row["nx"], row["ny"], row["nz"]) == tuple(config["domain"]["grid_shape"])
        assert row["dt"] == pytest.approx(config["simulation"]["dt"])
        assert row["diffusivity"] == pytest.approx(config["physics"]["diffusivity"])
        assert row["homogenization_threshold"] == pytest.approx(
            config["evaluation"]["homogenization_threshold"]
        )


def test_synthetic_fixture_is_labelled_as_synthetic(fixtures_dir):
    readme = (fixtures_dir / "README.md").read_text(encoding="utf-8")
    assert "sintétic" in readme.lower()
    for name in (
        "sample_summary.csv",
        "sample_timeseries.csv",
        "sample_configurations.json",
        "sample_fields.npz",
    ):
        assert (fixtures_dir / name).is_file()


def test_load_results_errors(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_results(tmp_path / "no_existe")
    empty_dir = tmp_path / "vacio"
    empty_dir.mkdir()
    with pytest.raises(FileNotFoundError):
        load_results(empty_dir)


def test_load_results_accepts_exported_contract_names(configs_dir, load_json, tmp_path, fixtures_dir):
    """El mismo cargador sirve para fixtures y para resultados exportados."""
    from mock_metrics import MockMetricsTracker
    from mock_simulator import MockHeatSimulator
    from mock_validation import mock_validate_config
    from experimentation import export_results, run_experiment

    config = load_json(configs_dir / "pilot.json")
    result = run_experiment(
        config,
        simulator_cls=MockHeatSimulator,
        tracker_cls=MockMetricsTracker,
        validate_fn=mock_validate_config,
    )
    export_results(result, tmp_path / "exported", origin="synthetic")
    loaded = load_results(tmp_path / "exported")
    assert loaded["metadata"]["origin"] == "synthetic"
    assert loaded["summary"].shape[0] == 1
    assert loaded["paths"]["summary"].name == "summary.csv"
    assert loaded["paths"]["configurations"].name == "configurations.json"


# ---------------------------------------------------------------------------
# Estadisticas, tablas y graficas comparativas
# ---------------------------------------------------------------------------


def test_calculate_statistics(synthetic_results):
    stats = calculate_statistics(synthetic_results["summary"])
    assert isinstance(stats, pd.DataFrame)
    assert not stats.empty


def test_generate_comparison_tables(synthetic_results):
    tables = generate_comparison_tables(synthetic_results["summary"])
    assert isinstance(tables, dict)
    assert tables


def test_generate_comparison_plots(synthetic_results, tmp_path):
    paths = generate_comparison_plots(
        synthetic_results["summary"], synthetic_results["timeseries"], tmp_path / "plots"
    )
    assert isinstance(paths, list)


def test_statistics_columns_deterministic_and_variation(synthetic_results):
    summary = synthetic_results["summary"]
    stats = calculate_statistics(summary)
    assert len(stats) == 13
    assert {"distribution", "density_requested", "n_runs", "n_completed",
            "homogenized_proportion", "deterministic"} <= set(stats.columns)
    for metric in (
        "homogenization_time",
        "effective_diffusivity",
        "final_variance",
        "final_gradient",
    ):
        for suffix in ("mean", "std", "median", "min", "max", "n", "variation_pct"):
            assert f"{metric}_{suffix}" in stats.columns

    ordered = stats[stats["distribution"] == "ordered"]
    assert not ordered.empty
    assert ordered["deterministic"].all()
    for metric in ("homogenization_time", "effective_diffusivity",
                   "final_variance", "final_gradient"):
        assert ordered[f"{metric}_std"].isna().all()

    random_stats = stats[stats["distribution"] == "random"]
    assert not random_stats["deterministic"].any()
    assert random_stats["final_variance_std"].notna().any()
    assert stats["homogenized_proportion"].between(0.0, 1.0).all()
    base = stats[stats["distribution"] == "none"].iloc[0]
    assert base["final_variance_variation_pct"] == pytest.approx(0.0)


def test_statistics_handles_nan_failed_runs_and_missing_baseline():
    summary = pd.DataFrame(
        {
            "distribution": ["random", "random", "random"],
            "density_requested": [0.10, 0.10, 0.10],
            "status": ["completed", "completed", "failed"],
            "homogenized": [True, False, False],
            "homogenization_time": [0.5, np.nan, 0.1],
            "effective_diffusivity": [np.nan, np.nan, 1e-4],
            "final_variance": [1.0, np.nan, 5.0],
            "final_gradient": [2.0, 3.0, 4.0],
        }
    )
    stats = calculate_statistics(summary)
    assert len(stats) == 1
    row = stats.iloc[0]
    assert row["n_runs"] == 3
    assert row["n_completed"] == 2
    assert row["homogenized_proportion"] == pytest.approx(0.5)
    assert row["homogenization_time_n"] == 1
    assert row["homogenization_time_mean"] == pytest.approx(0.5)
    assert pd.isna(row["homogenization_time_std"])
    assert row["effective_diffusivity_n"] == 0
    assert pd.isna(row["effective_diffusivity_mean"])
    assert row["final_variance_n"] == 1
    assert row["final_gradient_n"] == 2
    assert row["final_gradient_std"] == pytest.approx(np.std([2.0, 3.0], ddof=1))
    assert pd.isna(row["final_variance_variation_pct"])


def test_statistics_requires_group_columns():
    with pytest.raises(ValueError):
        calculate_statistics(pd.DataFrame({"distribution": ["none"]}))
    with pytest.raises(TypeError):
        calculate_statistics([1, 2, 3])


def test_comparison_tables_structure_and_exports(synthetic_results, tmp_path):
    tables = generate_comparison_tables(
        synthetic_results["summary"], output_dir=tmp_path / "tables"
    )
    expected = {
        "scenario_summary",
        "by_distribution",
        "by_density",
        "homogenization_proportion",
    }
    assert set(tables) == expected
    assert all(isinstance(table, pd.DataFrame) for table in tables.values())
    assert "distribution" in tables["by_distribution"].columns
    assert "density_requested" in tables["by_density"].columns
    pivot = tables["homogenization_proportion"]
    assert "distribution" in pivot.columns and "total" in pivot.columns

    for key in expected:
        for extension in ("csv", "md"):
            path = tmp_path / "tables" / f"{key}.{extension}"
            assert path.is_file()
            assert path.stat().st_size > 0
    first_line = (tmp_path / "tables" / "by_density.csv").read_text(
        encoding="utf-8"
    ).splitlines()[0]
    assert "Distribución" in first_line or "Densidad" in first_line


def test_comparison_plots_generate_seven_nonempty_png(synthetic_results, tmp_path):
    paths = generate_comparison_plots(
        synthetic_results["summary"],
        synthetic_results["timeseries"],
        tmp_path / "figures",
    )
    expected_names = [
        "01_varianza_temporal.png",
        "02_varianza_normalizada_temporal.png",
        "03_gradiente_termico_temporal.png",
        "04_tiempo_homogenizacion_vs_densidad.png",
        "05_difusividad_efectiva_vs_densidad.png",
        "06_comparacion_distribuciones.png",
        "07_proporcion_homogenizadas.png",
    ]
    assert isinstance(paths, list)
    assert [path.name for path in paths] == expected_names
    for path in paths:
        assert isinstance(path, Path)
        assert path.is_file()
        assert path.stat().st_size > 0


def test_comparison_plots_handle_single_baseline_scenario(synthetic_results, tmp_path):
    summary = synthetic_results["summary"]
    timeseries = synthetic_results["timeseries"]
    baseline_summary = summary[summary["run_id"] == "baseline"].copy()
    baseline_ts = timeseries[timeseries["run_id"] == "baseline"].copy()
    paths = generate_comparison_plots(
        baseline_summary, baseline_ts, tmp_path / "single"
    )
    assert len(paths) == 7
    assert all(path.is_file() and path.stat().st_size > 0 for path in paths)


def test_load_results_propagates_origin_and_validates_structure(
    fixtures_dir, tmp_path
):
    export_dir = tmp_path / "exported"
    export_dir.mkdir()
    shutil.copy(fixtures_dir / "sample_summary.csv", export_dir / "summary.csv")
    shutil.copy(
        fixtures_dir / "sample_timeseries.csv", export_dir / "timeseries.csv"
    )
    (export_dir / "metadata.json").write_text(
        json.dumps({"origin": "experimental"}), encoding="utf-8"
    )
    loaded = load_results(export_dir)
    assert loaded["metadata"]["origin"] == "experimental"
    assert loaded["summary"].attrs["origin"] == "experimental"
    assert loaded["timeseries"].attrs["origin"] == "experimental"

    bad_meta = tmp_path / "bad_meta"
    bad_meta.mkdir()
    shutil.copy(fixtures_dir / "sample_summary.csv", bad_meta / "summary.csv")
    shutil.copy(
        fixtures_dir / "sample_timeseries.csv", bad_meta / "timeseries.csv"
    )
    (bad_meta / "metadata.json").write_text(
        json.dumps({"origin": "desconocido"}), encoding="utf-8"
    )
    with pytest.raises(ValueError):
        load_results(bad_meta)

    broken = tmp_path / "broken_columns"
    broken.mkdir()
    broken_summary = pd.read_csv(fixtures_dir / "sample_summary.csv").drop(
        columns=["status"]
    )
    broken_summary.to_csv(broken / "summary.csv", index=False)
    shutil.copy(
        fixtures_dir / "sample_timeseries.csv", broken / "timeseries.csv"
    )
    with pytest.raises(ValueError):
        load_results(broken)
