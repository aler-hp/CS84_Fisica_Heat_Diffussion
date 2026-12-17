"""Pruebas de visualizacion de experimentacion."""

from __future__ import annotations

import numpy as np
import pytest
from matplotlib.animation import FuncAnimation
from matplotlib.axes import Axes

from experimentation import animate_temperature, plot_temperature_slice


@pytest.fixture
def small_snapshot():
    temperatures = np.linspace(20.0, 80.0, 3 * 5 * 6).reshape(3, 5, 6)
    mask = np.zeros((3, 5, 6), dtype=bool)
    mask[1, 2, 3] = True
    return temperatures, mask


def test_plot_temperature_slice_returns_axes_with_colorbar(small_snapshot):
    temperatures, mask = small_snapshot
    ax = plot_temperature_slice(
        temperatures,
        mask=mask,
        axis=2,
        title="Corte de prueba",
    )
    try:
        assert isinstance(ax, Axes)
        assert ax.get_title() == "Corte de prueba"
        assert len(ax.images) == 1
        image = ax.images[0]
        assert np.ma.isMaskedArray(image.get_array())
        assert int(np.ma.getmaskarray(image.get_array()).sum()) == 1
        assert "Temperatura (°C)" in ax.figure.axes[-1].get_ylabel()
    finally:
        ax.figure.clf()
        import matplotlib.pyplot as plt

        plt.close(ax.figure)


@pytest.mark.parametrize("axis", [0, 1, 2])
def test_plot_temperature_slice_all_axes(small_snapshot, axis):
    temperatures, mask = small_snapshot
    ax = plot_temperature_slice(temperatures, mask=mask, axis=axis, index=0)
    try:
        assert isinstance(ax, Axes)
        assert len(ax.images) == 1
    finally:
        import matplotlib.pyplot as plt

        plt.close(ax.figure)


def test_plot_temperature_slice_reuses_axes(small_snapshot):
    temperatures, mask = small_snapshot
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots()
    try:
        returned = plot_temperature_slice(temperatures, mask=None, ax=ax)
        assert returned is ax
        assert len(ax.images) == 1
    finally:
        plt.close(fig)


def test_plot_temperature_slice_validates_inputs(small_snapshot):
    temperatures, mask = small_snapshot
    with pytest.raises(ValueError):
        plot_temperature_slice(temperatures[0])
    with pytest.raises(ValueError):
        plot_temperature_slice(temperatures, mask=mask[0])
    with pytest.raises(ValueError):
        plot_temperature_slice(temperatures, axis=3)
    with pytest.raises(ValueError):
        plot_temperature_slice(temperatures, axis=2, index=99)


def test_animate_temperature_returns_animation(small_snapshot):
    field, mask = small_snapshot
    snapshots = np.stack([field, field + 5.0, field + 10.0], axis=0)
    times = np.array([0.0, 0.5, 1.0])
    import matplotlib.pyplot as plt

    animation = animate_temperature(
        snapshots,
        times,
        mask=mask,
        axis=2,
        interval_ms=50,
    )
    try:
        assert isinstance(animation, FuncAnimation)
        assert animation._interval == 50
        image, text = animation._func(1)
        assert np.ma.isMaskedArray(image.get_array())
        assert "0.500" in text.get_text()
    finally:
        plt.close(animation._fig)


def test_animate_temperature_validates_inputs(small_snapshot):
    field, _ = small_snapshot
    snapshots = np.stack([field, field], axis=0)
    times = np.array([0.0, 1.0])
    with pytest.raises(ValueError):
        animate_temperature(field, times)
    with pytest.raises(ValueError):
        animate_temperature(snapshots, np.array([0.0]))
    with pytest.raises(ValueError):
        animate_temperature(snapshots, times, interval_ms=0)
    with pytest.raises(ValueError):
        animate_temperature(snapshots, times, axis=4)
    with pytest.raises(ValueError):
        animate_temperature(
            snapshots, times, mask=np.zeros((5, 6), dtype=bool)
        )
