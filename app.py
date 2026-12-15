"""Punto de entrada de la aplicacion de visualizacion (responsabilidad de I4).

Uso local (tras instalar el proyecto con ``pip install -e .``)::

    python app.py

Mientras la GUI no este implementada, ``launch()`` muestra un mensaje
explicito indicando que se trata de una plantilla pendiente.
"""

from experimentation.gui import launch

if __name__ == "__main__":
    launch()
