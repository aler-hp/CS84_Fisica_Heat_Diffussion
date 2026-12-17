"""Punto de entrada de la GUI de simulacion interactiva (I4 V0.9.3).

Uso local (tras instalar el proyecto con ``pip install -e ".[gui]"``)::

    python app.py

La interfaz grafica requiere el extra opcional ``gui`` (PySide6 + PyVista +
PyVistaQt). La ejecucion experimental desde terminal no depende de dichas
bibliotecas.
"""

from experimentation.gui import launch

if __name__ == "__main__":
    raise SystemExit(launch())
