"""Pruebas de metricas (I3) con resultados verificables manualmente.

En el repositorio base las funciones de metricas son plantillas pendientes de
I3. Por eso las pruebas de calculo estan marcadas con ``xfail(strict=True)``:
describen el resultado esperado y fallaran como XPASS cuando I3 las implemente,
momento en el que deben convertirse en pruebas normales.
"""

from __future__ import annotations

import numpy as np
import pytest

from metrics import (
    MetricsTracker,
    effective_diffusivity,
    homogenization_time,
    mean_squared_displacement,
    mean_temperature,
    mean_thermal_gradient,
    temperature_variance,
)


# ---------------------------------------------------------------------------
# Verificacion de los datos de prueba (no dependen de la implementacion de I3)
# ---------------------------------------------------------------------------


def test_metric_fixture_inputs_have_expected_structure(sample_fields):
    expected_shapes = {
        "metrics_uniform_field": (3, 3, 3),
        "metrics_uniform_mask": (3, 3, 3),
        "metrics_two_level_field": (3, 3, 3),
        "metrics_two_level_mask": (3, 3, 3),
        "metrics_obstacle_field": (3, 3, 3),
        "metrics_obstacle_mask": (3, 3, 3),
    }
    for key, shape in expected_shapes.items():
        assert key in sample_fields
        assert sample_fields[key].shape == shape
    assert sample_fields["metrics_uniform_field"].dtype == np.float64
    assert sample_fields["metrics_two_level_field"].dtype == np.float64
    assert sample_fields["metrics_obstacle_field"].dtype == np.float64
    for key in ("metrics_uniform_mask", "metrics_two_level_mask", "metrics_obstacle_mask"):
        assert sample_fields[key].dtype == np.bool_
    # El campo con obstaculos contiene valores basura en celdas bloqueadas.
    obstacle_mask = sample_fields["metrics_obstacle_mask"]
    obstacle_field = sample_fields["metrics_obstacle_field"]
    assert obstacle_mask.sum() == 2
    assert np.all(obstacle_field[obstacle_mask] == 1.0e6)


def test_metric_interfaces_are_exposed():
    for function in (
        mean_temperature,
        temperature_variance,
        mean_thermal_gradient,
        mean_squared_displacement,
        homogenization_time,
        effective_diffusivity,
    ):
        assert callable(function)
    assert hasattr(MetricsTracker, "from_config")
    assert hasattr(MetricsTracker, "update")
    assert hasattr(MetricsTracker, "get_history")
    assert hasattr(MetricsTracker, "get_summary")
    assert hasattr(MetricsTracker, "reset")


# ---------------------------------------------------------------------------
# Resultados esperados (manual) -> xfail estricto mientras I3 no implemente
# ---------------------------------------------------------------------------


@pytest.mark.xfail(strict=True, raises=NotImplementedError, reason="I3 pendiente: mean_temperature")
def test_uniform_field_mean_variance_gradient_are_zero(sample_fields):
    T = sample_fields["metrics_uniform_field"]
    mask = sample_fields["metrics_uniform_mask"]
    assert mean_temperature(T, mask) == pytest.approx(20.0)
    assert temperature_variance(T, mask) == pytest.approx(0.0)
    assert mean_thermal_gradient(T, mask, 0.001) == pytest.approx(0.0)


@pytest.mark.xfail(strict=True, raises=NotImplementedError, reason="I3 pendiente: temperature_variance")
def test_two_level_field_expected_values(sample_fields):
    T = sample_fields["metrics_two_level_field"]
    mask = sample_fields["metrics_two_level_mask"]
    assert mean_temperature(T, mask) == pytest.approx(40.0)
    assert temperature_variance(T, mask) == pytest.approx(800.0)
    assert mean_thermal_gradient(T, mask, 0.001) == pytest.approx(10000.0)


