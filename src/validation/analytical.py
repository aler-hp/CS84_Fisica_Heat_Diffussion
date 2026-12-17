"""Soluciones analiticas de referencia y calculo de errores.

Autor de la implementacion definitiva: I2.
Implementación de referencia continua para fronteras adiabáticas.

Estas funciones deben comparar el simulador desarrollado por I1 con
soluciones analiticas de la ecuacion de difusion. I2 NO debe implementar un
segundo simulador independiente.
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np


def analytical_solution(
    grid_shape: Sequence[int],
    domain_size: Sequence[float],
    diffusivity: float,
    times: Sequence[float] | np.ndarray,
    modes: Sequence[tuple[int, int, int]],
    coefficients: Sequence[float],
    ambient_temperature: float = 0.0,
) -> np.ndarray:
    """Evalua la solucion analitica de modos coseno con fronteras adiabaticas.

    Parametros
    ----------
    grid_shape:
        Dimensiones de la malla ``(nx, ny, nz)``.
    domain_size:
        Tamano fisico del dominio ``(Lx, Ly, Lz)`` en metros.
    diffusivity:
        Difusividad termica ``D`` en m²/s.
    times:
        Instantes de evaluacion en segundos.
    modes:
        Lista de modos enteros no negativos ``(mx, my, mz)``.
    coefficients:
        Coeficientes de amplitud de cada modo (en °C), misma longitud que
        ``modes``.
    ambient_temperature:
        Temperatura de equilibrio en °C.

    Retorna
    -------
    numpy.ndarray
        Arreglo ``float64`` de forma ``(len(times), nx, ny, nz)``.

    Formula de referencia
    ---------------------
    Para centros de celda ``x_i = (i + 0.5) * dx`` y modos coseno que cumplen
    derivada normal nula en las fronteras externas::

        T(r, t) = T_amb + sum_k c_k * prod_j cos(pi * m_kj * r_j / L_j)
                  * exp(-D * pi**2 * sum_j (m_kj / L_j)**2 * t)

    La implementacion completa y su justificacion matematica son
    responsabilidad de I2 (ver ``contracts/validation_spec.md``).
    """
    shape = np.asarray(grid_shape)
    lengths = np.asarray(domain_size, dtype=float)
    t = np.asarray(times, dtype=float)
    m = np.asarray(modes)
    c = np.asarray(coefficients, dtype=float)
    if shape.shape != (3,) or shape.dtype.kind not in "iu" or np.any(shape <= 0):
        raise ValueError("grid_shape debe contener tres enteros positivos.")
    if lengths.shape != (3,) or not np.all(np.isfinite(lengths)) or np.any(lengths <= 0):
        raise ValueError("domain_size debe contener tres longitudes positivas finitas.")
    if not np.isfinite(diffusivity) or diffusivity <= 0 or not np.isfinite(ambient_temperature):
        raise ValueError("Difusividad positiva y temperatura ambiente finita requeridas.")
    if t.ndim != 1 or not np.all(np.isfinite(t)) or np.any(t < 0):
        raise ValueError("times debe ser un vector de tiempos finitos no negativos.")
    if m.size == 0 and m.shape in ((0,), (0, 3)):
        m = np.empty((0, 3), dtype=int)
    if m.ndim != 2 or m.shape[1] != 3 or m.dtype.kind not in "iu" or np.any(m < 0):
        raise ValueError("modes debe contener tripletas de enteros no negativos.")
    if c.shape != (len(m),) or not np.all(np.isfinite(c)):
        raise ValueError("Se requiere un coeficiente finito por modo.")
    # x/L = (i+1/2)/n: se evalúa en los centros, no en los extremos.
    axes = [(np.arange(n) + 0.5) / n for n in shape]
    out = np.full((len(t), *shape), ambient_temperature, dtype=np.float64)
    for mode, amplitude in zip(m, c):
        x, y, z = [np.cos(np.pi * k * axis) for k, axis in zip(mode, axes)]
        spatial = x[:, None, None] * y[None, :, None] * z[None, None, :]
        decay = np.exp(-diffusivity * np.pi**2 * np.sum((mode / lengths)**2) * t)
        for i, factor in enumerate(decay):
            out[i] += amplitude * factor * spatial
    return out


def calculate_rmse(
    numerical: np.ndarray,
    analytical: np.ndarray,
    mask: np.ndarray | None = None,
) -> float:
    """Calcula el error cuadratico medio entre dos campos termicos.

    Parametros
    ----------
    numerical:
        Campo o serie de campos numericos.
    analytical:
        Campo o serie analitica con la misma forma que ``numerical``.
    mask:
        Mascara booleana opcional; si se indica, las celdas ``True``
        (bloqueadas) se excluyen del calculo.

    Retorna
    -------
    float
        Raiz del promedio de las diferencias al cuadrado sobre celdas libres.

    Notas
    -----
    Si ``numerical`` tiene un eje temporal adicional respecto de ``mask``
    (forma ``(n_times, nx, ny, nz)``), la mascara se aplica a las celdas
    espaciales. I2 debe documentar y probar este comportamiento.
    """
    numerical = np.asarray(numerical, dtype=float)
    analytical = np.asarray(analytical, dtype=float)
    if numerical.shape != analytical.shape or numerical.ndim not in (3, 4):
        raise ValueError("Se requieren campos 3D o series 4D de igual forma.")
    if mask is not None:
        mask = np.asarray(mask)
        if mask.dtype != np.bool_ or mask.shape != numerical.shape[-3:]:
            raise ValueError("La máscara debe ser booleana y coincidir con la forma espacial.")
        numerical, analytical = numerical[..., ~mask], analytical[..., ~mask]
    if numerical.size == 0 or not np.all(np.isfinite(numerical)) or not np.all(np.isfinite(analytical)):
        raise ValueError("No hay datos libres finitos para calcular RMSE.")
    return float(np.sqrt(np.mean(np.square(numerical - analytical))))
