"""Gestion de configuraciones JSON para experimentos individuales (I4).

Este modulo se ocupa exclusivamente de la estructura y de la coherencia
geometrica de la configuracion. La validacion fisica y numerica (estabilidad,
condiciones iniciales, obstaculos, evaluacion) se delega en I2 a traves de
``validate_config`` (real o inyectado).
"""

from __future__ import annotations

import copy
import json
import math
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

import numpy as np

DEFAULT_CONFIG_NAME = "baseline"
DEFAULT_CONFIG_NAMES = ("baseline", "pilot")
CONFIGS_DIR = Path(__file__).resolve().parents[2] / "configs"
ALLOWED_PLAN_DISTRIBUTIONS = ("random", "ordered", "grouped")
STOCHASTIC_DISTRIBUTIONS = ("random", "grouped")


def _to_builtin(value: Any) -> Any:
    """Convierte valores NumPy a tipos nativos serializables en JSON."""
    if isinstance(value, Mapping):
        return {str(key): _to_builtin(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_to_builtin(item) for item in value]
    if isinstance(value, Path):
        return str(value)
    # NumPy solo se importa de forma perezosa para no exigirlo en tiempo de import.
    try:
        import numpy as np

        if isinstance(value, np.ndarray):
            return _to_builtin(value.tolist())
        if isinstance(value, np.generic):
            return _to_builtin(value.item())
    except ImportError:  # pragma: no cover - NumPy es dependencia del proyecto
        pass
    return value


def _require_mapping(config: Any, name: str = "config") -> Mapping[str, Any]:
    if not isinstance(config, Mapping):
        raise TypeError(f"{name} debe ser un diccionario de configuracion.")
    return config


def _validate_path_part(part: str) -> str:
    if not isinstance(part, str) or not part:
        raise ValueError("Las rutas de configuracion deben ser cadenas no vacias.")
    return part


def load_config(path: str | Path) -> dict[str, Any]:
    """Carga una configuracion JSON y retorna un diccionario independiente.

    Raises
    ------
    FileNotFoundError
        Si el archivo no existe.
    ValueError
        Si el contenido JSON no es un objeto.
    """
    config_path = Path(path)
    data = json.loads(config_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"La configuracion en {config_path} debe ser un objeto JSON.")
    return data


def save_config(config: Mapping[str, Any], path: str | Path) -> Path:
    """Guarda una configuracion como JSON UTF-8 sin mutar el original.

    Crea los directorios intermedios si no existen y retorna la ruta escrita.
    """
    _require_mapping(config)
    config_path = Path(path)
    config_path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(
        _to_builtin(copy.deepcopy(dict(config))),
        ensure_ascii=False,
        indent=2,
        allow_nan=False,
    )
    config_path.write_text(payload + "\n", encoding="utf-8")
    return config_path


def get_default_config(name: str = DEFAULT_CONFIG_NAME, *, configs_dir: str | Path | None = None) -> dict[str, Any]:
    """Retorna una copia independiente de una configuracion predeterminada.

    Se reutilizan los archivos de ``configs/`` (``baseline`` por defecto y
    ``pilot`` como configuracion reducida). Cada llamada devuelve un
    diccionario nuevo.
    """
    if not isinstance(name, str) or not name.strip():
        raise ValueError("name debe ser el nombre de una configuracion no vacio.")
    directory = Path(configs_dir) if configs_dir is not None else CONFIGS_DIR
    filename = name if name.endswith(".json") else f"{name}.json"
    candidate = Path(filename)
    path = candidate if candidate.is_absolute() else directory / candidate
    if not path.is_file():
        available = ", ".join(
            sorted(item.stem for item in directory.glob("*.json"))
        )
        raise FileNotFoundError(
            f"No existe la configuracion predeterminada {name!r} en {directory}. "
            f"Disponibles: {available or 'ninguna'}."
        )
    return load_config(path)


def default_config(name: str = DEFAULT_CONFIG_NAME, *, configs_dir: str | Path | None = None) -> dict[str, Any]:
    """Alias de :func:`get_default_config`."""
    return get_default_config(name, configs_dir=configs_dir)


def load_default_config(name: str = DEFAULT_CONFIG_NAME, *, configs_dir: str | Path | None = None) -> dict[str, Any]:
    """Alias de :func:`get_default_config`."""
    return get_default_config(name, configs_dir=configs_dir)


def get_default_configs(*, configs_dir: str | Path | None = None) -> dict[str, dict[str, Any]]:
    """Retorna copias independientes de las configuraciones predeterminadas."""
    return {
        name: get_default_config(name, configs_dir=configs_dir)
        for name in DEFAULT_CONFIG_NAMES
    }


def _set_dotted(target: dict[str, Any], dotted_path: str, value: Any) -> None:
    if not isinstance(dotted_path, str) or not dotted_path.strip():
        raise ValueError("La ruta de configuracion no puede estar vacia.")
    parts = [_validate_path_part(part) for part in dotted_path.split(".")]
    current: dict[str, Any] = target
    for part in parts[:-1]:
        existing = current.get(part)
        if existing is None:
            existing = {}
            current[part] = existing
        elif not isinstance(existing, Mapping):
            raise ValueError(
                f"No se puede anidar en {part!r}: el valor existente no es un objeto."
            )
        else:
            existing = copy.deepcopy(dict(existing))
            current[part] = existing
        current = existing
    current[parts[-1]] = copy.deepcopy(_to_builtin(value))


def _merge_nested(target: dict[str, Any], updates: Mapping[str, Any]) -> None:
    for key, value in updates.items():
        if not isinstance(key, str) or not key:
            raise ValueError("Las claves de configuracion deben ser cadenas no vacias.")
        if isinstance(value, Mapping) and "." not in key and isinstance(target.get(key), Mapping):
            merged = copy.deepcopy(dict(target[key]))
            _merge_nested(merged, value)
            target[key] = merged
        elif "." in key:
            _set_dotted(target, key, value)
        else:
            target[key] = copy.deepcopy(_to_builtin(value))


def update_config(config: Mapping[str, Any], updates: Mapping[str, Any]) -> dict[str, Any]:
    """Retorna una copia de ``config`` con actualizaciones anidadas aplicadas.

    ``updates`` admite rutas con puntos (``{"simulation.dt": 0.0005}``) y
    objetos anidados (``{"simulation": {"dt": 0.0005}}``). La configuracion
    original nunca se modifica.
    """
    _require_mapping(config)
    if not isinstance(updates, Mapping):
        raise TypeError("updates debe ser un diccionario de cambios.")
    result = copy.deepcopy(dict(config))
    _merge_nested(result, updates)
    return result


def modify_config(
    config: Mapping[str, Any],
    updates: Mapping[str, Any] | None = None,
    **kwargs: Any,
) -> dict[str, Any]:
    """Alias flexible de :func:`update_config`.

    Admite ``modify_config(config, {"simulation.dt": ...})`` y kwargs de primer
    nivel como ``modify_config(config, run_id="nuevo")``.
    """
    _require_mapping(config)
    merged: dict[str, Any] = {}
    if updates is not None:
        if not isinstance(updates, Mapping):
            raise TypeError("updates debe ser un diccionario de cambios.")
        merged.update(updates)
    for key, value in kwargs.items():
        merged[key] = value
    return update_config(config, merged)


def set_nested_value(config: Mapping[str, Any], path: str, value: Any) -> dict[str, Any]:
    """Retorna una copia de ``config`` con una ruta anidada modificada."""
    return update_config(config, {path: value})


def _validate_grid_shape(grid_shape: Sequence[int]) -> list[int]:
    if isinstance(grid_shape, (str, bytes)) or not isinstance(grid_shape, Sequence):
        raise ValueError("grid_shape debe ser una secuencia de tres enteros positivos.")
    if len(grid_shape) != 3:
        raise ValueError("grid_shape debe tener tres dimensiones (nx, ny, nz).")
    result: list[int] = []
    for value in grid_shape:
        if isinstance(value, bool) or int(value) != value or int(value) <= 0:
            raise ValueError("Cada dimension de grid_shape debe ser un entero positivo.")
        result.append(int(value))
    return result


def _validate_positive_vector(values: Sequence[float], name: str) -> list[float]:
    if isinstance(values, (str, bytes)) or not isinstance(values, Sequence):
        raise ValueError(f"{name} debe ser una secuencia de tres numeros positivos.")
    if len(values) != 3:
        raise ValueError(f"{name} debe tener tres componentes.")
    result: list[float] = []
    for value in values:
        if isinstance(value, bool):
            raise ValueError(f"{name} debe contener numeros finitos positivos.")
        try:
            number = float(value)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{name} debe contener numeros finitos positivos.") from exc
        if not math.isfinite(number) or number <= 0.0:
            raise ValueError(f"{name} debe contener numeros finitos positivos.")
        result.append(number)
    return result


def _current_spacing(config: Mapping[str, Any]) -> float:
    try:
        domain = config["domain"]
        grid = _validate_grid_shape(domain["grid_shape"])
        sizes = _validate_positive_vector(domain["domain_size"], "domain_size")
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError(
            "La configuracion necesita domain.grid_shape y domain.domain_size "
            "validos para derivar el paso espacial."
        ) from exc
    spacings = [size / count for size, count in zip(sizes, grid)]
    if not all(
        math.isclose(value, spacings[0], rel_tol=1e-9, abs_tol=1e-12)
        for value in spacings
    ):
        raise ValueError(
            "Las celdas actuales no son cubicas; indique dx o domain_size "
            "explicitamente al cambiar la malla."
        )
    return spacings[0]


def _apply_grid_shape_from_args(
    grid_shape: Sequence[int] | None,
    nx: int | None,
    ny: int | None,
    nz: int | None,
    existing: Sequence[int],
) -> list[int]:
    axis_args = (nx, ny, nz)
    if grid_shape is not None:
        if any(value is not None for value in axis_args):
            raise ValueError("Use grid_shape o nx/ny/nz, no ambos.")
        return _validate_grid_shape(grid_shape)
    if any(value is not None for value in axis_args):
        values = [
            existing[index] if value is None else value
            for index, value in enumerate(axis_args)
        ]
        return _validate_grid_shape(values)
    return _validate_grid_shape(existing)


def set_grid(
    config: Mapping[str, Any],
    grid_shape: Sequence[int] | None = None,
    *,
    dx: float | None = None,
    domain_size: Sequence[float] | None = None,
    nx: int | None = None,
    ny: int | None = None,
    nz: int | None = None,
) -> dict[str, Any]:
    """Retorna una copia con una malla rectangular coherente con celdas cubicas.

    - Si se indica ``dx`` (o se conserva el ``dx`` actual), las dimensiones
      fisicas se derivan como ``domain_size[i] = grid_shape[i] * dx``.
    - Si se indica ``domain_size``, se exige que ``domain_size / grid_shape``
      sea igual en los tres ejes (celdas cubicas); ``dx`` opcional debe
      coincidir con ese paso.
    - Se admiten dimensiones independientes ``Nx``, ``Ny`` y ``Nz``.
    """
    _require_mapping(config)
    result = copy.deepcopy(dict(config))
    domain = result.get("domain")
    if not isinstance(domain, Mapping):
        raise ValueError("La configuracion no contiene la seccion 'domain'.")
    domain = copy.deepcopy(dict(domain))
    existing_grid_raw = domain.get("grid_shape")
    if existing_grid_raw is None:
        existing_grid = [25, 25, 25] if grid_shape is None else _validate_grid_shape(grid_shape)
    else:
        existing_grid = _validate_grid_shape(existing_grid_raw)
    new_grid = _apply_grid_shape_from_args(
        grid_shape, nx, ny, nz, existing_grid
    )

    if domain_size is not None:
        new_size = _validate_positive_vector(domain_size, "domain_size")
        spacings = [size / count for size, count in zip(new_size, new_grid)]
        if not all(
            math.isclose(value, spacings[0], rel_tol=1e-9, abs_tol=1e-12)
            for value in spacings
        ):
            raise ValueError(
                "domain_size y grid_shape deben producir celdas cubicas "
                f"(dx={spacings[0]:.6g}, dy={spacings[1]:.6g}, dz={spacings[2]:.6g})."
            )
        if dx is not None:
            spacing = float(dx)
            if not math.isfinite(spacing) or spacing <= 0.0:
                raise ValueError("dx debe ser un numero finito positivo.")
            if not math.isclose(spacing, spacings[0], rel_tol=1e-9, abs_tol=1e-12):
                raise ValueError(
                    "dx no coincide con domain_size / grid_shape "
                    f"({spacing:.6g} != {spacings[0]:.6g})."
                )
    else:
        if dx is not None:
            spacing = float(dx)
            if not math.isfinite(spacing) or spacing <= 0.0:
                raise ValueError("dx debe ser un numero finito positivo.")
        else:
            spacing = _current_spacing(result)
        new_size = [count * spacing for count in new_grid]

    domain["grid_shape"] = new_grid
    domain["domain_size"] = new_size
    result["domain"] = domain
    return result


def set_grid_shape(
    config: Mapping[str, Any],
    grid_shape: Sequence[int],
    *,
    dx: float | None = None,
) -> dict[str, Any]:
    """Alias de :func:`set_grid` para fijar ``grid_shape`` conservando ``dx``."""
    return set_grid(config, grid_shape=grid_shape, dx=dx)


def set_resolution(
    config: Mapping[str, Any],
    nx: int | None = None,
    ny: int | None = None,
    nz: int | None = None,
    *,
    dx: float | None = None,
    grid_shape: Sequence[int] | None = None,
) -> dict[str, Any]:
    """Atajo de :func:`set_grid` para fijar la resolucion ``Nx, Ny, Nz``."""
    return set_grid(config, grid_shape=grid_shape, dx=dx, nx=nx, ny=ny, nz=nz)


# Alias en ingles habitual en el resto de interfaces.
load_configuration = load_config
save_configuration = save_config


def set_domain_size(
    config: Mapping[str, Any],
    domain_size: Sequence[float],
    *,
    grid_shape: Sequence[int] | None = None,
    dx: float | None = None,
) -> dict[str, Any]:
    """Atajo de :func:`set_grid` para fijar el tamano fisico del dominio."""
    return set_grid(config, grid_shape=grid_shape, dx=dx, domain_size=domain_size)


def resize_grid(
    config: Mapping[str, Any],
    nx: int,
    ny: int,
    nz: int,
    *,
    dx: float | None = None,
) -> dict[str, Any]:
    """Alias de :func:`set_resolution`."""
    return set_resolution(config, nx=nx, ny=ny, nz=nz, dx=dx)


def set_hot_region_cells(
    config: Mapping[str, Any],
    nx_cells: int,
    ny_cells: int,
    nz_cells: int,
) -> dict[str, Any]:
    """Retorna una copia con la región caliente definida en celdas.

    Las dimensiones físicas se derivan del paso espacial existente
    (``domain_size / grid_shape``) reutilizando ``hot_region_size`` en metros.
    Los tres tamaños deben ser enteros positivos que no excedan la malla.
    """
    _require_mapping(config)
    domain = config.get("domain")
    if not isinstance(domain, Mapping):
        raise ValueError("La configuracion no contiene la seccion 'domain'.")
    try:
        grid = _validate_grid_shape(domain["grid_shape"])
        spacing = _current_spacing(config)
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError(
            "La configuracion necesita domain.grid_shape y domain.domain_size "
            "validos para derivar el paso espacial."
        ) from exc
    cells: list[int] = []
    for name, value in (("X", nx_cells), ("Y", ny_cells), ("Z", nz_cells)):
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, np.integer))
            or int(value) <= 0
        ):
            raise ValueError(
                f"El tamaño {name} de la región caliente debe ser un entero positivo."
            )
        cells.append(int(value))
    if any(count > limit for count, limit in zip(cells, grid)):
        raise ValueError(
            "La región caliente no puede exceder las dimensiones de la malla "
            f"(celdas={cells}, malla={grid})."
        )
    result = copy.deepcopy(dict(config))
    initial = result.get("initial_conditions")
    if not isinstance(initial, Mapping):
        raise ValueError(
            "La configuracion no contiene la seccion 'initial_conditions'."
        )
    initial_copy = copy.deepcopy(dict(initial))
    initial_copy["hot_region_size"] = [count * spacing for count in cells]
    result["initial_conditions"] = initial_copy
    return result


