"""Pruebas del visor tridimensional PyVista/PyVistaQt (I4 V0.6).

Las pruebas de widget/visor usan Qt en modo ``offscreen`` y se omiten si
PyVista o PyVistaQt no estan instalados. Las comprobaciones de orientacion,
actualizacion incremental, escala fija y no acumulacion se realizan sobre las
mallas y actores reales del visor.
"""

from __future__ import annotations

import os
import subprocess
import sys

import numpy as np
import pytest

from experimentation import (
    SimulationSession,
    get_default_config,
    set_resolution,
)


def _short_config(
    shape: tuple[int, int, int] = (5, 6, 7),
    *,
    distribution: str = "none",
    density: float = 0.0,
    seed: int | None = None,
) -> dict:
    config = set_resolution(get_default_config("baseline"), *shape, dx=0.001)
    config["run_id"] = "viz_short"
    config["experiment_id"] = "viz_test"
    config["simulation"]["max_time"] = 0.002
    config["obstacles"] = {
        "distribution": distribution,
        "density": density,
        "seed": seed,
        "protect_hot_region": True,
    }
    return config


def _session_data(
    shape: tuple[int, int, int] = (6, 7, 8),
    distribution: str = "none",
    density: float = 0.0,
    seed: int | None = None,
) -> tuple[np.ndarray, np.ndarray, float]:
    config = _short_config(
        shape, distribution=distribution, density=density, seed=seed
    )
    session = SimulationSession(config)
    return session.get_temperature(), session.get_obstacles(), 0.001


def _unique_temperature(shape: tuple[int, int, int]) -> np.ndarray:
    nx, ny, nz = shape
    i = np.arange(nx)[:, None, None]
    j = np.arange(ny)[None, :, None]
    k = np.arange(nz)[None, None, :]
    return (20.0 + i + 10.0 * j + 1000.0 * k).astype(np.float64)


def _asymmetric_mask(shape: tuple[int, int, int]) -> np.ndarray:
    nx, ny, nz = shape
    mask = np.zeros(shape, dtype=bool)
    mask[0, 0, 1] = True
    mask[nx - 1, 1, 0] = True
    mask[1, ny - 1, nz - 2] = True
    mask[min(1, nx - 1), min(1, ny - 1), 0] = True
    return mask


@pytest.fixture(scope="session")
def gui_env():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    os.environ.setdefault("PYVISTA_OFF_SCREEN", "true")
    pytest.importorskip("PySide6")
    pv = pytest.importorskip("pyvista")
    pytest.importorskip("pyvistaqt")
    pv.OFF_SCREEN = True
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    yield app


@pytest.fixture(scope="session")
def viz(gui_env):
    import gui.visualization as visualization

    return visualization


@pytest.fixture
def make_viewer(viz, gui_env):
    created = []

    def factory(class_name: str = "ThermalVisualizationWidget"):
        widget = getattr(viz, class_name)()
        widget.resize(720, 540)
        widget.show()
        gui_env.processEvents()
        created.append(widget)
        return widget

    yield factory
    for widget in created:
        if widget.isVisible():
            widget.close()
        widget.deleteLater()
    gui_env.processEvents()


@pytest.fixture
def make_window(gui_env):
    created = []

    def factory(**kwargs):
        from gui.window import MainWindow

        window = MainWindow(**kwargs)
        window.resize(1100, 760)
        window.show()
        gui_env.processEvents()
        created.append(window)
        return window

    yield factory
    for window in created:
        if window.isVisible():
            window.close()
        window.deleteLater()
    gui_env.processEvents()


def _cell_center_map(mesh) -> dict[tuple[float, float, float], float]:
    centers = mesh.cell_centers().points
    values = np.asarray(mesh.cell_data["temperature"], dtype=float)
    return {
        tuple(np.round(center, 5)): float(value)
        for center, value in zip(centers, values)
    }


def _free_values_fortran(temperature: np.ndarray, mask: np.ndarray) -> np.ndarray:
    free_ids = np.flatnonzero(~mask.ravel(order="F"))
    return temperature.ravel(order="F")[free_ids]


# ---------------------------------------------------------------------------
# Orientacion, geometria y celdas
# ---------------------------------------------------------------------------


def test_matrix_indices_match_pyvista_geometry_for_asymmetric_domain(
    make_viewer, gui_env
):
    viewer = make_viewer()
    shape = (4, 3, 5)
    dx = 0.2
    temperature = _unique_temperature(shape)
    mask = _asymmetric_mask(shape)

    viewer.initialize_field(temperature, mask, dx)
    gui_env.processEvents()

    expected_free = {}
    expected_obstacles = set()
    for i in range(shape[0]):
        for j in range(shape[1]):
            for k in range(shape[2]):
                center = tuple(
                    np.round(
                        ((i + 0.5) * dx, (j + 0.5) * dx, (k + 0.5) * dx), 5
                    )
                )
                if mask[i, j, k]:
                    expected_obstacles.add(center)
                else:
                    expected_free[center] = float(temperature[i, j, k])

    actual_free = _cell_center_map(viewer.field_mesh)
    assert set(actual_free) == set(expected_free)
    for center, value in expected_free.items():
        assert actual_free[center] == pytest.approx(value)

    obstacle_centers = viewer.obstacle_mesh.cell_centers().points
    actual_obstacles = {
        tuple(np.round(center, 5)) for center in obstacle_centers
    }
    assert actual_obstacles == expected_obstacles
    assert "temperature" not in viewer.obstacle_mesh.cell_data
    assert viewer.field_mesh.n_cells == int((~mask).sum())
    assert viewer.obstacle_mesh.n_cells == int(mask.sum())


