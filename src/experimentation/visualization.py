"""Visualizacion estatica y dinamica del campo termico.

Usa Matplotlib con backend no interactivo para generar cortes 2D y
animaciones del campo termico. Las celdas bloqueadas por la mascara de
obstaculos se muestran en gris y se excluyen de los limites de color.
"""

from __future__ import annotations

from typing import Any

import matplotlib

matplotlib.use("Agg", force=True)

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.animation import FuncAnimation  # noqa: E402

_CMAP = "inferno"
_BLOCKED_COLOR = "#808080"


def _validate_axis(axis: int) -> int:
    if isinstance(axis, bool) or not isinstance(axis, (int, np.integer)):
        raise ValueError("axis debe ser un entero en 0, 1 o 2.")
    axis_value = int(axis)
    if axis_value not in (0, 1, 2):
        raise ValueError("axis debe ser 0, 1 o 2.")
    return axis_value


def _validate_index(index: int | None, size: int) -> int:
    if index is None:
        return size // 2
    if isinstance(index, bool) or not isinstance(index, (int, np.integer)):
        raise ValueError("index debe ser un entero o None.")
    index_value = int(index)
    if index_value < 0:
        index_value += size
    if index_value < 0 or index_value >= size:
        raise ValueError(f"index fuera de rango para un eje de tamano {size}.")
    return index_value


def _validate_field(
    temperature: np.ndarray,
    mask: np.ndarray | None,
) -> tuple[np.ndarray, np.ndarray | None]:
    field = np.asarray(temperature, dtype=float)
    if field.ndim != 3:
        raise ValueError("temperature debe ser un arreglo tridimensional.")
    mask_array: np.ndarray | None = None
    if mask is not None:
        mask_array = np.asarray(mask, dtype=bool)
        if mask_array.shape != field.shape:
            raise ValueError(
                "mask debe tener la misma forma tridimensional que temperature."
            )
    return field, mask_array


def _extract_slice(
    field: np.ndarray,
    mask: np.ndarray | None,
    axis: int,
    index: int,
) -> tuple[np.ndarray, np.ndarray | None, str, str]:
    if axis == 0:
        slice_field = field[index, :, :]
        slice_mask = mask[index, :, :] if mask is not None else None
        x_label, y_label = "Índice z (celdas)", "Índice y (celdas)"
    elif axis == 1:
        slice_field = field[:, index, :]
        slice_mask = mask[:, index, :] if mask is not None else None
        x_label, y_label = "Índice z (celdas)", "Índice x (celdas)"
    else:
        slice_field = field[:, :, index]
        slice_mask = mask[:, :, index] if mask is not None else None
        x_label, y_label = "Índice x (celdas)", "Índice y (celdas)"
    return slice_field, slice_mask, x_label, y_label


def _masked_for_display(
    slice_field: np.ndarray,
    slice_mask: np.ndarray | None,
) -> np.ndarray:
    if slice_mask is None:
        return slice_field
    return np.ma.masked_where(slice_mask, slice_field)


def _free_limits(
    field: np.ndarray,
    mask: np.ndarray | None,
) -> tuple[float, float]:
    if mask is None:
        values = field
    elif field.ndim == mask.ndim + 1:
        values = field[:, ~mask]
    else:
        values = field[~mask]
    values = np.asarray(values, dtype=float).ravel()
    values = values[np.isfinite(values)]
    if values.size == 0:
        return 0.0, 1.0
    vmin = float(values.min())
    vmax = float(values.max())
    if vmin == vmax:
        vmax = vmin + 1.0
    return vmin, vmax


def _colormap():
    return plt.get_cmap(_CMAP).with_extremes(bad=_BLOCKED_COLOR)


def plot_temperature_slice(
    temperature: np.ndarray,
    mask: np.ndarray | None = None,
    axis: int = 2,
    index: int | None = None,
    title: str | None = None,
    ax: Any | None = None,
) -> Any:
    """Grafica un corte 2D del campo termico.

    Parametros
    ----------
    temperature:
        Campo termico tridimensional en °C.
    mask:
        Mascara booleana opcional de obstaculos; las celdas bloqueadas se
        representan en gris y no intervienen en los limites de color.
    axis:
        Eje normal al corte (0, 1 o 2).
    index:
        Indice del plano; si es ``None`` se usa el plano central.
    title:
        Titulo opcional de la figura.
    ax:
        Ejes Matplotlib opcionales donde dibujar. Si se omiten se crean unos
        nuevos y se devuelven para su uso posterior.

    Retorna
    -------
    matplotlib.axes.Axes
        Ejes donde se dibujo el corte termico.

    Raises
    ------
    ValueError
        Si las formas, el eje o el indice no son validos.
    """
    field, mask_array = _validate_field(temperature, mask)
    axis_value = _validate_axis(axis)
    index_value = _validate_index(index, field.shape[axis_value])
    slice_field, slice_mask, x_label, y_label = _extract_slice(
        field, mask_array, axis_value, index_value
    )
    display = _masked_for_display(slice_field, slice_mask)
    vmin, vmax = _free_limits(slice_field, slice_mask)
    cmap = _colormap()

    if ax is None:
        _, ax = plt.subplots(figsize=(6.0, 5.0))
    image = ax.imshow(
        display,
        origin="lower",
        cmap=cmap,
        vmin=vmin,
        vmax=vmax,
        interpolation="nearest",
    )
    figure = ax.figure
    if getattr(ax, "_colorbar", None) is not None:
        try:
            ax._colorbar.remove()
        except Exception:  # pragma: no cover - proteccion defensiva
            pass
    colorbar = figure.colorbar(image, ax=ax)
    ax._colorbar = colorbar
    colorbar.set_label("Temperatura (°C)")
    ax.set_xlabel(x_label)
    ax.set_ylabel(y_label)
    if title is None:
        title = (
            f"Corte del campo térmico (eje {axis_value}, índice {index_value})"
        )
    ax.set_title(title)
    return ax