def set_maintain_hot_temperature(
    config: Mapping[str, Any], enabled: bool
) -> dict[str, Any]:
    """Retorna una copia con la fuente térmica permanente activada/desactivada."""
    _require_mapping(config)
    if not isinstance(enabled, (bool, np.bool_)):
        raise ValueError("maintain_hot_temperature debe ser booleano.")
    result = copy.deepcopy(dict(config))
    initial = result.get("initial_conditions")
    if not isinstance(initial, Mapping):
        raise ValueError(
            "La configuracion no contiene la seccion 'initial_conditions'."
        )
    initial_copy = copy.deepcopy(dict(initial))
    initial_copy["maintain_hot_temperature"] = bool(enabled)
    result["initial_conditions"] = initial_copy
    return result


def _ordered_config(config: Mapping[str, Any]) -> dict[str, Any]:
    """Ordena las claves de una configuracion segun el contrato de entrada."""
    order = [
        "schema_version",
        "experiment_id",
        "run_id",
        "domain",
        "physics",
        "simulation",
        "initial_conditions",
        "obstacles",
        "evaluation",
    ]
    ordered = {key: copy.deepcopy(config[key]) for key in order if key in config}
    for key, value in config.items():
        if key not in ordered:
            ordered[key] = copy.deepcopy(value)
    return ordered


