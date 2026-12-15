"""Configuracion comun de las pruebas.

Agrega la raiz del repositorio, ``src/`` y ``fixtures/`` al ``sys.path`` para
que las pruebas funcionen tambien sin instalacion editable previa. Con la
instalacion editable (``pip install -e .``) los cinco paquetes de ``src/`` ya
estan disponibles como paquetes de nivel superior.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
FIXTURES = ROOT / "fixtures"

for path in (str(ROOT), str(SRC), str(FIXTURES)):
    if path not in sys.path:
        sys.path.insert(0, path)


@pytest.fixture(scope="session")
def root() -> Path:
    return ROOT


@pytest.fixture(scope="session")
def configs_dir() -> Path:
    return ROOT / "configs"


@pytest.fixture(scope="session")
def fixtures_dir() -> Path:
    return FIXTURES


@pytest.fixture(scope="session")
def contracts_dir() -> Path:
    return ROOT / "contracts"


@pytest.fixture(scope="session")
def load_json():
    def _load(path: Path) -> object:
        return json.loads(Path(path).read_text(encoding="utf-8"))

    return _load


@pytest.fixture(scope="session")
def sample_fields(fixtures_dir: Path) -> dict[str, np.ndarray]:
    with np.load(fixtures_dir / "sample_fields.npz") as data:
        return {key: data[key].copy() for key in data.files}
