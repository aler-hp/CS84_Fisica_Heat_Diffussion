"""Punto de entrada de la GUI de configuracion e inicializacion (I4 V0.5).

Uso local (tras instalar el proyecto con ``pip install -e .``)::

    python app.py

La interfaz grafica requiere el extra opcional ``gui`` (PySide6). La
ejecucion experimental desde terminal no depende de PySide6.
"""

from experimentation.gui import launch

if __name__ == "__main__":
    raise SystemExit(launch())