def _density_label(density: float) -> str:
    percentage = density * 100.0
    if abs(percentage - round(percentage)) < 1e-9:
        return f"{int(round(percentage)):02d}"
    return f"{percentage:g}".replace(".", "p")


def expand_experiment_plan(plan: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Expande dinamicamente un plan maestro en configuraciones individuales.

    El plan debe contener ``base`` y ``design`` (ver
    ``configs/experiment_plan.json``). ``design`` puede incluir ``baseline``,
    ``densities`` y ``distributions`` con ``name``, ``repetitions`` y
    ``seeds``; no hay configuraciones codificadas de forma fija, por lo que se
    admiten planes reducidos o personalizados.

    Para el plan maestro se generan exactamente ``1 + 4 * (5 + 1 + 5) = 45``
    configuraciones individuales en 13 escenarios: caso base sin obstaculos,
    densidades ``0.05/0.10/0.20/0.30`` con ``random`` (5 semillas 42-46),
    ``ordered`` (determinista, sin semilla) y ``grouped`` (5 semillas 42-46).

    Cada configuracion es una copia profunda independiente con la estructura
    de ``contracts/input_example.json``; el plan original nunca se modifica.

    Raises
    ------
    TypeError
        Si ``plan`` no es un diccionario.
    ValueError
        Si faltan secciones, una distribucion no es valida, las repeticiones
        no coinciden con las semillas o los ``run_id`` se repiten.
    """
    if not isinstance(plan, Mapping):
        raise TypeError("plan debe ser un diccionario.")
    base = plan.get("base")
    design = plan.get("design")
    if not isinstance(base, Mapping) or not isinstance(design, Mapping):
        raise ValueError("El plan debe contener los objetos 'base' y 'design'.")

    base_config = copy.deepcopy(dict(base))
    if "domain" not in base_config or "initial_conditions" not in base_config:
        raise ValueError("'base' debe incluir al menos domain e initial_conditions.")
    protect_hot = bool(
        base_config.get("obstacles", {}).get("protect_hot_region", True)
    )
    base_experiment_id = str(base_config.get("experiment_id", "factorial"))

    configs: list[dict[str, Any]] = []

    baseline = design.get("baseline", {})
    if not isinstance(baseline, Mapping):
        raise ValueError("'design.baseline' debe ser un objeto.")
    if baseline.get("enabled", True):
        config = copy.deepcopy(base_config)
        config["experiment_id"] = str(
            baseline.get("experiment_id", "baseline")
        )
        config["run_id"] = str(baseline.get("run_id", "baseline"))
        config["obstacles"] = {
            "distribution": "none",
            "density": 0.0,
            "seed": None,
            "protect_hot_region": protect_hot,
        }
        configs.append(_ordered_config(config))

    densities = design.get("densities", [])
    distributions = design.get("distributions", [])
    if not isinstance(densities, Sequence) or isinstance(densities, (str, bytes)):
        raise ValueError("'design.densities' debe ser una lista.")
    if not isinstance(distributions, Sequence) or isinstance(
        distributions, (str, bytes)
    ):
        raise ValueError("'design.distributions' debe ser una lista.")

    for density_raw in densities:
        if isinstance(density_raw, bool) or not isinstance(
            density_raw, (int, float, np.number)
        ):
            raise ValueError("Cada densidad debe ser numerica.")
        density = float(density_raw)
        if not 0.0 <= density <= 1.0:
            raise ValueError("Las densidades deben ser fracciones en [0, 1].")
        label = _density_label(density)

        for spec in distributions:
            if not isinstance(spec, Mapping):
                raise ValueError("Cada distribucion debe ser un objeto.")
            name = str(spec.get("name", ""))
            if name not in ALLOWED_PLAN_DISTRIBUTIONS:
                raise ValueError(
                    f"Distribucion no soportada en el plan: {name!r}."
                )
            seeds = spec.get("seeds")
            repetitions = spec.get(
                "repetitions", len(seeds) if seeds is not None else None
            )
            if seeds is None:
                if name == "ordered":
                    if not isinstance(repetitions, int) or repetitions < 1:
                        raise ValueError(
                            "La distribucion 'ordered' requiere repetitions >= 1."
                        )
                    seeds = [None] * repetitions
                else:
                    raise ValueError(
                        f"La distribucion '{name}' requiere una lista 'seeds'."
                    )
            if not isinstance(seeds, Sequence) or isinstance(seeds, (str, bytes)):
                raise ValueError("'seeds' debe ser una lista.")
            if repetitions is None:
                repetitions = len(seeds)
            if (
                isinstance(repetitions, bool)
                or not isinstance(repetitions, int)
                or repetitions != len(seeds)
            ):
                raise ValueError(
                    f"'{name}': repetitions ({repetitions!r}) debe coincidir "
                    f"con el numero de semillas ({len(seeds)})."
                )

            for seed in seeds:
                if name in STOCHASTIC_DISTRIBUTIONS:
                    if seed is None or isinstance(seed, bool) or not isinstance(
                        seed, (int, np.integer)
                    ):
                        raise ValueError(
                            f"La distribucion '{name}' requiere semillas enteras."
                        )
                    seed_value: int | None = int(seed)
                    run_id = f"{name}_{label}_seed{seed_value}"
                else:
                    if seed is not None and (
                        isinstance(seed, bool)
                        or not isinstance(seed, (int, np.integer))
                    ):
                        raise ValueError(
                            "La semilla de 'ordered' debe ser null o entera."
                        )
                    seed_value = None if seed is None else int(seed)
                    run_id = (
                        f"{name}_{label}"
                        if seed_value is None
                        else f"{name}_{label}_seed{seed_value}"
                    )
                config = copy.deepcopy(base_config)
                config["experiment_id"] = base_experiment_id
                config["run_id"] = run_id
                config["obstacles"] = {
                    "distribution": name,
                    "density": density,
                    "seed": seed_value,
                    "protect_hot_region": protect_hot,
                }
                configs.append(_ordered_config(config))

    run_ids = [config["run_id"] for config in configs]
    if len(set(run_ids)) != len(run_ids):
        raise ValueError(
            "El plan genera run_id duplicados; revise densidades y semillas."
        )
    return configs


def validate_configuration(
    config: Mapping[str, Any],
    validate_fn: Callable[[Mapping[str, Any]], Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """Delega la validacion fisica/numerica en I2 (``validate_config``).

    Si no se inyecta ``validate_fn`` se usa de forma perezosa la implementacion
    real de ``validation.verification.validate_config``. Nunca replica reglas
    fisicas en este modulo.
    """
    _require_mapping(config)
    if validate_fn is None:
        from validation.verification import validate_config as validate_fn
    result = validate_fn(copy.deepcopy(dict(config)))
    if not isinstance(result, Mapping):
        raise TypeError("validate_fn debe retornar un diccionario de validacion.")
    return dict(result)