def test_rectangular_domain_dimensions_and_bounds(make_viewer, gui_env):
    viewer = make_viewer()
    shape = (3, 7, 5)
    dx = 0.5
    temperature = _unique_temperature(shape)
    mask = np.zeros(shape, dtype=bool)
    mask[1, 2, 3] = True

    viewer.initialize_field(temperature, mask, dx)
    gui_env.processEvents()

    assert viewer.shape == shape
    assert viewer.dx == pytest.approx(dx)
    free_bounds = viewer.field_mesh.bounds
    assert free_bounds == pytest.approx(
        (0.0, shape[0] * dx, 0.0, shape[1] * dx, 0.0, shape[2] * dx),
        abs=1e-8,
    )
    assert viewer.slice_dimension_for("XY") == shape[2]
    assert viewer.slice_dimension_for("XZ") == shape[1]
    assert viewer.slice_dimension_for("YZ") == shape[0]


def test_baseline_without_obstacles_renders_initial_hot_region(
    make_viewer, gui_env
):
    viewer = make_viewer()
    temperature, mask, dx = _session_data((6, 7, 8), "none")
    assert not mask.any()

    viewer.initialize_field(temperature, mask, dx)
    gui_env.processEvents()

    assert viewer.is_initialized is True
    assert viewer.field_mesh.n_cells == 6 * 7 * 8
    assert viewer.obstacle_mesh is None
    assert viewer.obstacle_actor is None
    assert viewer.temperature_range == pytest.approx((20.0, 80.0))
    values = np.asarray(viewer.field_mesh.cell_data["temperature"])
    assert values.min() == pytest.approx(20.0)
    assert values.max() == pytest.approx(80.0)
    # Region caliente central 0.005 m con dx=0.001 m en (6,7,8): 5x5x5 celdas.
    assert int(np.isclose(values, 80.0).sum()) == 125
    assert viewer.scalar_bar_actor is not None
    lookup_table = viewer.scalar_bar_actor.GetLookupTable()
    assert lookup_table.GetRange() == pytest.approx((20.0, 80.0))
    actors = list(viewer.plotter.renderer.actors.keys())
    assert "temperature_field" in actors
    assert any("CubeAxes" in str(name) for name in actors)
    assert viewer.plotter.renderer.axes_widget is not None


@pytest.mark.parametrize("distribution", ["random", "ordered", "grouped"])
def test_obstacle_distributions_render_with_independent_representation(
    make_viewer, gui_env, distribution
):
    viewer = make_viewer()
    seed = None if distribution == "ordered" else 42
    temperature, mask, dx = _session_data(
        (6, 7, 8), distribution, density=0.20, seed=seed
    )
    assert mask.any()

    viewer.initialize_field(temperature, mask, dx)
    gui_env.processEvents()

    assert viewer.field_mesh.n_cells == int((~mask).sum())
    assert viewer.obstacle_mesh.n_cells == int(mask.sum())
    assert viewer.obstacle_actor is not None
    assert "obstacle_cells" in viewer.plotter.renderer.actors
    assert "temperature" not in viewer.obstacle_mesh.cell_data
    obstacle_input = viewer.obstacle_actor.mapper.GetInput()
    assert not obstacle_input.GetCellData().HasArray("temperature")

    free_values = np.sort(np.asarray(viewer.field_mesh.cell_data["temperature"]))
    expected_values = np.sort(temperature[~mask])
    np.testing.assert_allclose(free_values, expected_values)
    # La escala termica usa solo celdas libres; los obstaculos no son fisicos.
    assert viewer.temperature_range == pytest.approx(
        (float(temperature[~mask].min()), float(temperature[~mask].max()))
    )


# ---------------------------------------------------------------------------
# Opacidad, visibilidad y cortes
# ---------------------------------------------------------------------------


def test_opacity_and_obstacle_visibility_controls(make_viewer, gui_env, viz):
    viewer = make_viewer()
    shape = (4, 5, 6)
    temperature = _unique_temperature(shape)
    mask = _asymmetric_mask(shape)
    viewer.initialize_field(temperature, mask, 0.1)
    gui_env.processEvents()

    viewer.set_opacity(0.35)
    assert viewer.opacity == pytest.approx(0.35)
    assert viewer.field_actor.GetProperty().GetOpacity() == pytest.approx(0.35)
    assert viewer.obstacle_actor.GetProperty().GetOpacity() == pytest.approx(
        viz.DEFAULT_OBSTACLE_OPACITY
    )

    viewer.set_obstacles_visible(False)
    assert viewer.obstacles_visible is False
    assert viewer.obstacle_actor.GetVisibility() == 0
    assert viewer.field_actor.GetVisibility() == 1
    viewer.set_obstacles_visible(True)
    assert viewer.obstacle_actor.GetVisibility() == 1

    # El cambio de opacidad/visibilidad no altera los datos termicos.
    np.testing.assert_array_equal(
        np.asarray(viewer.field_mesh.cell_data["temperature"]),
        _free_values_fortran(temperature, mask),
    )
    assert viewer.temperature_range == pytest.approx(
        (float(temperature[~mask].min()), float(temperature[~mask].max()))
    )

    viewer.set_slice("XY", 1)
    assert viewer.slice_field_actor is not None
    assert viewer.slice_field_actor.GetProperty().GetOpacity() == pytest.approx(
        0.35
    )
    viewer.set_obstacles_visible(False)
    if viewer.slice_obstacle_actor is not None:
        assert viewer.slice_obstacle_actor.GetVisibility() == 0
    assert viewer.field_actor.GetVisibility() == 0
    assert viewer.obstacle_actor.GetVisibility() == 0

    viewer.show_full_domain()
    assert viewer.field_actor.GetVisibility() == 1
    assert viewer.obstacle_actor.GetVisibility() == 0
    assert viewer.slice_field_actor.GetVisibility() == 0

    with pytest.raises(ValueError):
        viewer.set_opacity(-0.1)
    with pytest.raises(ValueError):
        viewer.set_opacity(1.5)
    with pytest.raises(ValueError):
        viewer.set_opacity(True)  # type: ignore[arg-type]


