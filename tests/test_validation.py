"""Pruebas basicas de validacion de configuracion y plantillas pendientes (I2)."""

from __future__ import annotations

import copy

import numpy as np
import pytest

from validation import (
    analytical_solution,
    calculate_rmse,
    check_energy_conservation,
    check_obstacle_insulation,
    check_temperature_bounds,
    run_convergence_study,
    validate_config,
)


def test_input_example_is_valid_and_derived_parameters(contracts_dir, load_json):
    config = load_json(contracts_dir / "input_example.json")
    result = validate_config(config)
    assert result["valid"] is True
    assert result["errors"] == []
    assert result["derived_parameters"]["dx"] == pytest.approx(0.001)
    assert result["derived_parameters"]["r"] == pytest.approx(0.11625)


def test_baseline_and_pilot_configs_are_valid(configs_dir, load_json):
    for name in ("baseline.json", "pilot.json"):
        config = load_json(configs_dir / name)
        result = validate_config(config)
        assert result["valid"] is True, result["errors"]
        assert result["derived_parameters"]["r"] == pytest.approx(0.11625)


def test_deliberately_unstable_config_is_rejected(configs_dir, load_json):
    bundle = load_json(configs_dir / "validation.json")
    stable = bundle["configs"]["stable"]
    unstable = bundle["configs"]["unstable"]

    assert validate_config(stable)["valid"] is True
    result = validate_config(unstable)
    assert result["valid"] is False
    assert result["derived_parameters"]["r"] == pytest.approx(0.2325)
    assert any("inestable" in message.lower() or "1/6" in message for message in result["errors"])


def test_non_cubic_cells_are_rejected(contracts_dir, load_json):
    config = load_json(contracts_dir / "input_example.json")
    config = copy.deepcopy(config)
    config["domain"]["grid_shape"] = [25, 25, 20]
    result = validate_config(config)
    assert result["valid"] is False
    assert any("cubicas" in message.lower() for message in result["errors"])


def test_material_and_boundary_checks(contracts_dir, load_json):
    config = load_json(contracts_dir / "input_example.json")
    config = copy.deepcopy(config)
    config["physics"]["boundary_condition"] = "periodic"
    result = validate_config(config)
    assert result["valid"] is False
    assert any("adiabatic" in message for message in result["errors"])


def test_obstacle_and_evaluation_checks(contracts_dir, load_json):
    base = load_json(contracts_dir / "input_example.json")

    bad_density = copy.deepcopy(base)
    bad_density["obstacles"]["density"] = 20.0
    result = validate_config(bad_density)
    assert result["valid"] is False
    assert any("density" in message for message in result["errors"])

    missing_seed = copy.deepcopy(base)
    missing_seed["obstacles"]["seed"] = None
    result = validate_config(missing_seed)
    assert result["valid"] is False
    assert any("semilla" in message for message in result["errors"])

    ordered = copy.deepcopy(base)
    ordered["obstacles"]["distribution"] = "ordered"
    ordered["obstacles"]["seed"] = None
    assert validate_config(ordered)["valid"] is True

    bad_window = copy.deepcopy(base)
    bad_window["evaluation"]["effective_diffusivity_fit_window"] = [0.5, 3.0]
    result = validate_config(bad_window)
    assert result["valid"] is False
    assert any("fit_window" in message for message in result["errors"])


def test_validate_config_never_raises_on_malformed_inputs():
    for bad in ({}, {"domain": None}, {"domain": {"grid_shape": [25]}}, []):
        result = validate_config(bad)  # type: ignore[arg-type]
        assert result["valid"] is False
        assert result["errors"]
        assert isinstance(result["derived_parameters"], dict)


def test_convergence_configs_keep_domain_and_stability(configs_dir, load_json):
    bundle = load_json(configs_dir / "validation.json")
    convergence = bundle["configs"]["convergence"]
    expected = {
        "convergence_25": ((25, 25, 25), 0.001, 0.001),
        "convergence_50": ((50, 50, 50), 0.0005, 0.00025),
        "convergence_100": ((100, 100, 100), 0.00025, 0.0000625),
    }
    assert [c["run_id"] for c in convergence] == list(expected)
    for config in convergence:
        result = validate_config(config)
        assert result["valid"] is True, result["errors"]
        shape, dx, dt = expected[config["run_id"]]
        assert tuple(config["domain"]["grid_shape"]) == shape
        assert config["domain"]["domain_size"] == [0.025, 0.025, 0.025]
        assert config["simulation"]["dt"] == pytest.approx(dt)
        assert result["derived_parameters"]["dx"] == pytest.approx(dx)
        assert result["derived_parameters"]["r"] == pytest.approx(0.11625)


# ---------------------------------------------------------------------------
# Plantillas pendientes de I2: xfail estricto (cuando I2 implemente, revisar)
# ---------------------------------------------------------------------------


@pytest.mark.xfail(strict=True, raises=NotImplementedError, reason="I2 pendiente: analytical_solution")
def test_analytical_solution_pending_i2():
    result = analytical_solution(
        (8, 8, 8),
        (0.008, 0.008, 0.008),
        0.00011625,
        [0.0, 0.01],
        [(1, 0, 0)],
        [10.0],
        20.0,
    )
    assert result.shape == (2, 8, 8, 8)


@pytest.mark.xfail(strict=True, raises=NotImplementedError, reason="I2 pendiente: calculate_rmse")
def test_calculate_rmse_pending_i2(sample_fields):
    value = calculate_rmse(sample_fields["uniform_field"], sample_fields["uniform_field"])
    assert value == pytest.approx(0.0)


@pytest.mark.xfail(strict=True, raises=NotImplementedError, reason="I2 pendiente: check_energy_conservation")
def test_check_energy_conservation_pending_i2(sample_fields):
    result = check_energy_conservation(
        sample_fields["hot_region_field"], sample_fields["hot_region_field"]
    )
    assert result["passed"] is True


@pytest.mark.xfail(strict=True, raises=NotImplementedError, reason="I2 pendiente: check_temperature_bounds")
def test_check_temperature_bounds_pending_i2(sample_fields):
    field = sample_fields["hot_region_field"]
    result = check_temperature_bounds(field, 20.0, 80.0)
    assert result["passed"] is True


@pytest.mark.xfail(strict=True, raises=NotImplementedError, reason="I2 pendiente: check_obstacle_insulation")
def test_check_obstacle_insulation_pending_i2(sample_fields):
    result = check_obstacle_insulation(
        sample_fields["barrier_field"],
        sample_fields["barrier_field"],
        sample_fields["barrier_mask"],
    )
    assert result["passed"] is True


@pytest.mark.xfail(strict=True, raises=NotImplementedError, reason="I2 pendiente: run_convergence_study")
def test_run_convergence_study_pending_i2(configs_dir, load_json):
    bundle = load_json(configs_dir / "validation.json")
    result = run_convergence_study(bundle["configs"]["convergence"])
    assert isinstance(result, dict)
