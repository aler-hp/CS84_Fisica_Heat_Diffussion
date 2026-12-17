"""Interfaz de terminal para preflight y ejecucion experimental (I4 V0.4).

Ejemplos:
    python -m experimentation --plan configs/experiment_plan.json --check-only
    python -m experimentation --config configs/baseline.json --output results/baseline
    python -m experimentation --pilot --output results/pilot_real
    python -m experimentation --plan configs/experiment_plan.json --output results/official --official
"""

from __future__ import annotations

import argparse
import copy
import json
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from .configuration import (
    CONFIGS_DIR,
    expand_experiment_plan,
    load_config,
)
from .dependencies import ExperimentDependencies
from .preflight import (
    format_readiness_markdown,
    run_preflight,
    write_readiness_report,
)
from .runner import run_experiment, run_experiment_batch

ROOT = Path(__file__).resolve().parents[2]
FIXTURES_DIR = ROOT / "fixtures"
PILOT_ORDER = (
    "baseline",
    "random_05_seed42",
    "random_30_seed42",
    "ordered_05",
    "ordered_30",
    "grouped_05_seed42",
    "grouped_30_seed42",
)


def _pilot_plan() -> dict[str, Any]:
    plan = copy.deepcopy(load_config(CONFIGS_DIR / "experiment_plan.json"))
    plan["design"] = {
        "baseline": {
            "enabled": True,
            "run_id": "baseline",
            "experiment_id": "baseline",
        },
        "densities": [0.05, 0.30],
        "distributions": [
            {"name": "random", "repetitions": 1, "seeds": [42]},
            {"name": "ordered", "repetitions": 1, "seeds": [None]},
            {"name": "grouped", "repetitions": 1, "seeds": [42]},
        ],
    }
    return plan


def _pilot_configs() -> list[dict[str, Any]]:
    expanded = {config["run_id"]: config for config in expand_experiment_plan(_pilot_plan())}
    return [expanded[run_id] for run_id in PILOT_ORDER]


def _load_mock_dependencies() -> ExperimentDependencies:
    if str(FIXTURES_DIR) not in sys.path:
        sys.path.insert(0, str(FIXTURES_DIR))
    from mock_metrics import MockMetricsTracker
    from mock_simulator import MockHeatSimulator
    from mock_validation import mock_validate_config

    return ExperimentDependencies(
        simulator_cls=MockHeatSimulator,
        tracker_cls=MockMetricsTracker,
        validate_fn=mock_validate_config,
    )


def _is_master_plan(data: Any) -> bool:
    return isinstance(data, Mapping) and "base" in data and "design" in data


def _is_single_config(data: Any) -> bool:
    return (
        isinstance(data, Mapping)
        and "domain" in data
        and "simulation" in data
        and "run_id" in data
    )


def _print_preflight_summary(report: Mapping[str, Any]) -> None:
    summary = report["summary"]
    print(
        f"Preflight: {report['decision']} "
        f"(PASS={summary.get('PASS', 0)}, WARNING={summary.get('WARNING', 0)}, "
        f"FAIL={summary.get('FAIL', 0)}, NOT_CHECKED={summary.get('NOT_CHECKED', 0)})"
    )
    blocking = report.get("blocking_checks", [])
    if blocking:
        print("Bloqueos: " + ", ".join(blocking))


def _write_report(report: Mapping[str, Any], report_dir: Path) -> dict[str, Path]:
    paths = write_readiness_report(report, report_dir)
    print(f"Informe JSON: {paths['json']}")
    print(f"Informe Markdown: {paths['markdown']}")
    return paths


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Preflight y ejecucion experimental I4 V0.4."
    )
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--plan", type=Path, help="Plan maestro JSON (base + design).")
    source.add_argument("--config", type=Path, help="Configuracion individual JSON.")
    source.add_argument(
        "--pilot",
        action="store_true",
        help="Usa el lote piloto de 7 simulaciones definido en V0.2.1.",
    )
    parser.add_argument("--output", type=Path, help="Directorio de resultados de salida.")
    parser.add_argument(
        "--official",
        action="store_true",
        help="Modo oficial: exige dependencias reales y preflight READY.",
    )
    parser.add_argument(
        "--mocks",
        action="store_true",
        help="Modo desarrollo: inyecta explicitamente mocks de fixtures/.",
    )
    parser.add_argument(
        "--check-only",
        action="store_true",
        help="Solo ejecuta el preflight y escribe los informes de preparacion.",
    )
    parser.add_argument(
        "--report-dir",
        type=Path,
        default=ROOT / "results" / "readiness",
        help="Directorio para readiness_report.json y readiness_report.md.",
    )
    parser.add_argument(
        "--results-dir",
        type=Path,
        default=None,
        help="Directorio de resultados existente para comprobaciones de integridad.",
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="Reduce la salida de progreso.",
    )
    return parser.parse_args(argv)