def test_slices_xy_xz_yz_match_plane_cells_and_controls_bounds(
    make_viewer, gui_env
):
    panel = make_viewer("VisualizationPanel")
    viewer = panel.viewer
    shape = (4, 5, 6)
    dx = 0.1
    temperature = _unique_temperature(shape)
    mask = _asymmetric_mask(shape)
    panel.initialize_field(temperature, mask, dx)
    gui_env.processEvents()

    controls = panel.controls
    expected_dimensions = {"XY": shape[2], "XZ": shape[1], "YZ": shape[0]}
    full_mesh = viewer.field_mesh

    for axis, dimension in expected_dimensions.items():
        index = dimension // 2
        panel.set_slice(axis, index)
        gui_env.processEvents()
        assert viewer.mode == "slice"
        assert viewer.slice_axis == axis
        assert viewer.slice_index == index
        assert viewer.field_mesh is full_mesh
        assert viewer.field_actor.GetVisibility() == 0
        assert viewer.obstacle_actor.GetVisibility() == 0
        assert controls.slice_axis == axis
        assert controls.slice_slider.maximum() == dimension - 1
        assert controls.slice_slider.isEnabled() is True
        assert controls.slice_slider.value() == index

        # Verificar celdas del plano y sus temperaturas.
        expected = {}
        for i in range(shape[0]):
            for j in range(shape[1]):
                for k in range(shape[2]):
                    in_plane = (
                        (axis == "XY" and k == index)
                        or (axis == "XZ" and j == index)
                        or (axis == "YZ" and i == index)
                    )
                    if in_plane and not mask[i, j, k]:
                        center = tuple(
                            np.round(
                                (
                                    (i + 0.5) * dx,
                                    (j + 0.5) * dx,
                                    (k + 0.5) * dx,
                                ),
                                5,
                            )
                        )
                        expected[center] = float(temperature[i, j, k])
        actual = _cell_center_map(viewer.slice_field_mesh)
        assert set(actual) == set(expected)
        for center, value in expected.items():
            assert actual[center] == pytest.approx(value)
        expected_obstacles = int(
            sum(
                1
                for i in range(shape[0])
                for j in range(shape[1])
                for k in range(shape[2])
                if mask[i, j, k]
                and (
                    (axis == "XY" and k == index)
                    or (axis == "XZ" and j == index)
                    or (axis == "YZ" and i == index)
                )
            )
        )
        if expected_obstacles:
            assert viewer.slice_obstacle_mesh is not None
            assert viewer.slice_obstacle_mesh.n_cells == expected_obstacles
        else:
            assert viewer.slice_obstacle_mesh is None

    # Slider del panel controla la posicion del corte sin cambiar de eje.
    axis = "XY"
    controls.view_combo.setCurrentIndex(controls.view_combo.findData(axis))
    gui_env.processEvents()
    assert viewer.slice_axis == axis
    assert controls.slice_slider.maximum() == shape[2] - 1
    controls.slice_slider.setValue(0)
    gui_env.processEvents()
    assert viewer.slice_index == 0
    assert "0 /" in controls.slice_label.text()

    # Volver a vista 3D actualiza visibilidad y deshabilita el slider.
    controls.view_combo.setCurrentIndex(controls.view_combo.findData("full"))
    gui_env.processEvents()
    assert viewer.mode == "full"
    assert viewer.field_actor.GetVisibility() == 1
    assert viewer.obstacle_actor.GetVisibility() == 1
    assert controls.slice_slider.isEnabled() is False
    assert controls.slice_slider.maximum() == 0

    with pytest.raises(ValueError):
        viewer.set_slice("AB", 0)
    with pytest.raises(ValueError):
        viewer.set_slice("XY", shape[2])
    with pytest.raises(ValueError):
        viewer.set_slice("XY", -1)
    with pytest.raises(ValueError):
        viewer.set_slice("XY", True)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# Actualizacion incremental, escala fija y limpieza
# ---------------------------------------------------------------------------


