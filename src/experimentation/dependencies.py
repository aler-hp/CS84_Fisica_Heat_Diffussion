"""Seleccion explicita y centralizada de dependencias reales o provisionales.

Los componentes por defecto son las implementaciones reales de I1, I2 e I3 y se
importan de forma perezosa. Los mocks de ``fixtures/`` nunca se importan desde
``src/``: deben inyectarse explicitamente mediante ``dependencies=`` o mediante
los argumentos compatibles ``simulator_cls``, ``tracker_cls`` y ``validate_fn``.

Se permite combinar componentes reales y provisionales (por ejemplo, simulador
real de I1 con tracker mock de I3 para probar la orquestacion).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

COMPONENT_ALIASES: dict[str, str] = {
    "simulator_cls": "simulator_cls",
    "simulator": "simulator_cls",
    "tracker_cls": "tracker_cls",
    "tracker": "tracker_cls",
    "validate_fn": "validate_fn",
    "validator": "validate_fn",
    "validation": "validate_fn",
}


def _component_module(component: Any) -> str:
    if component is None:
        return ""
    module = getattr(component, "__module__", "") or ""
    if isinstance(component, type) and not module:
        module = getattr(type(component), "__module__", "") or ""
    return str(module)


def _component_name(component: Any) -> str:
    if component is None:
        return ""
    return str(
        getattr(component, "__qualname__", None)
        or getattr(component, "__name__", None)
        or type(component).__name__
    )


def _classify_component(component: Any, role: str) -> str:
    """Clasifica un componente como real, provisional o inyectado."""
    if component is None:
        return "missing"
    module = _component_module(component).lower()
    name = _component_name(component).lower()
    module_parts = module.split(".")
    if (
        module.startswith("fixtures")
        or "fixtures" in module_parts
        or module.startswith("mock_")
        or "mock_" in module
        or name.startswith("mock")
        or "mock" in name
    ):
        return "provisional"
    expected_prefix = {
        "simulator": "simulation",
        "tracker": "metrics",
        "validator": "validation",
    }[role]
    if module_parts and module_parts[0] == expected_prefix:
        return "real"
    return "injected"


def _describe_component(component: Any) -> str | None:
    if component is None:
        return None
    module = _component_module(component)
    name = _component_name(component)
    return f"{module}.{name}" if module else name


def _load_real_component(role: str) -> Any:
    if role == "simulator":
        from simulation.simulator import HeatSimulator

        return HeatSimulator
    if role == "tracker":
        from metrics.tracker import MetricsTracker

        return MetricsTracker
    if role == "validator":
        from validation.verification import validate_config

        return validate_config
    raise ValueError(f"Rol de dependencia desconocido: {role!r}.")


@dataclass(frozen=True)
class ExperimentDependencies:
    """Conjunto resuelto de componentes inyectables de una ejecucion.

    Cualquier campo ``None`` se completa con la implementacion real al pasar
    por :func:`resolve_dependencies`.
    """

    simulator_cls: Any = None
    tracker_cls: Any = None
    validate_fn: Any = None
    origins: Mapping[str, str] = field(default_factory=dict)
    modules: Mapping[str, str | None] = field(default_factory=dict)

    @property
    def component_origins(self) -> dict[str, str]:
        """Origen por rol: ``simulation``/``metrics``/``validation``."""
        origins = dict(self.origins)
        if not origins:
            return {
                "simulation": _classify_component(self.simulator_cls, "simulator"),
                "metrics": _classify_component(self.tracker_cls, "tracker"),
                "validation": _classify_component(self.validate_fn, "validator"),
            }
        return {key: str(value) for key, value in origins.items()}

    @property
    def uses_provisional(self) -> bool:
        """``True`` si al menos un mock/provisional fue inyectado."""
        return "provisional" in self.component_origins.values()

    @property
    def is_provisional(self) -> bool:
        """Alias de :attr:`uses_provisional`."""
        return self.uses_provisional

    @property
    def all_real(self) -> bool:
        return all(value == "real" for value in self.component_origins.values())

    def describe(self) -> dict[str, Any]:
        """Describe componentes, modulos y origen para trazabilidad."""
        origins = self.component_origins
        modules = dict(self.modules) if self.modules else {
            "simulation": _describe_component(self.simulator_cls),
            "metrics": _describe_component(self.tracker_cls),
            "validation": _describe_component(self.validate_fn),
        }
        return {
            "components": {
                "simulation": modules.get("simulation"),
                "metrics": modules.get("metrics"),
                "validation": modules.get("validation"),
            },
            "origins": origins,
            "uses_provisional": self.uses_provisional,
            "is_provisional": self.uses_provisional,
            "all_real": self.all_real,
        }


def _build_resolved(
    simulator_cls: Any,
    tracker_cls: Any,
    validate_fn: Any,
) -> ExperimentDependencies:
    missing = [
        role
        for role, component in (
            ("simulation", simulator_cls),
            ("metrics", tracker_cls),
            ("validation", validate_fn),
        )
        if component is None
    ]
    if missing:
        raise RuntimeError(
            "No se pudieron resolver dependencias para: " + ", ".join(missing)
        )
    origins = {
        "simulation": _classify_component(simulator_cls, "simulator"),
        "metrics": _classify_component(tracker_cls, "tracker"),
        "validation": _classify_component(validate_fn, "validator"),
    }
    modules = {
        "simulation": _describe_component(simulator_cls),
        "metrics": _describe_component(tracker_cls),
        "validation": _describe_component(validate_fn),
    }
    return ExperimentDependencies(
        simulator_cls=simulator_cls,
        tracker_cls=tracker_cls,
        validate_fn=validate_fn,
        origins=origins,
        modules=modules,
    )


def _merge_component(role: str, current: Any, override: Any) -> Any:
    if override is not None:
        return override
    if current is not None:
        return current
    return _load_real_component(role)


def resolve_dependencies(
    dependencies: ExperimentDependencies | Mapping[str, Any] | None = None,
    *,
    simulator_cls: Any = None,
    tracker_cls: Any = None,
    validate_fn: Any = None,
) -> ExperimentDependencies:
    """Resuelve componentes reales/provisionales de forma explicita.

    Acepta un :class:`ExperimentDependencies`, un diccionario con claves
    ``simulator``/``simulator_cls``, ``tracker``/``tracker_cls`` y
    ``validator``/``validate_fn``/``validation``, o ``None`` para usar todos
    los componentes reales. Tambien admite los argumentos de palabra clave
    historicos de ``run_experiment``.

    Los componentes omitidos o ``None`` usan la implementacion real. No se
    sustituyen errores de ejecucion por mocks de forma automatica.
    """
    if dependencies is not None:
        if any(value is not None for value in (simulator_cls, tracker_cls, validate_fn)):
            raise ValueError(
                "Proporcione 'dependencies' o los argumentos simulator_cls/"
                "tracker_cls/validate_fn, no ambos."
            )
        if isinstance(dependencies, ExperimentDependencies):
            current_sim = dependencies.simulator_cls
            current_tracker = dependencies.tracker_cls
            current_validate = dependencies.validate_fn
        elif isinstance(dependencies, Mapping):
            mapped: dict[str, Any] = {}
            for key, value in dependencies.items():
                if not isinstance(key, str) or key not in COMPONENT_ALIASES:
                    raise ValueError(f"Clave de dependencia no reconocida: {key!r}.")
                canonical = COMPONENT_ALIASES[key]
                if canonical in mapped and mapped[canonical] is not None:
                    raise ValueError(
                        f"Dependencia duplicada para {canonical!r}."
                    )
                mapped[canonical] = value
            current_sim = mapped.get("simulator_cls")
            current_tracker = mapped.get("tracker_cls")
            current_validate = mapped.get("validate_fn")
        else:
            raise TypeError(
                "dependencies debe ser ExperimentDependencies, un diccionario o None."
            )
    else:
        current_sim = None
        current_tracker = None
        current_validate = None

    resolved_sim = _merge_component("simulator", current_sim, simulator_cls)
    resolved_tracker = _merge_component("tracker", current_tracker, tracker_cls)
    resolved_validate = _merge_component("validator", current_validate, validate_fn)
    return _build_resolved(resolved_sim, resolved_tracker, resolved_validate)


def default_real_dependencies() -> ExperimentDependencies:
    """Retorna explicitamente el conjunto de componentes reales de I1-I3."""
    return resolve_dependencies(None)


def describe_dependencies(
    dependencies: ExperimentDependencies | Mapping[str, Any] | None = None,
    **overrides: Any,
) -> dict[str, Any]:
    """Atajo para obtener la descripcion de un conjunto de dependencias."""
    return resolve_dependencies(dependencies, **overrides).describe()
