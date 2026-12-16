"""Generacion reproducible de mascaras de obstaculos aislantes.

Autor de la implementacion definitiva: I1.

Contrato de la funcion
----------------------
- Retorna un ``numpy.ndarray`` booleano de la misma forma que ``shape``.
- ``True`` significa celda bloqueada; ``False`` significa celda libre.
- ``density`` es una fraccion en ``[0, 1]`` (no un porcentaje).
- Las celdas marcadas como ``True`` en ``protected_region`` (si se proporciona)
  permanecen libres (``False``). En particular, el configurador protege la
  region caliente inicial cuando la configuracion lo solicita.
- La generacion con una misma semilla es reproducible para ``random`` y
  ``grouped``.
- ``ordered`` es determinista y no depende de la semilla.

Algoritmos
----------
- ``random``: muestreo uniforme sin reemplazo de las celdas no protegidas con
  ``numpy.random.default_rng(seed)``.
- ``ordered``: red cubica periodica regular; se ordenan las celdas por su
  distancia cuadratica al nodo mas cercano de una red de espaciado
  ``h = (N / n_target) ** (1/3)`` y se bloquean las ``n_target`` primeras.
  No usa generador aleatorio ni depende de ``seed``.
- ``grouped``: crecimiento de cumulos conexos (vecindad de seis caras) desde
  semillas aleatorias; cada cumulo se expande por la frontera con
  ``numpy.random.default_rng(seed)``.
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np


def _validate_shape(shape: Sequence[int]) -> tuple[int, int, int]:
    if len(shape) != 3:
        raise ValueError("shape debe ser tridimensional: (nx, ny, nz).")
    result: list[int] = []
    for value in shape:
        if isinstance(value, bool) or int(value) != value or int(value) <= 0:
            raise ValueError("Cada dimension de shape debe ser un entero positivo.")
        result.append(int(value))
    return result[0], result[1], result[2]


def _validate_seed(seed: int | None) -> int | None:
    if seed is None:
        return None
    if isinstance(seed, bool) or not isinstance(seed, (int, np.integer)):
        raise ValueError("seed debe ser un entero o None.")
    if int(seed) < 0:
        raise ValueError("seed debe ser no negativo.")
    return int(seed)


def _block_count(total_cells: int, allowed_cells: int, density: float) -> int:
    target = int(round(density * total_cells))
    return max(0, min(target, allowed_cells))


def _ordered_mask(
    shape: tuple[int, int, int],
    target: int,
    allowed: np.ndarray,
) -> np.ndarray:
    """Mascara determinista con una red cubica periodica regular."""
    mask = np.zeros(shape, dtype=bool)
    if target == 0:
        return mask
    if target >= int(allowed.sum()):
        return allowed.copy()

    total = int(np.prod(shape))
    spacing = (total / float(target)) ** (1.0 / 3.0)
    coords = np.indices(shape, dtype=np.float64) + 0.5
    score = np.zeros(shape, dtype=np.float64)
    for axis_coords in coords:
        # Distancia al nodo periodico mas cercano de la red cubica.
        phase = axis_coords % spacing
        distance = np.minimum(phase, spacing - phase)
        score += distance * distance

    flat_allowed = np.flatnonzero(allowed.ravel())
    order = np.lexsort((flat_allowed, score.ravel()[flat_allowed]))
    chosen = flat_allowed[order[:target]]
    mask.ravel()[chosen] = True
    return mask


def _grouped_mask(
    shape: tuple[int, int, int],
    target: int,
    allowed: np.ndarray,
    rng: np.random.Generator,
) -> np.ndarray:
    """Mascara estocastica con cumulos conexos de crecimiento aleatorio."""
    mask = np.zeros(shape, dtype=bool)
    if target == 0:
        return mask
    if target >= int(allowed.sum()):
        return allowed.copy()

    nx, ny, nz = shape
    flat_allowed = np.flatnonzero(allowed.ravel())
    rng.shuffle(flat_allowed)
    cursor = 0
    blocked = 0

    # Tamano de cumulo acotado por la escala de la malla para conservar
    # regiones conexas reconocibles sin bloquear todo el dominio de una vez.
    max_cluster = max(4, min(64, 2 * max(shape)))
    min_cluster = min(4, max_cluster)

    def neighbours(flat_index: int) -> list[int]:
        i, j, k = np.unravel_index(flat_index, shape)
        result: list[int] = []
        if i > 0:
            result.append(flat_index - ny * nz)
        if i + 1 < nx:
            result.append(flat_index + ny * nz)
        if j > 0:
            result.append(flat_index - nz)
        if j + 1 < ny:
            result.append(flat_index + nz)
        if k > 0:
            result.append(flat_index - 1)
        if k + 1 < nz:
            result.append(flat_index + 1)
        return result

    while blocked < target:
        while cursor < flat_allowed.size and mask.ravel()[flat_allowed[cursor]]:
            cursor += 1
        if cursor >= flat_allowed.size:
            break
        seed_cell = int(flat_allowed[cursor])
        cursor += 1

        cluster_goal = int(rng.integers(min_cluster, max_cluster + 1))
        cluster_goal = min(cluster_goal, target - blocked)
        mask.ravel()[seed_cell] = True
        blocked += 1
        frontier: list[int] = []
        for candidate in neighbours(seed_cell):
            if allowed.ravel()[candidate] and not mask.ravel()[candidate]:
                frontier.append(candidate)

        placed = 1
        while frontier and placed < cluster_goal:
            position = int(rng.integers(0, len(frontier)))
            cell = frontier.pop(position)
            if mask.ravel()[cell]:
                continue
            mask.ravel()[cell] = True
            blocked += 1
            placed += 1
            for candidate in neighbours(cell):
                if (
                    allowed.ravel()[candidate]
                    and not mask.ravel()[candidate]
                    and candidate not in frontier
                ):
                    frontier.append(candidate)

    return mask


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
        ``grouped``). Ignorada por ``ordered``.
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
    ValueError
        Si ``shape`` no es tridimensional, ``density`` no es finita o no esta
        en ``[0, 1]``, la distribucion no es valida, la semilla es invalida o
        ``protected_region`` no es una mascara booleana de forma ``shape``.
    """
    dims = _validate_shape(shape)
    density = float(density)
    if not np.isfinite(density) or density < 0.0 or density > 1.0:
        raise ValueError("density debe ser una fraccion finita en [0, 1].")
    if distribution not in {"random", "ordered", "grouped"}:
        raise ValueError(
            "distribution debe ser 'random', 'ordered' o 'grouped'."
        )
    seed_value = _validate_seed(seed) if distribution != "ordered" else None

    if protected_region is not None:
        protected = np.asarray(protected_region)
        if protected.dtype != np.bool_ or protected.shape != dims:
            raise ValueError(
                "protected_region debe ser una mascara booleana con forma shape."
            )
        allowed = ~protected
    else:
        allowed = np.ones(dims, dtype=bool)

    total_cells = int(np.prod(dims))
    target = _block_count(total_cells, int(allowed.sum()), density)
    if target == 0:
        return np.zeros(dims, dtype=bool)

    if distribution == "random":
        rng = np.random.default_rng(seed_value)
        flat_allowed = np.flatnonzero(allowed.ravel())
        chosen = rng.choice(flat_allowed, size=target, replace=False)
        mask = np.zeros(dims, dtype=bool)
        mask.ravel()[chosen] = True
    elif distribution == "ordered":
        mask = _ordered_mask(dims, target, allowed)
    else:
        rng = np.random.default_rng(seed_value)
        mask = _grouped_mask(dims, target, allowed, rng)

    # Garantia explicita: ninguna celda protegida puede quedar bloqueada.
    if protected_region is not None:
        mask[protected] = False
    return mask
