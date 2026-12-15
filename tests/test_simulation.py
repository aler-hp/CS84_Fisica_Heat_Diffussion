"""Pruebas basicas de la interfaz del simulador (I1).

Las pruebas marcadas con ``xfail(strict=True)`` corresponden a funcionalidades
que el repositorio base deja explicitamente pendientes a I1. Cuando I1 las
implemente, esas pruebas pasaran a XPASS y fallaran de forma estricta para
recordar que deben convertirse en pruebas normales.
"""

from __future__ import annotations

import numpy as np
import pytest

from simulation import (
    HeatSimulator,
    central_hot_region,
    generate_obstacles,
    uniform_field,
    update_temperature,
)


def test_central_hot_region_matches_reference_fixture(sample_fields):
    expected = sample_fields["reference_field"]
    generated = central_hot_region(
        (25, 25, 25), 0.001, 20.0, 80.0, (0.005, 0.005, 0.005)
    )
    assert generated.shape == (25, 25, 25)
    assert generated.dtype == np.float64
    np.testing.assert_array_equal(generated, expected)
    assert int(np.count_nonzero(generated == 80.0)) == 125
    assert float(generated.min()) == 20.0
    assert float(generated.max()) == 80.0


def test_central_hot_region_validates_arguments():
    with pytest.raises(ValueError):
        central_hot_region((5, 5), 0.001, 20.0, 80.0, (0.001, 0.001, 0.001))
    with pytest.raises(ValueError):
        central_hot_region((5, 5, 5), 0.0, 20.0, 80.0, (0.001, 0.001, 0.001))
    with pytest.raises(ValueError):
        central_hot_region((5, 5, 5), 0.001, 20.0, 80.0, (1.0, 0.001, 0.001))


def test_uniform_field_helper(sample_fields):
    field = uniform_field((5, 5, 5), 20.0)
    np.testing.assert_array_equal(field, sample_fields["uniform_field"])
    assert field.dtype == np.float64


def test_from_config_baseline_initial_state(configs_dir, load_json):
    config = load_json(configs_dir / "baseline.json")
    sim = HeatSimulator.from_config(config)
    T = sim.get_temperature()
    mask = sim.get_obstacles()

    assert T.shape == (25, 25, 25)
    assert T.dtype == np.float64
    assert mask.shape == T.shape
    assert mask.dtype == np.bool_
    assert not mask.any()
    assert sim.get_time() == 0.0
    assert float(T.min()) == 20.0
    assert float(T.max()) == 80.0
    assert sim.r <= 1.0 / 6.0
    assert sim.r == pytest.approx(0.11625)


def test_step_incremental_and_energy_conservation(configs_dir, load_json):
    config = load_json(configs_dir / "baseline.json")
    sim = HeatSimulator.from_config(config)
    initial = sim.get_temperature()
    initial_sum = float(initial.sum())

    sim.step(1)
    assert sim.get_time() == pytest.approx(0.001)
    after_one = sim.get_temperature()
    assert not np.array_equal(after_one, initial)
    assert float(after_one.max()) <= 80.0 + 1e-12
    assert float(after_one.min()) >= 20.0 - 1e-12

    sim.step(2)
    assert sim.get_time() == pytest.approx(0.003)
    assert float(sim.get_temperature().sum()) == pytest.approx(initial_sum, rel=1e-12)
    assert float(sim.get_temperature().max()) <= 80.0 + 1e-12
    assert float(sim.get_temperature().min()) >= 20.0 - 1e-12


def test_uniform_field_remains_uniform(sample_fields):
    field = sample_fields["uniform_field"]
    mask = sample_fields["uniform_mask"]
    sim = HeatSimulator(field, mask, dx=0.001, dt=0.001, D=0.00011625)
    sim.step(5)
    np.testing.assert_allclose(sim.get_temperature(), 20.0, rtol=0.0, atol=1e-13)


def test_update_temperature_matches_reference_core(sample_fields):
    field = sample_fields["hot_region_field"]
    mask = sample_fields["hot_region_mask"]
    r = 0.11625
    updated = update_temperature(field, mask, r)
    padded = np.pad(field, 1, mode="edge")
    neighbours = (
        padded[2:, 1:-1, 1:-1]
        + padded[:-2, 1:-1, 1:-1]
        + padded[1:-1, 2:, 1:-1]
        + padded[1:-1, :-2, 1:-1]
        + padded[1:-1, 1:-1, 2:]
        + padded[1:-1, 1:-1, :-2]
    )
    expected = field + r * (neighbours - 6.0 * field)
    np.testing.assert_allclose(updated, expected, rtol=0.0, atol=1e-13)


