"""Pruebas de la interfaz y la fisica del simulador (I1)."""

from __future__ import annotations

import copy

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


def test_from_config_with_obstacles(configs_dir, load_json):
    config = load_json(configs_dir / "pilot.json")
    assert config["obstacles"]["distribution"] == "random"
    assert config["obstacles"]["density"] > 0.0

    sim = HeatSimulator.from_config(config)
    T = sim.get_temperature()
    mask = sim.get_obstacles()

    assert mask.dtype == np.bool_
    assert mask.shape == T.shape
    assert mask.any()
    assert not mask[T == 80.0].any()  # region caliente protegida

    expected = generate_obstacles(
        T.shape,
        config["obstacles"]["density"],
        "random",
        seed=config["obstacles"]["seed"],
        protected_region=T == 80.0,
    )
    np.testing.assert_array_equal(mask, expected)

    free_sum = float(T[~mask].sum())
    blocked_initial = T[mask].copy()
    sim.step(5)
    T_after = sim.get_temperature()
    assert float(T_after[~mask].sum()) == pytest.approx(free_sum, rel=1e-12)
    np.testing.assert_array_equal(T_after[mask], blocked_initial)
    assert sim.get_time() == pytest.approx(0.005)
    assert float(T_after[~mask].max()) <= 80.0 + 1e-12
    assert float(T_after[~mask].min()) >= 20.0 - 1e-12

    sim.reset()
    assert sim.get_time() == 0.0
    np.testing.assert_array_equal(sim.get_temperature(), T)
    np.testing.assert_array_equal(sim.get_obstacles(), mask)


@pytest.mark.parametrize("distribution", ["random", "ordered", "grouped"])
def test_from_config_obstacle_distributions_protect_hot_region(
    configs_dir, load_json, distribution
):
    config = copy.deepcopy(load_json(configs_dir / "pilot.json"))
    config["obstacles"]["distribution"] = distribution
    if distribution == "ordered":
        config["obstacles"]["seed"] = None
    sim = HeatSimulator.from_config(config)
    T = sim.get_temperature()
    mask = sim.get_obstacles()
    assert mask.any()
    assert not mask[T == 80.0].any()
    assert float(mask.mean()) == pytest.approx(0.20, abs=0.03)


def test_generate_obstacles_basic_properties():
    mask = generate_obstacles((10, 10, 10), 0.2, "random", seed=42)
    assert mask.dtype == np.bool_
    assert mask.shape == (10, 10, 10)
    assert int(mask.sum()) == 200
    assert float(mask.mean()) == pytest.approx(0.2)


@pytest.mark.parametrize("distribution", ["random", "ordered", "grouped"])
def test_generate_obstacles_respects_protected_region(distribution):
    protected = np.zeros((10, 10, 10), dtype=bool)
    protected[3:7, 3:7, 3:7] = True
    mask = generate_obstacles(
        (10, 10, 10), 0.2, distribution, seed=42, protected_region=protected
    )
    assert mask.dtype == np.bool_
    assert mask.shape == (10, 10, 10)
    assert not mask[protected].any()
    assert int(mask.sum()) <= int((~protected).sum())


@pytest.mark.parametrize("distribution", ["random", "grouped"])
def test_obstacles_reproducible_with_seed(distribution):
    first = generate_obstacles((12, 12, 12), 0.25, distribution, seed=123)
    second = generate_obstacles((12, 12, 12), 0.25, distribution, seed=123)
    other = generate_obstacles((12, 12, 12), 0.25, distribution, seed=124)
    np.testing.assert_array_equal(first, second)
    assert not np.array_equal(first, other)


def test_ordered_obstacles_are_deterministic_and_seed_independent():
    first = generate_obstacles((12, 12, 12), 0.2, "ordered", seed=None)
    second = generate_obstacles((12, 12, 12), 0.2, "ordered", seed=999)
    np.testing.assert_array_equal(first, second)
    assert int(first.sum()) == int(round(0.2 * 12 * 12 * 12))


