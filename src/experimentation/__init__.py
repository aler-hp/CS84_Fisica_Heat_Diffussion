"""Paquete de experimentacion y visualizacion (responsabilidad de I4)."""

from .configuration import (
    DEFAULT_CONFIG_NAME,
    default_config,
    expand_experiment_plan,
    get_default_config,
    get_default_configs,
    load_config,
    load_configuration,
    load_default_config,
    modify_config,
    resize_grid,
    save_config,
    save_configuration,
    set_domain_size,
    set_grid,
    set_grid_shape,
    set_nested_value,
    set_resolution,
    update_config,
    validate_configuration,
)
from .dependencies import (
    ExperimentDependencies,
    default_real_dependencies,
    describe_dependencies,
    resolve_dependencies,
)
from .exporter import (
    SNAPSHOT_KEYS,
    SUMMARY_COLUMNS,
    TIMESERIES_COLUMNS,
    ProgressiveExporter,
    ensure_output_available,
    export_results,
)
from .gui import launch
from .runner import (
    run_experiment,
    run_experiment_batch,
)
from .preflight import (
    format_readiness_markdown,
    is_ready,
    run_preflight,
    write_readiness_report,
)
from .session import ConfigurationError, SimulationSession, base_summary
from .visualization import animate_temperature, plot_temperature_slice

__all__ = [
    "load_config",
    "load_configuration",
    "save_config",
    "save_configuration",
    "get_default_config",
    "get_default_configs",
    "default_config",
    "load_default_config",
    "update_config",
    "modify_config",
    "set_nested_value",
    "set_grid",
    "set_grid_shape",
    "set_resolution",
    "set_domain_size",
    "resize_grid",
    "validate_configuration",
    "DEFAULT_CONFIG_NAME",
    "ExperimentDependencies",
    "resolve_dependencies",
    "default_real_dependencies",
    "describe_dependencies",
    "SimulationSession",
    "ConfigurationError",
    "base_summary",
    "run_preflight",
    "is_ready",
    "format_readiness_markdown",
    "write_readiness_report",
    "expand_experiment_plan",
    "run_experiment",
    "run_experiment_batch",
    "export_results",
    "ProgressiveExporter",
    "ensure_output_available",
    "launch",
    "plot_temperature_slice",
    "animate_temperature",
    "SUMMARY_COLUMNS",
    "TIMESERIES_COLUMNS",
    "SNAPSHOT_KEYS",
]