@pytest.mark.xfail(strict=True, raises=NotImplementedError, reason="I3 pendiente: metricas ignoran celdas bloqueadas")
def test_obstacle_values_do_not_affect_metrics(sample_fields):
    T = sample_fields["metrics_obstacle_field"]
    mask = sample_fields["metrics_obstacle_mask"]
    # 17 celdas libres a 20 C y 8 a 80 C: media 39.2, varianza 783.36 K^2.
    # 48 pares libres, 8 con salto de 60 K: gradiente medio 10000 K/m.
    assert mean_temperature(T, mask) == pytest.approx(39.2)
    assert temperature_variance(T, mask) == pytest.approx(783.36)
    assert mean_thermal_gradient(T, mask, 0.001) == pytest.approx(10000.0)


@pytest.mark.xfail(strict=True, raises=NotImplementedError, reason="I3 pendiente: mean_squared_displacement")
def test_mean_squared_displacement_symmetric_center(sample_fields):
    T = sample_fields["metrics_two_level_field"]
    mask = sample_fields["metrics_two_level_mask"]
    # Centro del dominio 3x3x3 con dx=0.001: (0.0015, 0.0015, 0.0015).
    value = mean_squared_displacement(
        T, mask, 0.001, 20.0, (0.0015, 0.0015, 0.0015)
    )
    assert value > 0.0


@pytest.mark.xfail(strict=True, raises=NotImplementedError, reason="I3 pendiente: homogenization_time")
def test_homogenization_time_reached_and_not_reached(sample_fields):
    times = sample_fields["homogenization_series_times"]
    variances = sample_fields["homogenization_series_variances"]
    threshold = float(sample_fields["homogenization_series_threshold"])
    expected_time = float(sample_fields["homogenization_series_expected_time"])
    assert homogenization_time(times, variances, threshold) == pytest.approx(expected_time)

    never = homogenization_time(
        sample_fields["non_homogenization_series_times"],
        sample_fields["non_homogenization_series_variances"],
        float(sample_fields["non_homogenization_series_threshold"]),
    )
    assert never is None


@pytest.mark.xfail(strict=True, raises=NotImplementedError, reason="I3 pendiente: effective_diffusivity")
def test_effective_diffusivity_synthetic_known_slope(sample_fields):
    result = effective_diffusivity(
        sample_fields["synthetic_moment_times"],
        sample_fields["synthetic_moment_values"],
        tuple(sample_fields["synthetic_moment_fit_window"]),
    )
    assert result is not None
    assert result["effective_diffusivity"] == pytest.approx(
        float(sample_fields["synthetic_moment_expected_diffusivity"])
    )
    assert result["r2"] == pytest.approx(float(sample_fields["synthetic_moment_expected_r2"]))
    assert result["slope"] == pytest.approx(0.0012)


@pytest.mark.xfail(strict=True, raises=NotImplementedError, reason="I3 pendiente: effective_diffusivity sin ventana")
def test_effective_diffusivity_returns_none_without_valid_window(sample_fields):
    result = effective_diffusivity(
        sample_fields["synthetic_moment_times"],
        sample_fields["synthetic_moment_values"],
        None,
    )
    assert result is None


@pytest.mark.xfail(strict=True, raises=NotImplementedError, reason="I3 pendiente: MetricsTracker")
def test_metrics_tracker_pending_i3(sample_fields):
    config = {
        "run_id": "toy",
        "domain": {"grid_shape": [3, 3, 3], "domain_size": [0.003, 0.003, 0.003]},
        "simulation": {"dt": 0.001},
        "evaluation": {
            "homogenization_threshold": 1.0,
            "effective_diffusivity_fit_window": None,
        },
        "initial_conditions": {
            "ambient_temperature": 20.0,
            "hot_temperature": 80.0,
            "hot_region_size": [0.001, 0.001, 0.001],
        },
    }
    T = sample_fields["metrics_two_level_field"]
    mask = sample_fields["metrics_two_level_mask"]
    tracker = MetricsTracker.from_config(config, mask)
    tracker.update(T, 0.0)
    history = tracker.get_history()
    assert len(history) == 1
    assert history[0]["run_id"] == "toy"
    assert set(history[0]) >= {
        "run_id",
        "iteration",
        "time",
        "temperature_mean",
        "temperature_min",
        "temperature_max",
        "temperature_variance",
        "thermal_gradient",
        "mean_squared_displacement",
    }
    summary = tracker.get_summary()
    assert summary["initial_variance"] == pytest.approx(800.0)
    tracker.reset()
    assert tracker.get_history() == []
