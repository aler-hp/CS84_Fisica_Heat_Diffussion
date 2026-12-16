"""Pruebas de configuracion JSON, modificaciones puras y mallas rectangulares (I4 V0.1)."""

from __future__ import annotations

import copy
import json

import pytest

from experimentation import (
    default_config,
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