def test_getters_return_copies_and_reset_restores_state(sample_fields):
    field = sample_fields["hot_region_field"].copy()
    mask = sample_fields["hot_region_mask"].copy()
    mask[0, 0, 0] = True  # mascara con un obstaculo para comprobar reset
    initial_field = field.copy()
    initial_mask = mask.copy()

    sim = HeatSimulator(field, mask, dx=0.001, dt=0.001, D=0.00011625)

    returned_T = sim.get_temperature()
    returned_mask = sim.get_obstacles()
    returned_T[:] = -123.0
    returned_mask[:] = True
    np.testing.assert_array_equal(sim.get_temperature(), initial_field)
    np.testing.assert_array_equal(sim.get_obstacles(), initial_mask)

    # El simulador mantiene su propia copia aunque el llamador modifique las entradas.
    field[:] = -50.0
    mask[:] = False
    np.testing.assert_array_equal(sim.get_temperature(), initial_field)
    np.testing.assert_array_equal(sim.get_obstacles(), initial_mask)

    sim.reset()
    assert sim.get_time() == 0.0
    np.testing.assert_array_equal(sim.get_temperature(), initial_field)
    np.testing.assert_array_equal(sim.get_obstacles(), initial_mask)


def test_reset_after_steps_baseline(configs_dir, load_json):
    config = load_json(configs_dir / "baseline.json")
    sim = HeatSimulator.from_config(config)
    initial = sim.get_temperature()
    sim.step(3)
    assert not np.array_equal(sim.get_temperature(), initial)
    sim.reset()
    assert sim.get_time() == 0.0
    np.testing.assert_array_equal(sim.get_temperature(), initial)


def test_constructor_validates_dimensions_and_types(sample_fields):
    field = sample_fields["uniform_field"]
    mask = sample_fields["uniform_mask"]

    with pytest.raises(ValueError):
        HeatSimulator(field, np.zeros((4, 4, 4), dtype=bool), 0.001, 0.001, 0.00011625)
    with pytest.raises(TypeError):
        HeatSimulator(field, np.zeros((5, 5, 5), dtype=np.int8), 0.001, 0.001, 0.00011625)
    with pytest.raises(ValueError):
        HeatSimulator(field, mask, 0.001, 0.001, 1.0)  # r >> 1/6
    with pytest.raises(ValueError):
        HeatSimulator(field.astype(np.float64), mask, 0.0, 0.001, 0.00011625)


def test_step_validates_n(configs_dir, load_json):
    config = load_json(configs_dir / "baseline.json")
    sim = HeatSimulator.from_config(config)
    with pytest.raises(ValueError):
        sim.step(-1)
    with pytest.raises(TypeError):
        sim.step(1.5)  # type: ignore[arg-type]
    sim.step(0)
    assert sim.get_time() == 0.0


def test_from_config_rejects_non_cubic_domain(configs_dir, load_json):
    config = load_json(configs_dir / "baseline.json")
    config["domain"]["grid_shape"] = [25, 25, 20]
    with pytest.raises(ValueError):
        HeatSimulator.from_config(config)


@pytest.mark.xfail(
    strict=True,
    raises=NotImplementedError,
    reason="I1 pendiente: generacion de obstaculos y actualizacion con celdas bloqueadas",
)
def test_from_config_with_obstacles_pending_i1(configs_dir, load_json):
    config = load_json(configs_dir / "pilot.json")
    assert config["obstacles"]["distribution"] == "random"
    assert config["obstacles"]["density"] > 0.0
    HeatSimulator.from_config(config)


@pytest.mark.xfail(
    strict=True,
    raises=NotImplementedError,
    reason="I1 pendiente: generate_obstacles",
)
def test_generate_obstacles_pending_i1():
    mask = generate_obstacles((10, 10, 10), 0.2, "random", seed=42)
    assert mask.dtype == np.bool_
    assert mask.shape == (10, 10, 10)


@pytest.mark.xfail(
    strict=True,
    raises=NotImplementedError,
    reason="I1 pendiente: intercambio termico solo entre celdas libres",
)
def test_update_with_obstacles_pending_i1(sample_fields):
    field = sample_fields["hot_region_field"]
    obstacle_mask = np.zeros_like(field, dtype=bool)
    obstacle_mask[4, 4, 4] = True
    sim = HeatSimulator(field, obstacle_mask, 0.001, 0.001, 0.00011625)
    sim.step(1)
    assert sim.get_obstacles()[4, 4, 4]