def test_update_temperature_preserves_scale_geometry_and_camera(
    make_viewer, gui_env
):
    viewer = make_viewer()
    shape = (4, 5, 6)
    temperature = _unique_temperature(shape)
    mask = _asymmetric_mask(shape)
    viewer.initialize_field(temperature, mask, 0.1)
    gui_env.processEvents()

    field_mesh = viewer.field_mesh
    field_actor = viewer.field_actor
    obstacle_mesh = viewer.obstacle_mesh
    obstacle_actor = viewer.obstacle_actor
    scalar_bar = viewer.scalar_bar_actor
    geometry_revision = viewer.geometry_revision
    actors_before = set(viewer.plotter.renderer.actors.keys())
    camera = viewer.plotter.camera
    camera_before = _camera_state(camera)
    range_before = viewer.temperature_range
    assert range_before is not None

    new_temperature = temperature + 150.0
    new_temperature[mask] = -9999.0  # los obstaculos no son temperatura fisica
    input_before = new_temperature.copy()
    viewer.update_temperature(new_temperature)
    gui_env.processEvents()

    assert viewer.field_mesh is field_mesh
    assert viewer.field_actor is field_actor
    assert viewer.obstacle_mesh is obstacle_mesh
    assert viewer.obstacle_actor is obstacle_actor
    assert viewer.scalar_bar_actor is scalar_bar
    assert viewer.geometry_revision == geometry_revision
    assert viewers_actor_keys(viewer) == actors_before
    assert viewer.temperature_range == range_before
    assert viewer.field_actor.mapper.scalar_range == pytest.approx(range_before)
    assert scalar_bar.GetLookupTable().GetRange() == pytest.approx(range_before)
    camera_after = _camera_state(camera)
    np.testing.assert_allclose(camera_after, camera_before)

    rendered = viewer.field_actor.mapper.GetInput()
    rendered_values = np.asarray(rendered.GetCellData().GetScalars())
    expected = _free_values_fortran(temperature + 150.0, mask)
    if rendered is viewer.volume_mesh:
        # La malla de volumen replica la temperatura en las 6 caras de cada celda.
        np.testing.assert_allclose(rendered_values, np.repeat(expected, 6))
    else:
        np.testing.assert_allclose(rendered_values, expected)
    np.testing.assert_allclose(
        np.asarray(viewer.field_mesh.cell_data["temperature"]), expected
    )
    # Las entradas originales no se mutan.
    np.testing.assert_array_equal(new_temperature, input_before)
    new_temperature[~mask] = -5.0
    assert not np.allclose(
        viewer.current_temperature[~mask],
        -5.0,
    )
    assert viewer.temperature_update_count == 1

    # Actualizacion en modo corte reutiliza tambien su malla y actor.
    viewer.set_slice("XZ", 2)
    gui_env.processEvents()
    slice_mesh = viewer.slice_field_mesh
    slice_actor = viewer.slice_field_actor
    slice_geometry_revision = viewer.geometry_revision
    camera = viewer.plotter.camera
    slice_camera_before = _camera_state(camera)
    updated_again = temperature + 250.0
    viewer.update_temperature(updated_again)
    gui_env.processEvents()
    assert viewer.slice_field_mesh is slice_mesh
    assert viewer.slice_field_actor is slice_actor
    assert viewer.geometry_revision == slice_geometry_revision
    assert viewer.temperature_range == range_before
    assert viewer.slice_field_actor.mapper.scalar_range == pytest.approx(
        range_before
    )
    expected_slice = _free_values_fortran(
        temperature[:, 2, :] + 250.0, mask[:, 2, :]
    )
    np.testing.assert_allclose(
        np.asarray(viewer.slice_field_mesh.cell_data["temperature"]).ravel(),
        expected_slice,
    )
    slice_camera_after = _camera_state(camera)
    np.testing.assert_allclose(slice_camera_after, slice_camera_before)
    assert viewer.temperature_update_count == 2

    with pytest.raises(ValueError):
        viewer.update_temperature(np.zeros((2, 2, 2)))
    bad = updated_again.copy()
    bad[~mask] = np.nan
    with pytest.raises(ValueError):
        viewer.update_temperature(bad)


def test_camera_controls_rotate_zoom_and_reset(make_viewer, gui_env):
    panel = make_viewer("VisualizationPanel")
    viewer = panel.viewer
    controls = panel.controls
    temperature = _unique_temperature((4, 5, 6))
    mask = np.zeros((4, 5, 6), dtype=bool)
    panel.initialize_field(temperature, mask, 0.1)
    gui_env.processEvents()

    camera = viewer.plotter.camera
    initial = _camera_state(camera)
    initial_position = tuple(camera.position)
    initial_angle = float(camera.view_angle)

    controls.rotate_right_button.click()
    gui_env.processEvents()
    rotated_position = tuple(camera.position)
    assert not np.allclose(rotated_position, initial_position)
    np.testing.assert_allclose(camera.focal_point, initial[3:6])

    controls.zoom_in_button.click()
    gui_env.processEvents()
    assert float(camera.view_angle) < initial_angle
    zoomed_angle = float(camera.view_angle)
    controls.zoom_out_button.click()
    gui_env.processEvents()
    assert float(camera.view_angle) > zoomed_angle

    controls.reset_camera_button.click()
    gui_env.processEvents()
    np.testing.assert_allclose(_camera_state(camera), initial, atol=1e-6)

    # También en modo corte se puede rotar/zoom y restablecer la vista.
    panel.set_slice("XY", 2)
    gui_env.processEvents()
    slice_initial = _camera_state(camera)
    viewer.rotate_camera(15.0)
    viewer.zoom_camera(1.2)
    assert not np.allclose(_camera_state(camera), slice_initial)
    viewer.reset_camera()
    np.testing.assert_allclose(_camera_state(camera), slice_initial, atol=1e-6)


def viewers_actor_keys(viewer) -> set[str]:
    return set(viewer.plotter.renderer.actors.keys())


def _camera_state(camera) -> np.ndarray:
    return np.asarray(
        [
            *camera.position,
            *camera.focal_point,
            *camera.up,
            float(camera.view_angle),
        ],
        dtype=float,
    )


