"""Soluciones analiticas de referencia y calculo de errores.

Autor de la implementacion definitiva: I2.
Estado en el repositorio base: PLANTILLA (pendiente de implementacion).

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
    # TODO(I2): implementar la expansion de modos coseno y validar entradas.
    raise NotImplementedError(
        "analytical_solution aun no esta implementado: responsabilidad de I2."
    )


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
    # TODO(I2): implementar el calculo y validar formas.
    raise NotImplementedError(
        "calculate_rmse aun no esta implementado: responsabilidad de I2."
    )