def test_grouped_obstacles_form_clusters():
    shape = (12, 12, 12)
    random_mask = generate_obstacles(shape, 0.25, "random", seed=7)
    grouped_mask = generate_obstacles(shape, 0.25, "grouped", seed=7)
    assert int(grouped_mask.sum()) == int(random_mask.sum())

    def adjacent_pairs(mask: np.ndarray) -> int:
        pairs = (mask[1:, :, :] & mask[:-1, :, :]).sum()
        pairs += (mask[:, 1:, :] & mask[:, :-1, :]).sum()
        pairs += (mask[:, :, 1:] & mask[:, :, :-1]).sum()
        return int(pairs)

    assert adjacent_pairs(grouped_mask) > adjacent_pairs(random_mask)


def test_generate_obstacles_edge_densities_and_validation():
    empty = generate_obstacles((6, 6, 6), 0.0, "random", seed=1)
    assert not empty.any()
    full = generate_obstacles((6, 6, 6), 1.0, "ordered")
    assert full.all()

    with pytest.raises(ValueError):
        generate_obstacles((6, 6), 0.1, "random")
    with pytest.raises(ValueError):
        generate_obstacles((6, 6, 6), -0.1, "random")
    with pytest.raises(ValueError):
        generate_obstacles((6, 6, 6), 1.1, "random")
    with pytest.raises(ValueError):
        generate_obstacles((6, 6, 6), np.nan, "random")
    with pytest.raises(ValueError):
        generate_obstacles((6, 6, 6), 0.1, "desconocida")
    with pytest.raises(ValueError):
        generate_obstacles(
            (6, 6, 6), 0.1, "random", protected_region=np.zeros((6, 6, 6))
        )


def test_update_temperature_with_obstacles_isolates_and_conserves():
    field = central_hot_region((9, 9, 9), 0.001, 20.0, 80.0, (0.003, 0.003, 0.003))
    mask = np.zeros_like(field, dtype=bool)
    mask[4, 4, 4] = True
    mask[2:6, 6, 2:6] = True
    field[mask] = 999.0  # valor basura que debe permanecer invariante
    mask_before = mask.copy()

    sim = HeatSimulator(field, mask, dx=0.001, dt=0.001, D=0.00011625)
    initial = sim.get_temperature()
    free_initial_sum = float(initial[~mask].sum())
    free_min = float(initial[~mask].min())
    free_max = float(initial[~mask].max())

    sim.step(20)
    updated = sim.get_temperature()
    np.testing.assert_array_equal(sim.get_obstacles(), mask_before)
    np.testing.assert_array_equal(updated[mask], initial[mask])
    assert float(updated[~mask].sum()) == pytest.approx(free_initial_sum, rel=1e-11)
    assert float(updated[~mask].min()) >= free_min - 1e-12
    assert float(updated[~mask].max()) <= free_max + 1e-12


def test_barrier_separates_domain_into_independent_regions(sample_fields):
    field = sample_fields["barrier_field"]
    mask = sample_fields["barrier_mask"]
    sim = HeatSimulator(field, mask, dx=0.001, dt=0.001, D=0.00011625)
    initial = sim.get_temperature()

    sim.step(25)
    updated = sim.get_temperature()

    # Las celdas bloqueadas conservan su valor basura.
    np.testing.assert_array_equal(updated[mask], initial[mask])
    np.testing.assert_array_equal(updated[mask], 999.0)
    # La barrera completa impide cualquier intercambio entre ambos lados.
    np.testing.assert_allclose(updated[:2, :, :], 80.0, rtol=0.0, atol=1e-12)
    np.testing.assert_allclose(updated[3:, :, :], 20.0, rtol=0.0, atol=1e-12)


def test_update_temperature_with_obstacles_validation(sample_fields):
    field = sample_fields["hot_region_field"]
    mask = np.zeros_like(field, dtype=bool)
    mask[0, 0, 0] = True
    with pytest.raises(ValueError):
        update_temperature(field, mask, 0.2)
    with pytest.raises(ValueError):
        update_temperature(field, mask.astype(np.int8), 0.1)
    with pytest.raises(ValueError):
        update_temperature(field, np.zeros((3, 3, 3), dtype=bool), 0.1)


