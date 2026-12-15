"""Estudios de convergencia espacial y temporal.

Autor de la implementacion definitiva: I2.
Estado en el repositorio base: PLANTILLA (pendiente de implementacion).
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any


def run_convergence_study(
    configs: Sequence[dict[str, Any]],
    simulator_factory: Callable[..., Any] | None = None,
    times: Sequence[float] | None = None,
) -> dict[str, Any]:
    """Ejecuta un estudio de refinamiento y estima el orden de convergencia.

    Parametros
    ----------
    configs:
        Secuencia de configuraciones con el mismo dominio fisico y distinto
        ``dx``/``dt`` (por ejemplo, ``configs/validation.json`` ->
        ``configs`` -> ``convergence``: 25³, 50³ y 100³).
    simulator_factory:
        Fabrica opcional con la interfaz de ``HeatSimulator``. Si es ``None``
        debe usarse el simulador real de I1 (``HeatSimulator.from_config``).
        No se debe implementar un segundo simulador dentro de I2.
    times:
        Instantes fisicos en los que comparar las soluciones. Si es ``None``,
        I2 debe definir un criterio documentado (por ejemplo, el estado final
        comun de ``max_time``).

    Retorna
    -------
    dict
        Debe incluir resultados por resolucion, errores frente a una referencia
        y orden de convergencia observado. I2 debe documentar las claves
        definitivas en ``contracts/validation_spec.md``.

    Raises
    ------
    NotImplementedError
        Pendiente de implementacion por I2.
    """
    # TODO(I2): ejecutar el simulador de I1 para cada configuracion,
    # comparar con la solucion analitica o una referencia refinada y calcular
    # p = log(e_coarse / e_fine) / log(h_coarse / h_fine).
    raise NotImplementedError(
        "run_convergence_study aun no esta implementado: responsabilidad de I2."
    )