def test_repeated_initialization_and_clear_do_not_accumulate_actors(
    make_viewer, gui_env
):
    viewer = make_viewer()
    shapes = [(4, 5, 6), (3, 6, 4), (5, 4, 3)]
    for index, shape in enumerate(shapes):
        temperature = _unique_temperature(shape)
        mask = _asymmetric_mask(shape)
        viewer.initialize_field(temperature, mask, 0.1)
        gui_env.processEvents()

        assert viewer.shape == shape
        assert viewer.mode == "full"
        assert viewer.field_mesh.n_cells == int((~mask).sum())
        assert len(list(viewer.plotter.scalar_bars.keys())) == 1
        actors = list(viewer.plotter.renderer.actors.keys())
        assert actors.count("temperature_field") == 1
        if mask.any():
            assert actors.count("obstacle_cells") == 1
        assert "temperature_slice_field" not in actors
        assert "obstacle_slice_cells" not in actors
        assert sum("CubeAxes" in str(name) for name in actors) <= 1
        assert len(actors) <= 5
        expected_mesh = (
            viewer.volume_mesh
            if viewer.display_mode in ("transparent", "thermal")
            and viewer.volume_mesh is not None
            else viewer.field_mesh
        )
        assert viewer.field_actor.mapper.GetInput() is expected_mesh
        assert viewer.field_actor.mapper.scalar_range == pytest.approx(
            viewer.temperature_range
        )
        if index == 0:
            viewer.set_slice("XY", 1)

    viewer.clear()
    gui_env.processEvents()
    assert viewer.is_initialized is False
    assert viewer.field_mesh is None
    assert viewer.obstacle_mesh is None
    assert viewer.slice_field_mesh is None
    assert viewer.field_actor is None
    assert len(viewer.plotter.renderer.actors) == 0
    assert len(list(viewer.plotter.scalar_bars.keys())) == 0

    # Las preferencias visuales se conservan tras clear.
    viewer.set_opacity(0.4)
    viewer.set_obstacles_visible(False)
    temperature, mask, dx = _session_data((6, 6, 6), "none")
    viewer.initialize_field(temperature, mask, dx)
    assert viewer.opacity == pytest.approx(0.4)
    assert viewer.obstacles_visible is False
    assert viewer.field_actor.GetProperty().GetOpacity() == pytest.approx(0.4)
    assert viewer.temperature_range == pytest.approx((20.0, 80.0))


def test_adaptive_edges_threshold_and_timing_attributes(
    make_viewer, gui_env, monkeypatch
):
    viz = pytest.importorskip("gui.visualization")
    viewer = make_viewer()
    temperature = _unique_temperature((4, 4, 4))
    mask = np.zeros((4, 4, 4), dtype=bool)
    viewer.initialize_field(temperature, mask, 0.1)
    assert viewer.edges_enabled is True
    assert viewer.scene_initialization_time_ms is not None
    assert viewer.scene_initialization_time_ms >= 0.0
    viewer.update_temperature(temperature + 1.0)
    assert viewer.last_update_time_ms is not None
    assert viewer.last_update_time_ms >= 0.0

    monkeypatch.setattr(viz, "EDGE_CELL_LIMIT", 5)
    viewer.initialize_field(temperature, mask, 0.1)
    assert viewer.edges_enabled is False
    assert viewer.field_actor.prop.show_edges is False
    assert viewer.scene_initialization_time_ms is not None


def test_inputs_are_not_mutated_and_input_validation(make_viewer, gui_env):
    viewer = make_viewer()
    shape = (3, 4, 5)
    temperature = _unique_temperature(shape)
    mask = _asymmetric_mask(shape)
    temperature_before = temperature.copy()
    mask_before = mask.copy()

    viewer.initialize_field(temperature, mask, 0.25)
    np.testing.assert_array_equal(temperature, temperature_before)
    np.testing.assert_array_equal(mask, mask_before)
    stored_temperature = viewer.current_temperature
    stored_mask = viewer.current_mask
    assert stored_temperature is not temperature
    assert stored_mask is not mask
    temperature[:] = -1.0
    mask[:] = False
    np.testing.assert_array_equal(viewer.current_temperature, stored_temperature)
    np.testing.assert_array_equal(viewer.current_mask, stored_mask)

    with pytest.raises(RuntimeError):
        make_viewer().update_temperature(temperature)
    with pytest.raises(RuntimeError):
        make_viewer().set_slice("XY", 0)
    with pytest.raises(ValueError):
        viewer.initialize_field(
            np.zeros((2, 2, 2)), np.zeros((3, 3, 3), dtype=bool), 0.1
        )
    all_blocked = np.ones(shape, dtype=bool)
    with pytest.raises(ValueError):
        viewer.initialize_field(temperature_before, all_blocked, 0.1)
    with pytest.raises(ValueError):
        viewer.initialize_field(temperature_before, mask_before, 0.0)
    with pytest.raises(ValueError):
        viewer.initialize_field(temperature_before, mask_before, True)  # type: ignore[arg-type]
    non_finite = temperature_before.copy()
    non_finite[~mask_before] = np.nan
    with pytest.raises(ValueError):
        viewer.initialize_field(non_finite, mask_before, 0.1)


# ---------------------------------------------------------------------------
# Integracion con la ventana V0.5/V0.6
# ---------------------------------------------------------------------------