def test_random_obstacle_simulation_preserves_bounds_and_energy():
    field = central_hot_region((15, 15, 15), 0.001, 20.0, 80.0, (0.003, 0.003, 0.003))
    protected = field == 80.0
    mask = generate_obstacles(
        field.shape, 0.3, "grouped", seed=17, protected_region=protected
    )
    sim = HeatSimulator(field, mask, dx=0.001, dt=0.001, D=0.00011625)
    initial = sim.get_temperature()
    free_sum = float(initial[~mask].sum())
    sim.step(100)
    updated = sim.get_temperature()
    assert float(updated[~mask].sum()) == pytest.approx(free_sum, rel=1e-10)
    np.testing.assert_array_equal(updated[mask], initial[mask])
    assert float(updated[~mask].min()) >= 20.0 - 1e-12
    assert float(updated[~mask].max()) <= 80.0 + 1e-12
    # La dispersion del campo libre debe reducirse con la difusion.
    assert updated[~mask].std() < initial[~mask].std()

def test_hot_region_sizes_centered_rectangular_and_protected_from_obstacles():
    import copy
    from experimentation import get_default_config
    from validation import validate_config

    base = get_default_config("baseline")
    shape = (11, 13, 15)
    dx = 0.001
    base["domain"]["grid_shape"] = list(shape)
    base["domain"]["domain_size"] = [n * dx for n in shape]
    base["obstacles"] = {
        "distribution": "random",
        "density": 0.20,
        "seed": 42,
        "protect_hot_region": True,
    }
    for cells in ((3, 3, 3), (5, 5, 5), (9, 9, 9), (3, 5, 7)):
        config = copy.deepcopy(base)
        config["initial_conditions"]["hot_region_size"] = [
            count * dx for count in cells
        ]
        validation = validate_config(config)
        assert validation["valid"] is True, validation["errors"]
        sim = HeatSimulator.from_config(config)
        temperature = sim.get_temperature()
        mask = sim.get_obstacles()
        hot_mask = temperature == 80.0
        assert int(hot_mask.sum()) == cells[0] * cells[1] * cells[2]
        expected = np.zeros(shape, dtype=bool)
        slices = []
        for n, count in zip(shape, cells):
            start = (n - count) // 2
            slices.append(slice(start, start + count))
        expected[tuple(slices)] = True
        np.testing.assert_array_equal(hot_mask, expected)
        assert not mask[hot_mask].any()  # región caliente protegida
        # El resto de celdas libres no protegidas inicia a temperatura ambiente.
        free_ambient = (~mask) & (~hot_mask)
        assert np.all(temperature[free_ambient] == 20.0)


def test_fixed_hot_temperature_source_each_physical_step_and_reset():
    import copy
    from experimentation import get_default_config
    from validation import validate_config

    config = copy.deepcopy(get_default_config("baseline"))
    shape = (9, 9, 9)
    dx = 0.001
    config["run_id"] = "fixed_source_test"
    config["domain"]["grid_shape"] = list(shape)
    config["domain"]["domain_size"] = [n * dx for n in shape]
    config["initial_conditions"]["hot_region_size"] = [0.003, 0.005, 0.007]
    config["initial_conditions"]["maintain_hot_temperature"] = True
    config["simulation"]["max_time"] = 0.010
    config["obstacles"] = {
        "distribution": "random",
        "density": 0.15,
        "seed": 42,
        "protect_hot_region": True,
    }
    validation = validate_config(config)
    assert validation["valid"] is True, validation["errors"]
    assert any("conservación de energía" in w.lower() for w in validation["warnings"])

    sim = HeatSimulator.from_config(config)
    assert sim.maintain_hot_temperature is True
    assert sim.fixed_temperature == pytest.approx(80.0)
    fixed_mask = sim.fixed_temperature_mask
    assert fixed_mask is not None
    assert int(fixed_mask.sum()) == 3 * 5 * 7
    initial = sim.get_temperature()
    mask = sim.get_obstacles()
    assert not (fixed_mask & mask).any()
    initial_sum = float(initial[~mask].sum())
    initial_mean = float(initial[~mask].mean())

    sim.step(1)
    after_one = sim.get_temperature()
    np.testing.assert_allclose(after_one[fixed_mask], 80.0, rtol=0.0, atol=1e-12)
    assert float(after_one[fixed_mask].min()) == pytest.approx(80.0)
    assert float(after_one[fixed_mask].max()) == pytest.approx(80.0)
    # Difusión hacia celdas libres circundantes no fijas.
    non_fixed_free = (~mask) & (~fixed_mask)
    ambient_mask = non_fixed_free & (initial == 20.0)
    assert np.any(after_one[ambient_mask] > 20.0)
    assert float(after_one[~mask].sum()) > initial_sum

    sim.step(9)
    after_ten = sim.get_temperature()
    np.testing.assert_allclose(after_ten[fixed_mask], 80.0, rtol=0.0, atol=1e-12)
    assert float(after_ten[~mask].mean()) > initial_mean
    np.testing.assert_array_equal(after_ten[mask], initial[mask])

    # Reinicio: recupera exactamente el campo inicial y mantiene la fuente activa.
    sim.reset()
    assert sim.get_time() == 0.0
    np.testing.assert_array_equal(sim.get_temperature(), initial)
    sim.step(2)
    np.testing.assert_allclose(
        sim.get_temperature()[fixed_mask], 80.0, rtol=0.0, atol=1e-12
    )


