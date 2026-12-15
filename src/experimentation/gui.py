"""Punto de entrada de la GUI de experimentation.

Autor de la implementacion definitiva: I4.
Estado en el repositorio base: PLANTILLA. No se impone biblioteca grafica.

La GUI definitiva debera permitir, al menos:
- seleccionar densidad y distribucion;
- iniciar, pausar y reiniciar;
- avanzar la simulacion incrementalmente;
- visualizar el campo termico;
- mostrar metricas instantaneas;
- controlar la velocidad de reproduccion.

Mientras no exista implementacion, ``launch`` muestra un mensaje explicito y
retorna sin abrir ninguna ventana. La ejecucion de los experimentos por lotes
NO depende de esta GUI.
"""

from __future__ import annotations

PENDING_MESSAGE = (
    "GUI pendiente: esta es una plantilla inicial (responsabilidad de I4). "
    "La interfaz grafica definitiva aun no esta implementada; use "
    "experimentation.runner para ejecutar simulaciones y exportar resultados."
)


def launch() -> None:
    """Muestra el mensaje de plantilla pendiente de la GUI.

    Retorna
    -------
    None
        No abre ninguna ventana ni inicia simulaciones.
    """
    # TODO(I4): implementar seleccion de parametros, controles de reproduccion,
    # visualizacion del campo y metricas instantaneas con la biblioteca elegida.
    print(PENDING_MESSAGE)
