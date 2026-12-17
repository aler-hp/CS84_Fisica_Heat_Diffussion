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
# Pruebas activas de I2
# ---------------------------------------------------------------------------


def test_analytical_solution():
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


def test_calculate_rmse(sample_fields):
    value = calculate_rmse(sample_fields["uniform_field"], sample_fields["uniform_field"])
    assert value == pytest.approx(0.0)


def test_check_energy_conservation(sample_fields):
    result = check_energy_conservation(
        sample_fields["hot_region_field"], sample_fields["hot_region_field"]
    )
    assert result["passed"] is True


def test_check_temperature_bounds(sample_fields):
    field = sample_fields["hot_region_field"]
    result = check_temperature_bounds(field, 20.0, 80.0)
    assert result["passed"] is True


def test_check_obstacle_insulation(sample_fields):
    result = check_obstacle_insulation(
        sample_fields["barrier_field"],
        sample_fields["barrier_field"],
        sample_fields["barrier_mask"],
    )
    assert result["passed"] is True


def test_run_convergence_study(configs_dir, load_json):
    bundle = load_json(configs_dir / "validation.json")
    result = run_convergence_study(bundle["configs"]["convergence"])
    assert isinstance(result, dict)
    assert all(1.7 < p < 2.3 for p in result["observed_orders"])
    assert result["resolutions"][0]["rmse"] > result["resolutions"][-1]["rmse"]


def test_analytical_decay_and_constant_mode():
    shape=(9,8,7); lengths=(.009,.008,.007); D=.00011625; time=.01
    field=analytical_solution(shape,lengths,D,[0,time],[(1,2,0),(0,0,0)],[10,3],20)
    assert field.dtype==np.float64
    np.testing.assert_allclose(field[1]-23,(field[0]-23)*np.exp(-D*np.pi**2*time*((1/.009)**2+(2/.008)**2)),atol=1e-12)
    assert field[0].mean()==pytest.approx(23)
    for modes,times in [([(-1,0,0)],[0]), ([(.5,0,0)],[0]), ([(1,0,0)],[-1])]:
        with pytest.raises(ValueError): analytical_solution(shape,lengths,D,times,modes,[10])


def test_rmse_temporal_mask_and_negative_cases():
    a=np.zeros((2,2,2,2)); b=a.copy(); mask=np.zeros((2,2,2),bool); mask[0]=True
    b[:,0]=999; b[:,1]=3
    assert calculate_rmse(a,b,mask)==pytest.approx(3)
    with pytest.raises(ValueError): calculate_rmse(a,b,np.ones((2,2,2),bool))
    with pytest.raises(ValueError): calculate_rmse(a,b[0])


def test_checks_detect_deliberate_failures():
    a=np.full((3,3,3),20.); b=a.copy(); b[0,0,0]=21
    mask=np.zeros(a.shape,bool); mask[1]=True
    assert not check_energy_conservation(a,b,mask)['passed']
    assert not check_temperature_bounds(b,20,20,mask)['passed']
    b=a.copy(); b[mask]=99
    assert not check_obstacle_insulation(a,b,mask)['passed']
    assert check_energy_conservation(a,b,mask)['passed']
    assert check_temperature_bounds(b,20,20,mask)['passed']


def test_real_simulator_physical_scenarios(configs_dir,load_json):
    from validation.scenarios import physical_study,isolation_study
    cfg=load_json(configs_dir/'validation.json')['configs']['stable']
    rows=physical_study(cfg)
    assert len(rows)==204 and all(r['passed'] for r in rows)
    assert all(r['blocked_cells']==3125 for r in rows if r['distribution']!='none')
    assert all(r['passed'] for r in isolation_study())


def test_stability_at_limit_and_actual_rejection(configs_dir,load_json):
    from simulation import HeatSimulator
    bundle=load_json(configs_dir/'validation.json')['configs']
    with pytest.raises(ValueError): HeatSimulator.from_config(bundle['unstable'])
    cfg=copy.deepcopy(bundle['stable']); cfg['simulation']['dt']=.001**2/(6*cfg['physics']['diffusivity'])
    result=validate_config(cfg); assert result['valid'] and result['warnings']
    sim=HeatSimulator.from_config(cfg); sim.step(5)
    assert sim.get_temperature().min()>=20-1e-9


def test_protection_and_invalid_seed(configs_dir,load_json):
    cfg=load_json(configs_dir/'validation.json')['configs']['stable']
    cfg['obstacles'].update(distribution='random',density=1.,seed=1)
    result=validate_config(cfg); assert result['valid'] and result['warnings']
    cfg['obstacles']['protect_hot_region']=False
    assert not validate_config(cfg)['valid']
    cfg['obstacles'].update(density=.2,seed=-1)
    assert not validate_config(cfg)['valid']


def test_convergence_decreases_with_expected_order(configs_dir,load_json):
    from validation.convergence import smooth_mode_study
    from validation.scenarios import temporal_study
    bundle=load_json(configs_dir/'validation.json')['configs']
    # La prueba de caja anterior cubre las tres mallas; aquí modo suave y dt.
    configs=bundle['convergence'][:2]
    smooth=smooth_mode_study(configs)
    assert 1.8<smooth['observed_orders'][0]<2.2
    temporal=temporal_study(bundle['stable'])
    assert all(.95<p<1.1 for p in temporal['observed_orders'])

def test_maintain_hot_temperature_validation_and_energy_not_applicable():
    import copy
    from experimentation import get_default_config

    config = copy.deepcopy(get_default_config("baseline"))
    config["initial_conditions"]["maintain_hot_temperature"] = True
    result = validate_config(config)
    assert result["valid"] is True, result["errors"]
    warnings = " ".join(result["warnings"]).lower()
    assert "conservación de energía" in warnings
    assert "difusividad efectiva" in warnings
    assert "diseño experimental oficial" in warnings

    bad = copy.deepcopy(config)
    bad["initial_conditions"]["maintain_hot_temperature"] = "sí"
    result_bad = validate_config(bad)
    assert result_bad["valid"] is False
    assert any("maintain_hot_temperature" in e for e in result_bad["errors"])

    for invalid_size in ([0.0, 0.005, 0.005], [-0.001, 0.005, 0.005], [0.03, 0.005, 0.005]):
        invalid = copy.deepcopy(config)
        invalid["initial_conditions"]["hot_region_size"] = invalid_size
        assert validate_config(invalid)["valid"] is False

    a = np.full((3, 3, 3), 20.0)
    b = a.copy()
    b[1, 1, 1] = 21.0
    applicable = check_energy_conservation(a, b)
    assert applicable["passed"] is False
    assert applicable["applicable"] is True
    source_result = check_energy_conservation(
        a, b, maintain_hot_temperature=True
    )
    assert source_result["passed"] is None
    assert source_result["applicable"] is False
    assert "no aplicable" in source_result["message"].lower()


def test_validation_legacy_config_without_new_key_is_unchanged():
    import copy
    from experimentation import get_default_config

    config = copy.deepcopy(get_default_config("baseline"))
    assert "maintain_hot_temperature" not in config["initial_conditions"]
    result = validate_config(config)
    assert result["valid"] is True
    assert result["errors"] == []
    assert not any("fuente térmica" in w.lower() for w in result["warnings"])