def test_fixed_source_ignores_blocked_cells_when_hot_region_not_protected():
    shape = (7, 7, 7)
    dx = 0.001
    initial = central_hot_region(shape, dx, 20.0, 80.0, (0.003, 0.003, 0.003))
    mask = np.zeros(shape, dtype=bool)
    mask[3, 3, 3] = True  # obstáculo dentro de la región caliente
    fixed_mask = (initial == 80.0) & ~mask
    sim = HeatSimulator(
        initial,
        mask,
        dx,
        dx,
        0.00011625,
        fixed_temperature_mask=fixed_mask,
        fixed_temperature=80.0,
    )
    assert sim.maintain_hot_temperature is True
    blocked_value = float(initial[mask][0])
    sim.step(8)
    final = sim.get_temperature()
    np.testing.assert_array_equal(final[mask], initial[mask])
    assert float(final[mask][0]) == pytest.approx(blocked_value)
    np.testing.assert_allclose(final[fixed_mask], 80.0, rtol=0.0, atol=1e-12)
    with pytest.raises(ValueError):
        HeatSimulator(
            initial,
            mask,
            dx,
            dx,
            0.00011625,
            fixed_temperature_mask=fixed_mask,
            fixed_temperature=None,
        )
    with pytest.raises(ValueError):
        HeatSimulator(
            initial,
            mask,
            dx,
            dx,
            0.00011625,
            fixed_temperature_mask=fixed_mask,
            fixed_temperature=float("nan"),
        )


def test_original_mode_without_maintain_preserves_energy_and_no_source():
    import copy
    from experimentation import get_default_config

    config = copy.deepcopy(get_default_config("baseline"))
    shape = (7, 7, 7)
    dx = 0.001
    config["domain"]["grid_shape"] = list(shape)
    config["domain"]["domain_size"] = [n * dx for n in shape]
    config["initial_conditions"]["hot_region_size"] = [0.003, 0.003, 0.003]
    config["obstacles"] = {
        "distribution": "random",
        "density": 0.15,
        "seed": 42,
        "protect_hot_region": True,
    }
    sim = HeatSimulator.from_config(config)
    assert sim.maintain_hot_temperature is False
    assert sim.fixed_temperature is None
    assert sim.fixed_temperature_mask is None
    initial = sim.get_temperature()
    mask = sim.get_obstacles()
    initial_sum = float(initial[~mask].sum())
    sim.step(12)
    final = sim.get_temperature()
    assert float(final[~mask].sum()) == pytest.approx(initial_sum, rel=1e-12)
    # Comportamiento idéntico a la configuración anterior sin la nueva clave.
    legacy = copy.deepcopy(config)
    legacy["initial_conditions"].pop("maintain_hot_temperature", None)
    sim_legacy = HeatSimulator.from_config(legacy)
    sim_legacy.step(12)
    np.testing.assert_allclose(sim_legacy.get_temperature(), final)