def animate_temperature(
    snapshots: np.ndarray,
    times: np.ndarray,
    mask: np.ndarray | None = None,
    axis: int = 2,
    index: int | None = None,
    interval_ms: int = 100,
) -> Any:
    """Prepara una animacion de la evolucion termica.

    Parametros
    ----------
    snapshots:
        Arreglo ``(n_snapshots, nx, ny, nz)`` con los campos capturados en °C.
    times:
        Tiempos correspondientes en segundos.
    mask:
        Mascara booleana opcional de obstaculos.
    axis, index:
        Corte 2D a visualizar. Si ``index`` es ``None`` se usa el plano central.
    interval_ms:
        Intervalo de reproduccion en milisegundos.

    Retorna
    -------
    matplotlib.animation.FuncAnimation
        Objeto de animacion que puede guardarse o mostrarse por el llamador.

    Raises
    ------
    ValueError
        Si las dimensiones, tiempos, eje, indice o intervalo no son validos.
    """
    fields = np.asarray(snapshots, dtype=float)
    if fields.ndim != 4:
        raise ValueError(
            "snapshots debe ser un arreglo (n_snapshots, nx, ny, nz)."
        )
    time_values = np.asarray(times, dtype=float)
    if time_values.ndim != 1 or time_values.size != fields.shape[0]:
        raise ValueError("times debe ser unidimensional y coincidir con los snapshots.")
    if not np.all(np.isfinite(time_values)):
        raise ValueError("times debe contener solo valores finitos.")
    if isinstance(interval_ms, bool) or not isinstance(
        interval_ms, (int, float, np.integer, np.floating)
    ):
        raise ValueError("interval_ms debe ser numerico y positivo.")
    if float(interval_ms) <= 0:
        raise ValueError("interval_ms debe ser mayor que cero.")
    axis_value = _validate_axis(axis)
    spatial_shape = fields.shape[1:]
    mask_array: np.ndarray | None = None
    if mask is not None:
        mask_array = np.asarray(mask, dtype=bool)
        if mask_array.shape != spatial_shape:
            raise ValueError(
                "mask debe tener forma (nx, ny, nz) compatible con snapshots."
            )
    index_value = _validate_index(index, spatial_shape[axis_value])

    first_field, first_mask, x_label, y_label = _extract_slice(
        fields[0], mask_array, axis_value, index_value
    )
    vmin, vmax = _free_limits(fields, mask_array)
    cmap = _colormap()

    figure, ax = plt.subplots(figsize=(6.0, 5.0))
    image = ax.imshow(
        _masked_for_display(first_field, first_mask),
        origin="lower",
        cmap=cmap,
        vmin=vmin,
        vmax=vmax,
        interpolation="nearest",
        animated=True,
    )
    colorbar = figure.colorbar(image, ax=ax)
    colorbar.set_label("Temperatura (°C)")
    ax.set_xlabel(x_label)
    ax.set_ylabel(y_label)
    ax.set_title(
        f"Evolución térmica (eje {axis_value}, índice {index_value})"
    )
    time_text = ax.text(
        0.02,
        0.96,
        f"t = {time_values[0]:.3f} s",
        transform=ax.transAxes,
        color="white",
        fontsize=9,
        va="top",
        bbox={"facecolor": "black", "alpha": 0.55, "pad": 2},
    )

    def update(frame: int):
        field_slice, mask_slice, _, _ = _extract_slice(
            fields[frame], mask_array, axis_value, index_value
        )
        image.set_data(_masked_for_display(field_slice, mask_slice))
        time_text.set_text(f"t = {time_values[frame]:.3f} s")
        return image, time_text

    animation = FuncAnimation(
        figure,
        update,
        frames=fields.shape[0],
        interval=interval_ms,
        repeat=False,
        blit=True,
    )
    return animation
