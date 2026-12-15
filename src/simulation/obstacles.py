"""Generacion reproducible de mascaras de obstaculos aislantes.

Autor de la implementacion definitiva: I1.
Estado en el repositorio base: PLANTILLA. La generacion de las distribuciones
``random``, ``ordered`` y ``grouped`` esta pendiente de implementacion por I1.

Contrato de la funcion
----------------------
- Retorna un ``numpy.ndarray`` booleano de la misma forma que ``shape``.
- ``True`` significa celda bloqueada; ``False`` significa celda libre.
- ``density`` es una fraccion en ``[0, 1]`` (no un porcentaje).
- Las celdas marcadas como ``True`` en ``protected_region`` (si se proporciona)
  deben permanecer libres (``False``). En particular, I1 debe proteger la
  region caliente inicial cuando el configurador lo solicite.
- La generacion con una misma semilla debe ser reproducible.
- ``ordered`` es determinista y no depende de la semilla.
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np


def generate_obstacles(
    shape: Sequence[int],
    density: float,
    distribution: str,
    seed: int | None = None,
    protected_region: np.ndarray | None = None,
) -> np.ndarray:
    """Genera una mascara booleana de obstaculos aislantes.

    Parametros
    ----------
    shape:
        Dimensiones de la malla ``(nx, ny, nz)``.
    density:
        Fraccion objetivo de celdas bloqueadas en ``[0, 1]``.
    distribution:
        ``"random"``, ``"ordered"`` o ``"grouped"``.
    seed:
        Semilla entera para las distribuciones estocasticas (``random`` y
        ``grouped``). Debe ser ``None`` o ignorada por ``ordered``.
    protected_region:
        Mascara booleana opcional de forma ``shape``. Las celdas ``True``
        representan una zona protegida que no puede bloquearse (por ejemplo,
        la region caliente inicial). Si es ``None`` no hay proteccion.

    Retorna
    -------
    numpy.ndarray
        Mascara booleana de forma ``shape`` con ``True`` en celdas bloqueadas.

    Raises
    ------
    NotImplementedError
        En el repositorio base, porque la implementacion corresponde a I1.
    """
    if len(shape) != 3:
        raise ValueError("shape debe ser tridimensional: (nx, ny, nz).")
    if density < 0.0 or density > 1.0:
        raise ValueError("density debe ser una fraccion en [0, 1].")
    if distribution not in {"random", "ordered", "grouped"}:
        raise ValueError(
            "distribution debe ser 'random', 'ordered' o 'grouped'."
        )
    if protected_region is not None:
        protected = np.asarray(protected_region)
        if protected.dtype != np.bool_ or protected.shape != tuple(shape):
            raise ValueError(
                "protected_region debe ser una mascara booleana con forma shape."
            )

    # TODO(I1): implementar las tres distribuciones respetando densidad,
    # reproducibilidad, proteccion de la region caliente y celdas cubicas.
    # La distribucion 'ordered' debe ser determinista; 'random' y 'grouped'
    # deben usar numpy.random.Generator con la semilla recibida.
    raise NotImplementedError(
        "generate_obstacles aun no esta implementado: responsabilidad de I1."
    )
