"""Paquete de experimentacion y visualizacion (responsabilidad de I4)."""

from .configuration import (
    DEFAULT_CONFIG_NAME,
    default_config,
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
    export_results,
)
from .gui import launch
from .runner import (
    expand_experiment_plan,
    run_experiment,
    run_experiment_batch,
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
    "expand_experiment_plan",
    "run_experiment",
    "run_experiment_batch",
    "export_results",
    "launch",
    "plot_temperature_slice",
    "animate_temperature",
    "SUMMARY_COLUMNS",
    "TIMESERIES_COLUMNS",
    "SNAPSHOT_KEYS",
]