def test_window_prepares_visualization_marks_outdated_and_controls_do_not_invalidate(
    make_window, gui_env
):
    from gui.controller import GuiController

    controller = GuiController(config=_short_config((5, 6, 7)))
    window = make_window(controller=controller)
    assert window.visualization_panel is not None
    panel = window.visualization_panel
    viewer = panel.viewer
    controls = panel.controls
    assert viewer.is_initialized is False
    assert controls.view_combo.isEnabled() is False

    prepared = window.prepare_simulation()
    gui_env.processEvents()
    assert prepared["ok"] is True
    assert viewer.is_initialized is True
    assert viewer.shape == (5, 6, 7)
    assert viewer.dx == pytest.approx(0.001)
    np.testing.assert_array_equal(
        viewer.current_mask, controller.get_obstacle_mask()
    )
    np.testing.assert_allclose(
        viewer.current_temperature,
        controller.get_initial_temperature(),
    )
    assert viewer.temperature_range == pytest.approx((20.0, 80.0))
    assert viewer.obstacle_actor is None
    assert panel.is_outdated is False
    assert controls.view_combo.isEnabled() is True
    assert "Visualización 3D actualizada" in window.messages_view.toPlainText()

    # Los controles visuales no invalidan sesión ni modifican configuracion.
    session_before = controller.session
    config_before = controller.config
    revision_before = controller.revision
    controls.opacity_slider.setValue(50)
    gui_env.processEvents()
    assert viewer.opacity == pytest.approx(0.5)
    controls.obstacles_checkbox.setChecked(False)
    gui_env.processEvents()
    assert viewer.obstacles_visible is False
    controls.view_combo.setCurrentIndex(controls.view_combo.findData("XY"))
    gui_env.processEvents()
    assert viewer.mode == "slice"
    assert controls.slice_slider.maximum() == 6
    controls.slice_slider.setValue(2)
    gui_env.processEvents()
    assert viewer.slice_index == 2
    controls.view_combo.setCurrentIndex(controls.view_combo.findData("full"))
    gui_env.processEvents()
    assert viewer.mode == "full"
    assert controller.session is session_before
    assert controller.config == config_before
    assert controller.revision == revision_before

    # Modificar configuracion invalida sesion y marca la escena desactualizada.
    window.config_panel.max_time_spin.setValue(0.003)
    gui_env.processEvents()
    assert controller.session is None
    assert viewer.is_initialized is True  # se conserva la escena anterior
    assert panel.is_outdated is True
    assert panel.outdated_label.isHidden() is False
    assert "desactualizada" in panel.outdated_label.text().lower()

    # Nueva preparacion actualiza la escena sin acumular actores y quita aviso.
    actor_count_before = len(viewer.plotter.renderer.actors)
    prepared = window.prepare_simulation()
    gui_env.processEvents()
    assert prepared["ok"] is True
    assert panel.is_outdated is False
    assert panel.outdated_label.isHidden() is True
    assert viewer.is_initialized is True
    assert len(list(viewer.plotter.scalar_bars.keys())) == 1
    assert len(viewer.plotter.renderer.actors) <= actor_count_before
    assert list(viewer.plotter.renderer.actors.keys()).count(
        "temperature_field"
    ) == 1

    # Preparar con obstaculos crea su representacion independiente.
    controller.set_distribution("random")
    controller.set_density(0.20)
    controller.set_seed(42)
    prepared = window.prepare_simulation()
    gui_env.processEvents()
    assert prepared["ok"] is True
    assert viewer.obstacle_actor is not None
    assert viewer.obstacle_mesh.n_cells > 0
    assert len(list(viewer.plotter.scalar_bars.keys())) == 1