def _load_source_data(args: argparse.Namespace) -> tuple[Any, Any]:
    if args.pilot:
        return _pilot_plan(), None
    if args.config is not None:
        return None, load_config(args.config)
    if args.plan is not None:
        return load_config(args.plan), None
    raise ValueError("Debe indicar --plan, --config o --pilot.")


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)

    if not args.check_only and args.output is None:
        print("Error: --output es obligatorio para ejecutar.", file=sys.stderr)
        return 2
    if args.official and args.mocks:
        print(
            "Error: el modo --official exige dependencias reales; no combine --official con --mocks.",
            file=sys.stderr,
        )
        return 2

    try:
        plan_data, config_data = _load_source_data(args)
    except Exception as exc:  # noqa: BLE001
        print(f"Error al cargar entrada: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2

    if args.check_only:
        try:
            report = run_preflight(
                plan_data,
                config=config_data,
                mode="official",
                use_mocks=bool(args.mocks),
                results_dir=args.results_dir,
                output_dir=args.output,
            )
            _write_report(report, args.report_dir)
            _print_preflight_summary(report)
            return 0 if report["decision"] == "READY" else 1
        except Exception as exc:  # noqa: BLE001
            print(f"Error de preflight: {type(exc).__name__}: {exc}", file=sys.stderr)
            return 2

    if args.official:
        try:
            report = run_preflight(
                plan_data,
                config=config_data,
                mode="official",
                use_mocks=False,
                results_dir=args.results_dir,
                output_dir=args.output,
            )
            _write_report(report, args.report_dir)
            _print_preflight_summary(report)
        except Exception as exc:  # noqa: BLE001
            print(f"Error de preflight: {type(exc).__name__}: {exc}", file=sys.stderr)
            return 2
        if report["decision"] != "READY":
            print(
                "Ejecucion oficial bloqueada: la preparacion experimental es NOT_READY.",
                file=sys.stderr,
            )
            return 1
        try:
            if config_data is not None:
                result = run_experiment(
                    config_data,
                    export_dir=args.output,
                    export_origin="experimental",
                    export_metadata={"official": True, "dataset": "official_single"},
                )
                results = [result]
            else:
                configs = expand_experiment_plan(plan_data)
                results = run_experiment_batch(
                    configs,
                    verbose=not args.quiet,
                    export_dir=args.output,
                    export_origin="experimental",
                    export_metadata={"official": True, "dataset": "official_batch"},
                    progressive_export=True,
                )
        except Exception as exc:  # noqa: BLE001
            print(f"Error de ejecucion oficial: {type(exc).__name__}: {exc}", file=sys.stderr)
            return 1
        completed = all(r["summary"]["status"] == "completed" for r in results)
        return 0 if completed else 1

    # Modo desarrollo
    dependencies = _load_mock_dependencies() if args.mocks else None
    export_origin = "synthetic" if args.mocks else "experimental"
    export_metadata: dict[str, Any] = {
        "development_mode": True,
        "official": False,
        "mocks_explicit": bool(args.mocks),
    }
    if args.pilot:
        export_metadata.update(
            {
                "dataset": "pilot_v0_2_1_real" if not args.mocks else "pilot_v0_2_1_mock",
                "is_definitive": False,
                "notes": (
                    "Lote piloto de integracion de 7 simulaciones (V0.2.1) con "
                    + (
                        "mocks explicitos; resultados provisionales y no cientificos."
                        if args.mocks
                        else "dependencias reales disponibles (I1, I3 y validate_config de I2 parcial); "
                        "I2 sigue pendiente de validacion cientifica completa; no es el lote oficial de 45."
                    )
                ),
            }
        )
    if args.mocks:
        print(
            "ADVERTENCIA: modo desarrollo con mocks explicitos; resultados provisionales (origin=synthetic).",
            file=sys.stderr,
        )
    try:
        if config_data is not None:
            result = run_experiment(
                config_data,
                dependencies=dependencies,
                export_dir=args.output,
                export_origin=export_origin,
                export_metadata=export_metadata,
            )
            results = [result]
        elif args.pilot:
            configs = _pilot_configs()
            results = run_experiment_batch(
                configs,
                dependencies=dependencies,
                verbose=not args.quiet,
                export_dir=args.output,
                export_origin=export_origin,
                export_metadata=export_metadata,
                progressive_export=True,
            )
        elif _is_master_plan(plan_data):
            results = run_experiment_batch(
                plan_data,
                dependencies=dependencies,
                verbose=not args.quiet,
                export_dir=args.output,
                export_origin=export_origin,
                export_metadata=export_metadata,
                progressive_export=True,
            )
        elif _is_single_config(plan_data):
            result = run_experiment(
                plan_data,
                dependencies=dependencies,
                export_dir=args.output,
                export_origin=export_origin,
                export_metadata=export_metadata,
            )
            results = [result]
        else:
            raise ValueError(
                "El archivo --plan no es un plan maestro (base+design) ni una configuracion individual valida."
            )
    except Exception as exc:  # noqa: BLE001
        print(f"Error de ejecucion: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1

    if not args.quiet:
        for result in results:
            summary = result["summary"]
            print(
                f"{summary.get('run_id')}: {summary.get('status')}"
                + (f" - {result['error']}" if result.get("error") else "")
            )
    return 0 if all(r["summary"]["status"] == "completed" for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
