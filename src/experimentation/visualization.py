"""Visualizacion termica inicial.

Autor de la implementacion definitiva: I4.
Estado en el repositorio base: PLANTILLA (pendiente de implementacion).

Estas funciones son puntos de extension para la visualizacion estatica y
dinamica del campo termico. No se impone una biblioteca grafica definitiva;
Matplotlib esta disponible para la visualizacion inicial. La GUI no es
necesaria para ejecutar los experimentos por lotes.
"""

from __future__ import annotations

from typing import Any

import numpy as np


def plot_temperature_slice(
    temperature: np.ndarray,
    mask: np.ndarray | None = None,
    axis: int = 2,
    index: int | None = None,
    title: str | None = None,
    ax: Any | None = None,
) -> Any:
    """Grafica un corte 2D del campo termico (plantilla).

    Parametros
    ----------
    temperature:
        Campo termico tridimensional en °C.
    mask:
        Mascara booleana opcional de obstaculos; las celdas bloqueadas deben
        representarse visualmente de forma diferenciada (por ejemplo, gris).
    axis:
        Eje normal al corte (0, 1 o 2).
    index:
        Indice del plano; si es ``None`` se usa el plano central.
    title:
        Titulo opcional de la figura.
    ax:
        Ejes Matplotlib opcionales donde dibujar.

    Retorna
    -------
    Any
        I4 debe documentar el objeto retornado (por ejemplo, ``matplotlib.axes.Axes``).

    Raises
    ------
    NotImplementedError
        Pendiente de implementacion por I4.
    """
    # TODO(I4): implementar visualizacion inicial con Matplotlib.
    raise NotImplementedError(
        "plot_temperature_slice aun no esta implementado: responsabilidad de I4."
    )


def animate_temperature(
    snapshots: np.ndarray,
    times: np.ndarray,
    mask: np.ndarray | None = None,
    axis: int = 2,
    index: int | None = None,
    interval_ms: int = 100,
) -> Any:
    """Prepara una animacion de la evolucion termica (plantilla).

    Parametros
    ----------
    snapshots:
        Arreglo ``(n_snapshots, nx, ny, nz)`` con los campos capturados.
    times:
        Tiempos correspondientes en segundos.
    mask:
        Mascara booleana opcional de obstaculos.
    axis, index:
        Corte 2D a visualizar.
    interval_ms:
        Intervalo de reproduccion en milisegundos.

    Retorna
    -------
    Any
        I4 debe documentar el objeto retornado (por ejemplo, ``FuncAnimation``).

    Raises
    ------
    NotImplementedError
        Pendiente de implementacion por I4.
    """
    # TODO(I4): implementar animacion con control de velocidad de reproduccion.
    raise NotImplementedError(
        "animate_temperature aun no esta implementado: responsabilidad de I4."
    )
