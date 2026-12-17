"""Pruebas de configuracion JSON, modificaciones puras y mallas rectangulares (I4 V0.1)."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from experimentation import (
    default_config,
    expand_experiment_plan,
    get_default_config,
    get_default_configs,
    load_config,
    load_default_config,
    modify_config,
    resize_grid,
    save_config,
    set_domain_size,
    set_grid,
    set_nested_value,
    set_resolution,
    update_config,
    validate_configuration,
)
from validation import validate_config


def test_default_configs_are_independent_copies():
    first = get_default_config("baseline")
    second = load_default_config("baseline")
    assert first == second
    assert first["domain"]["grid_shape"] == [25, 25, 25]

    first["simulation"]["dt"] = 0.5
    first["domain"]["grid_shape"][0] = 1
    third = default_config("baseline")
    assert third["simulation"]["dt"] == 0.001
    assert third["domain"]["grid_shape"] == [25, 25, 25]

    all_defaults = get_default_configs()
    assert set(all_defaults) == {"baseline", "pilot"}
    assert all_defaults["pilot"]["run_id"] == "pilot_random_20_seed42"


def test_load_and_save_config_roundtrip_without_mutation(tmp_path, configs_dir, load_json):
    source = load_json(configs_dir / "baseline.json")
    before = copy.deepcopy(source)
    target = tmp_path / "nested" / "saved_config.json"

    written = save_config(source, target)
    assert written == target
    assert target.is_file()
    assert source == before

    loaded = load_config(target)
    assert loaded == source
    assert loaded is not source
    raw = target.read_text(encoding="utf-8")
    assert raw.endswith("\n")
    assert json.loads(raw) == source


def test_load_config_rejects_non_object_json(tmp_path):
    path = tmp_path / "lista.json"
    path.write_text("[1, 2, 3]\n", encoding="utf-8")
    with pytest.raises(ValueError):
        load_config(path)
    with pytest.raises(FileNotFoundError):
        load_config(tmp_path / "no_existe.json")


def test_update_and_modify_nested_parameters_do_not_mutate_original():
    base = get_default_config("baseline")
    before = copy.deepcopy(base)

    updated = update_config(
        base,
        {
            "run_id": "custom_run",
            "simulation.dt": 0.0005,
            "domain": {"grid_shape": [10, 12, 14]},
            "evaluation.snapshot_interval_steps": 5,
        },
    )
    assert base == before
    assert updated["run_id"] == "custom_run"
    assert updated["simulation"]["dt"] == 0.0005
    assert updated["domain"]["grid_shape"] == [10, 12, 14]
    assert updated["evaluation"]["snapshot_interval_steps"] == 5
    assert updated["domain"]["domain_size"] == base["domain"]["domain_size"]
    # Otras claves anidadas se conservan.
    assert updated["simulation"]["max_time"] == base["simulation"]["max_time"]
    assert updated["physics"] == base["physics"]

    modified = modify_config(base, {"obstacles.density": 0.2}, run_id="otro")
    assert base == before
    assert modified["obstacles"]["density"] == 0.2
    assert modified["run_id"] == "otro"

    single = set_nested_value(base, "physics.diffusivity", 0.0002)
    assert base == before
    assert single["physics"]["diffusivity"] == 0.0002
    assert base["physics"]["diffusivity"] == 0.00011625


def test_update_config_rejects_invalid_update_containers():
    base = get_default_config("baseline")
    with pytest.raises(TypeError):
        update_config(base, ["no", "mapping"])  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        update_config(base, {"run_id.deep": 1})


def test_rectangular_grid_keeps_cubic_cells_and_physical_coherence():
    base = get_default_config("baseline")
    before = copy.deepcopy(base)

    rect = set_resolution(base, 9, 12, 15, dx=0.001)
    assert base == before
    assert rect["domain"]["grid_shape"] == [9, 12, 15]
    assert rect["domain"]["domain_size"] == pytest.approx([0.009, 0.012, 0.015])
    assert rect["domain"]["domain_size"][0] / rect["domain"]["grid_shape"][0] == pytest.approx(0.001)
    assert rect["domain"]["domain_size"][1] / rect["domain"]["grid_shape"][1] == pytest.approx(0.001)
    assert rect["domain"]["domain_size"][2] / rect["domain"]["grid_shape"][2] == pytest.approx(0.001)

    # La validacion fisica/numerica real de I2 acepta la malla rectangular.
    result = validate_configuration(rect)
    assert result["valid"] is True, result["errors"]
    assert result["derived_parameters"]["dx"] == pytest.approx(0.001)
    assert result["derived_parameters"]["r"] == pytest.approx(0.11625)

    # Mantener dx actual al cambiar solo la resolucion.
    rect2 = resize_grid(rect, 10, 11, 12)
    assert rect2["domain"]["grid_shape"] == [10, 11, 12]
    assert rect2["domain"]["domain_size"] == pytest.approx([0.010, 0.011, 0.012])

    # set_grid admite nx/ny/nz y domain_size explicito coherente.
    rect3 = set_grid(base, nx=8, ny=10, nz=12, dx=0.002)
    assert rect3["domain"]["domain_size"] == pytest.approx([0.016, 0.020, 0.024])
    rect4 = set_domain_size(base, [0.010, 0.020, 0.030], grid_shape=[10, 20, 30])
    assert rect4["domain"]["grid_shape"] == [10, 20, 30]
    assert rect4["domain"]["domain_size"] == pytest.approx([0.010, 0.020, 0.030])


def test_rectangular_grid_helpers_reject_inconsistent_geometry():
    base = get_default_config("baseline")
    with pytest.raises(ValueError):
        set_grid(base, [9, 12, 15], domain_size=[0.009, 0.012, 0.020])
    with pytest.raises(ValueError):
        set_grid(base, [9, 12, 15], domain_size=[0.009, 0.012, 0.015], dx=0.002)
    with pytest.raises(ValueError):
        set_resolution(base, 9, 12, 15, dx=-0.001)
    with pytest.raises(ValueError):
        set_grid(base, [9, 0, 15])
    with pytest.raises(ValueError):
        set_resolution(base, 9, 12, 15, grid_shape=[9, 12, 15])


def test_validate_configuration_delegates_to_injected_validator_without_mutating():
    base = get_default_config("baseline")
    before = copy.deepcopy(base)
    calls = []

    def fake_validator(config):
        calls.append(copy.deepcopy(config))
        config["run_id"] = "mutado_por_validador"
        return {
            "valid": True,
            "errors": [],
            "warnings": ["aviso de prueba"],
            "derived_parameters": {"dx": 0.001, "r": 0.11625},
        }

    result = validate_configuration(base, validate_fn=fake_validator)
    assert len(calls) == 1
    assert result["valid"] is True
    assert result["warnings"] == ["aviso de prueba"]
    assert base == before

    invalid = copy.deepcopy(base)
    invalid["simulation"]["dt"] = 0.002
    real_result = validate_configuration(invalid, validate_fn=validate_config)
    assert real_result["valid"] is False
    assert any("inestable" in message.lower() or "1/6" in message for message in real_result["errors"])


# ---------------------------------------------------------------------------
# Expansion del plan experimental (I4 V0.2)
# ---------------------------------------------------------------------------


def test_expand_official_plan_generates_45_independent_reproducible_configs(configs_dir, load_json):
    plan = load_json(configs_dir / "experiment_plan.json")
    before = copy.deepcopy(plan)

    configs = expand_experiment_plan(plan)
    repeated = expand_experiment_plan(plan)
    assert plan == before
    assert configs == repeated
    assert len(configs) == 45
    assert len({config["run_id"] for config in configs}) == 45

    by_distribution: dict[str, list[dict]] = {}
    for config in configs:
        by_distribution.setdefault(config["obstacles"]["distribution"], []).append(config)
    assert {name: len(items) for name, items in by_distribution.items()} == {
        "none": 1,
        "random": 20,
        "ordered": 4,
        "grouped": 20,
    }
    assert by_distribution["none"][0]["run_id"] == "baseline"
    assert by_distribution["none"][0]["obstacles"]["density"] == 0.0

    densities = {0.05, 0.10, 0.20, 0.30}
    for distribution, expected_reps, stochastic in (
        ("random", 5, True),
        ("ordered", 1, False),
        ("grouped", 5, True),
    ):
        group = by_distribution[distribution]
        for density in densities:
            subset = [
                config
                for config in group
                if config["obstacles"]["density"] == pytest.approx(density)
            ]
            assert len(subset) == expected_reps
            if stochastic:
                assert sorted(config["obstacles"]["seed"] for config in subset) == [42, 43, 44, 45, 46]
                assert all("_seed" in config["run_id"] for config in subset)
            else:
                assert all(config["obstacles"]["seed"] is None for config in subset)
                assert all("_seed" not in config["run_id"] for config in subset)

    # Identificadores esperados (formato contractual completo).
    expected_run_ids = {"baseline"}
    labels = {0.05: "05", 0.10: "10", 0.20: "20", 0.30: "30"}
    for label in labels.values():
        for seed in range(42, 47):
            expected_run_ids.add(f"random_{label}_seed{seed}")
            expected_run_ids.add(f"grouped_{label}_seed{seed}")
        expected_run_ids.add(f"ordered_{label}")
    assert {config["run_id"] for config in configs} == expected_run_ids

    output_example = load_json(Path(__file__).resolve().parents[1] / "contracts" / "input_example.json")
    expected_keys = list(output_example.keys())
    base_domain = copy.deepcopy(plan["base"]["domain"])
    base_physics = copy.deepcopy(plan["base"]["physics"])
    base_simulation = copy.deepcopy(plan["base"]["simulation"])
    for config in configs:
        assert list(config.keys()) == expected_keys
        assert config["domain"] == base_domain
        assert config["physics"] == base_physics
        assert config["simulation"] == base_simulation
        assert validate_configuration(config)["valid"] is True

    # Independencia: mutar una configuracion no afecta a las demas ni al plan.
    configs[0]["obstacles"]["density"] = 0.99
    configs[0]["domain"]["grid_shape"][0] = 1
    assert configs[1]["obstacles"]["density"] in {0.05, 0.10, 0.20, 0.30}
    assert configs[1]["domain"]["grid_shape"] == [25, 25, 25]
    assert plan == before


def test_expand_custom_reduced_plan_is_dynamic(configs_dir, load_json):
    base = load_json(configs_dir / "baseline.json")
    custom_plan = {
        "base": copy.deepcopy(base),
        "design": {
            "baseline": {"enabled": False},
            "densities": [0.15, 0.075],
            "distributions": [
                {"name": "random", "repetitions": 2, "seeds": [7, 8]},
                {"name": "grouped", "repetitions": 1, "seeds": [9]},
                {"name": "ordered", "repetitions": 1, "seeds": [None]},
            ],
        },
    }
    before = copy.deepcopy(custom_plan)
    configs = expand_experiment_plan(custom_plan)
    assert custom_plan == before
    assert len(configs) == 2 * (2 + 1 + 1)
    assert [config["run_id"] for config in configs] == [
        "random_15_seed7",
        "random_15_seed8",
        "grouped_15_seed9",
        "ordered_15",
        "random_7p5_seed7",
        "random_7p5_seed8",
        "grouped_7p5_seed9",
        "ordered_7p5",
    ]
    assert all(config["experiment_id"] == "baseline" for config in configs)
    assert all(validate_configuration(config)["valid"] for config in configs)
    assert len({id(config) for config in configs}) == len(configs)


def test_expand_custom_plan_preserves_base_parameters_and_detects_duplicates(configs_dir, load_json):
    base = load_json(configs_dir / "baseline.json")
    base["experiment_id"] = "custom_base"
    base["simulation"]["max_time"] = 0.012
    base["evaluation"]["snapshot_interval_steps"] = 3
    plan = {
        "base": base,
        "design": {
            "baseline": {"enabled": True, "run_id": "control", "experiment_id": "custom"},
            "densities": [0.2],
            "distributions": [{"name": "random", "seeds": [11]}],
        },
    }
    configs = expand_experiment_plan(plan)
    assert [config["run_id"] for config in configs] == ["control", "random_20_seed11"]
    assert configs[0]["experiment_id"] == "custom"
    assert configs[1]["experiment_id"] == "custom_base"
    for config in configs:
        assert config["simulation"]["max_time"] == 0.012
        assert config["evaluation"]["snapshot_interval_steps"] == 3

    duplicate_plan = copy.deepcopy(plan)
    duplicate_plan["design"]["baseline"]["run_id"] = "random_20_seed11"
    with pytest.raises(ValueError):
        expand_experiment_plan(duplicate_plan)

    bad_seed_plan = copy.deepcopy(plan)
    bad_seed_plan["design"]["distributions"] = [{"name": "random", "seeds": [None]}]
    with pytest.raises(ValueError):
        expand_experiment_plan(bad_seed_plan)

    bad_density_plan = copy.deepcopy(plan)
    bad_density_plan["design"]["densities"] = [20.0]
    with pytest.raises(ValueError):
        expand_experiment_plan(bad_density_plan)

    with pytest.raises(TypeError):
        expand_experiment_plan(["no", "es", "plan"])  # type: ignore[arg-type]

def test_hot_region_cells_and_maintain_helpers_preserve_legacy_configs():
    from experimentation import (
        set_hot_region_cells,
        set_maintain_hot_temperature,
    )

    base = copy.deepcopy(get_default_config("baseline"))
    before = copy.deepcopy(base)
    updated = set_hot_region_cells(base, 3, 5, 7)
    assert base == before  # pureza
    assert updated["initial_conditions"]["hot_region_size"] == pytest.approx(
        [0.003, 0.005, 0.007]
    )
    assert "maintain_hot_temperature" not in updated["initial_conditions"]
    kept = set_maintain_hot_temperature(updated, True)
    assert kept["initial_conditions"]["maintain_hot_temperature"] is True
    assert validate_config(kept)["valid"] is True
    off = set_maintain_hot_temperature(kept, False)
    assert off["initial_conditions"]["maintain_hot_temperature"] is False

    for bad in [(0, 5, 5), (3, 0, 5), (-1, 5, 5), (3.5, 5, 5), (30, 5, 5)]:
        with pytest.raises(ValueError):
            set_hot_region_cells(base, *bad)
    with pytest.raises(ValueError):
        set_maintain_hot_temperature(base, 1)  # type: ignore[arg-type]


def test_official_plan_configs_remain_legacy_compatible():
    plan = json.loads(
        (Path(__file__).resolve().parents[1] / "configs" / "experiment_plan.json").read_text(
            encoding="utf-8"
        )
    )
    configs = expand_experiment_plan(plan)
    assert len(configs) == 45
    assert all(
        "maintain_hot_temperature"
        not in config["initial_conditions"]
        for config in configs
    )
    assert all(
        config["initial_conditions"]["hot_region_size"]
        == [0.005, 0.005, 0.005]
        for config in configs
    )
    # Las 45 configuraciones oficiales siguen siendo válidas sin el nuevo campo.
    assert all(validate_config(config)["valid"] for config in configs)