def test_terminal_imports_do_not_load_graphics_libraries(root):
    completed = subprocess.run(
        [
            sys.executable,
            "-c",
            (
                "import sys; sys.path.insert(0, 'src'); "
                "import experimentation; import gui; "
                "assert 'PySide6' not in sys.modules; "
                "assert 'pyvista' not in sys.modules; "
                "assert 'pyvistaqt' not in sys.modules"
            ),
        ],
        cwd=str(root),
        capture_output=True,
        text=True,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr

def test_thermal_opacity_modes_volume_cells_and_obstacle_independence(
    make_viewer, gui_env
):
    viz = pytest.importorskip("gui.visualization")
    viewer = make_viewer()
    shape = (6, 7, 8)
    values = np.linspace(20.0, 80.0, int(np.prod(shape))).reshape(shape)
    mask = _asymmetric_mask(shape)
    viewer.initialize_field(values, mask, 0.1)
    gui_env.processEvents()

    assert viewer.display_mode == "thermal"
    assert viewer.volume_mesh is not None
    free_count = int((~mask).sum())
    assert viewer.volume_mesh.n_cells == free_count * 6
    assert viewer.field_actor.mapper.GetInput() is viewer.volume_mesh
    volume_values = np.asarray(viewer.volume_mesh.cell_data["temperature"])
    assert volume_values.shape[0] == free_count * 6
    np.testing.assert_allclose(
        np.sort(np.unique(volume_values)),
        np.sort(np.unique(values[~mask])),
    )
    assert viewer.field_actor.prop.show_edges is False

    ambient = float(values[~mask].min())
    hot = float(values[~mask].max())
    midpoint = 0.5 * (ambient + hot)
    opacities = viewer.thermal_opacity_for_temperature(
        np.array([ambient, midpoint, hot])
    )
    assert opacities[0] <= viz.THERMAL_OPACITY_FLOOR + 1e-9
    assert opacities[0] < opacities[1] < opacities[2]
    assert opacities[2] == pytest.approx(1.0)
    alpha = viewer.field_actor.mapper.lookup_table.values[:, -1]
    assert int(alpha.min()) < 32
    assert int(alpha.max()) > 240

    viewer.set_thermal_sensitivity(2.0)
    boosted = viewer.thermal_opacity_for_temperature(
        np.array([ambient, midpoint, hot])
    )
    assert boosted[1] > opacities[1]
    with pytest.raises(ValueError):
        viewer.set_thermal_sensitivity(0.0)
    with pytest.raises(ValueError):
        viewer.set_thermal_sensitivity(-1.0)

    # Adaptativo: usa el contraste actual sin cambiar la escala absoluta.
    viewer.set_thermal_behavior("adaptive")
    narrow = 25.0 + 20.0 * np.linspace(0.0, 1.0, values.size).reshape(shape)
    narrow[mask] = -999.0
    # El suavizado temporal evita saltos bruscos; con reinicio explícito se
    # toma de inmediato la nueva referencia (como al reiniciar la sesión).
    viewer.update_temperature(narrow, reset_thermal_smoothing=True)
    gui_env.processEvents()
    current_min = float(narrow[~mask].min())
    current_max = float(narrow[~mask].max())
    adaptive_ops = viewer.thermal_opacity_for_temperature(
        np.array([current_min, current_max])
    )
    assert adaptive_ops[0] == pytest.approx(viz.THERMAL_OPACITY_FLOOR)
    assert adaptive_ops[1] == pytest.approx(1.0)
    viewer.set_thermal_behavior("absolute")
    absolute_high = viewer.thermal_opacity_for_temperature(
        np.array([current_max])
    )[0]
    assert absolute_high < 0.8
    assert viewer.temperature_range == pytest.approx((ambient, hot))
    assert viewer.field_actor.mapper.scalar_range == pytest.approx((ambient, hot))

    # Campo casi uniforme: el modo adaptativo no inventa regiones calientes.
    viewer.set_thermal_behavior("adaptive")
    uniform = 30.0 + 1e-8 * np.arange(values.size).reshape(shape)
    uniform[mask] = -999.0
    viewer.update_temperature(uniform)
    gui_env.processEvents()
    uniform_ops = viewer.thermal_opacity_for_temperature(
        np.array([30.0, 30.0 + 1e-8, 80.0])
    )
    assert np.allclose(uniform_ops, viz.THERMAL_OPACITY_FLOOR)
    assert float(np.ptp(uniform_ops)) == pytest.approx(0.0)

    # Modos y obstáculos no alteran cámara, escala ni campo.
    camera_before = _camera_state(viewer.plotter.camera)
    viewer.set_display_mode("solid")
    assert viewer.field_actor.mapper.GetInput() is viewer.field_mesh
    assert viewer.field_actor.prop.show_edges is viewer.edges_enabled
    assert viewer.field_actor.GetProperty().GetOpacity() == pytest.approx(1.0)
    assert np.all(
        viewer.field_actor.mapper.lookup_table.values[:, -1] == 255
    )
    viewer.set_obstacle_opacity(0.35)
    assert viewer.obstacle_actor.GetProperty().GetOpacity() == pytest.approx(0.35)
    assert viewer.field_actor.GetProperty().GetOpacity() == pytest.approx(1.0)
    assert viewer.opacity == pytest.approx(1.0)
    viewer.set_display_mode("transparent")
    viewer.set_opacity(0.5)
    assert viewer.field_actor.mapper.GetInput() is viewer.volume_mesh
    assert viewer.field_actor.GetProperty().GetOpacity() == pytest.approx(0.5)
    assert viewer.obstacle_actor.GetProperty().GetOpacity() == pytest.approx(0.35)
    viewer.set_thermal_behavior("absolute")
    viewer.set_display_mode("thermal")
    assert viewer.field_actor.mapper.GetInput() is viewer.volume_mesh
    assert viewer.field_actor.GetProperty().GetOpacity() == pytest.approx(1.0)
    assert viewer.obstacle_actor.GetProperty().GetOpacity() == pytest.approx(0.35)
    final_alpha = viewer.field_actor.mapper.lookup_table.values[:, -1]
    assert int(final_alpha.min()) < int(final_alpha.max())
    np.testing.assert_allclose(
        _camera_state(viewer.plotter.camera), camera_before
    )
    np.testing.assert_allclose(
        viewer.current_temperature[~mask], uniform[~mask]
    )

    with pytest.raises(ValueError):
        viewer.set_display_mode("invalido")
    with pytest.raises(ValueError):
        viewer.set_thermal_behavior("invalido")
    with pytest.raises(ValueError):
        viewer.set_obstacle_opacity(1.5)
    with pytest.raises(ValueError):
        viewer.set_obstacle_opacity(True)

def test_volume_cell_limit_falls_back_to_surface(make_viewer, gui_env, monkeypatch):
    viz = pytest.importorskip("gui.visualization")
    viewer = make_viewer()
    monkeypatch.setattr(viz, "VOLUME_CELL_LIMIT", 5)
    temperature = _unique_temperature((5, 5, 5))
    mask = np.zeros((5, 5, 5), dtype=bool)
    viewer.initialize_field(temperature, mask, 0.1)
    gui_env.processEvents()
    assert viewer.volume_mesh is None
    assert viewer.display_mode == "thermal"
    assert viewer.field_actor.mapper.GetInput() is viewer.field_mesh
    viewer.set_display_mode("transparent")
    assert viewer.field_actor.mapper.GetInput() is viewer.field_mesh
    assert viewer.field_actor.GetProperty().GetOpacity() == pytest.approx(1.0)
    viewer.set_opacity(0.4)
    assert viewer.field_actor.GetProperty().GetOpacity() == pytest.approx(0.4)

def test_v092_mm_axes_precision_grid_toggle_and_rectangular_domain(
    make_viewer, gui_env
):
    viewer = make_viewer()
    shape = (5, 10, 4)
    temperature = _unique_temperature(shape)
    mask = np.zeros(shape, dtype=bool)
    viewer.initialize_field(temperature, mask, 0.001)
    gui_env.processEvents()

    assert viewer.dx == pytest.approx(0.001)  # unidades internas sin cambios
    assert viewer.display_unit_label == "mm"
    assert viewer.display_unit_scale == pytest.approx(1000.0)
    assert viewer.display_bounds == pytest.approx((0.0, 5.0, 0.0, 10.0, 0.0, 4.0))
    assert tuple(viewer.field_actor.GetScale()) == pytest.approx(
        (1000.0, 1000.0, 1000.0)
    )
    actor = viewer.bounds_axes_actor
    assert actor is not None
    assert actor.GetXTitle() == "x (mm)"
    assert actor.GetYTitle() == "y (mm)"
    assert actor.GetZTitle() == "z (mm)"
    assert viewer.axis_label_format == "%.0f"
    assert actor.GetXTitle() == "x (mm)"

    assert viewer.grid_visible is True
    assert actor.GetDrawXGridlines() is True
    assert actor.GetDrawYGridlines() is True
    assert actor.GetDrawZGridlines() is True
    viewer.set_grid_visible(False)
    gui_env.processEvents()
    assert viewer.grid_visible is False
    assert actor.GetDrawXGridlines() is False
    assert actor.GetDrawYGridlines() is False
    assert actor.GetDrawZGridlines() is False
    # Los ejes/etiquetas permanecen visibles aunque se oculte la cuadrícula.
    assert actor.GetVisibility() == 1
    viewer.set_grid_visible(True)
    gui_env.processEvents()
    assert actor.GetDrawXGridlines() is True

    # Dominio pequeño: la precisión del formato se adapta a las marcas.
    small = make_viewer()
    small.initialize_field(
        _unique_temperature((5, 5, 5)), np.zeros((5, 5, 5), dtype=bool), 0.0001
    )
    gui_env.processEvents()
    assert small.display_bounds == pytest.approx(
        (0.0, 0.5, 0.0, 0.5, 0.0, 0.5)
    )
    assert small.axis_label_format == "%.1f"
    assert small.bounds_axes_actor.GetXTitle() == "x (mm)"

    # La cámara usa el dominio en mm sin alterar los límites físicos de malla.
    focal = viewer.plotter.camera.focal_point
    assert focal == pytest.approx((2.5, 5.0, 2.0), abs=1e-4)


def test_v092_palette_adaptive_smoothing_and_uniform_field(make_viewer, gui_env):
    viz = pytest.importorskip("gui.visualization")
    viewer = make_viewer()
    shape = (6, 7, 8)
    values = np.linspace(20.0, 80.0, int(np.prod(shape))).reshape(shape)
    mask = _asymmetric_mask(shape)
    viewer.initialize_field(values, mask, 0.1)
    gui_env.processEvents()

    assert viewer.display_mode == "thermal"
    assert viewer.thermal_behavior == "adaptive"
    assert viz.FIELD_CMAP_NAME == "blue-cyan-yellow-red"
    lut = viewer.field_actor.mapper.lookup_table
    assert lut.values[0, :3].tolist() == [37, 99, 235]  # #2563EB
    assert lut.values[-1, :3].tolist() == [220, 38, 38]  # #DC2626
    assert viewer.scalar_bar_actor.GetLookupTable().GetRange() == pytest.approx(
        viewer.temperature_range
    )

    initial_contrast = viewer.adaptive_reference_contrast
    assert initial_contrast == pytest.approx(60.0)
    ambient = float(values[~mask].min())
    hot = float(values[~mask].max())
    midpoint = 0.5 * (ambient + hot)
    camera_before = _camera_state(viewer.plotter.camera)

    # Cambio pequeño de contraste: se suaviza entre actualizaciones.
    blended = 50.0 + 0.90 * (values - 50.0)
    blended[mask] = -999.0
    raw_new_min = float(blended[~mask].min())
    raw_new_max = float(blended[~mask].max())
    raw_new_contrast = raw_new_max - raw_new_min
    viewer.update_temperature(blended)
    gui_env.processEvents()
    smoothed = viewer.adaptive_reference_contrast
    assert smoothed is not None
    assert raw_new_contrast < smoothed < 60.0
    assert smoothed == pytest.approx(58.5, abs=1e-6)
    np.testing.assert_allclose(
        _camera_state(viewer.plotter.camera), camera_before
    )
    assert viewer.temperature_range == pytest.approx((ambient, hot))

    # Un reset explícito (reinicio de sesión) toma la referencia actual.
    viewer.update_temperature(blended, reset_thermal_smoothing=True)
    gui_env.processEvents()
    assert viewer.adaptive_reference_contrast == pytest.approx(
        raw_new_contrast
    )
    adaptive_ops = viewer.thermal_opacity_for_temperature(
        np.array([raw_new_min, raw_new_max])
    )
    assert adaptive_ops[0] == pytest.approx(viz.THERMAL_OPACITY_FLOOR)
    assert adaptive_ops[1] == pytest.approx(1.0)

    # Cerca del equilibrio (ruido numérico): opacidad uniforme baja.
    uniform = 30.0 + 1e-8 * np.arange(values.size).reshape(shape)
    uniform[mask] = -999.0
    viewer.update_temperature(uniform, reset_thermal_smoothing=True)
    gui_env.processEvents()
    uniform_ops = viewer.thermal_opacity_for_temperature(
        np.array([30.0, 30.0 + 1e-8, 80.0])
    )
    assert np.allclose(uniform_ops, viz.THERMAL_OPACITY_FLOOR)
    assert float(np.ptp(uniform_ops)) == pytest.approx(0.0)

    # El modo absoluto conserva la referencia inicial y la escala fija.
    viewer.set_thermal_behavior("absolute")
    absolute_ops = viewer.thermal_opacity_for_temperature(
        np.array([ambient, midpoint, hot])
    )
    assert absolute_ops[0] == pytest.approx(viz.THERMAL_OPACITY_FLOOR)
    assert absolute_ops[0] < absolute_ops[1] < absolute_ops[2]
    viewer.set_thermal_sensitivity(2.0)
    boosted = viewer.thermal_opacity_for_temperature(
        np.array([ambient, midpoint, hot])
    )
    assert boosted[1] > absolute_ops[1]
    assert viewer.temperature_range == pytest.approx((ambient, hot))
    np.testing.assert_allclose(
        _camera_state(viewer.plotter.camera), camera_before
    )
