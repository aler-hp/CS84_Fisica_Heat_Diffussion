"""Ejecuta el flujo completo de analisis desde linea de comandos."""

from __future__ import annotations

import argparse
from pathlib import Path

from .plots import generate_comparison_plots
from .statistics import calculate_statistics, load_results
from .tables import generate_comparison_tables


def main(argv: list[str] | None = None) -> int:
    """Carga resultados, calcula estadisticas y genera tablas y figuras.

    Parametros
    ----------
    argv:
        Argumentos opcionales de linea de comandos. Si es ``None`` se usan
        los de ``sys.argv``.

    Retorna
    -------
    int
        Codigo de salida del proceso (0 si termina correctamente).
    """
    parser = argparse.ArgumentParser(
        description=(
            "Carga un directorio de resultados, calcula estadisticas y genera "
            "tablas comparativas y graficas."
        )
    )
    parser.add_argument(
        "--results-dir",
        default="fixtures",
        help="Directorio con summary.csv/timeseries.csv o fixture sample_*.",
    )
    parser.add_argument(
        "--output-dir",
        default="results/analysis",
        help="Directorio de salida para tablas y figuras.",
    )
    args = parser.parse_args(argv)

    data = load_results(args.results_dir)
    summary = data["summary"]
    timeseries = data["timeseries"]
    origin = summary.attrs.get("origin")
    origin_label = origin if origin is not None else "desconocido"

    statistics = calculate_statistics(summary)

    output_dir = Path(args.output_dir)
    tables_dir = output_dir / "tables"
    figures_dir = output_dir / "figures"
    tables = generate_comparison_tables(summary, output_dir=tables_dir)
    figures = generate_comparison_plots(summary, timeseries, figures_dir)

    print(f"Origen de los datos: {origin_label}")
    print(f"Escenarios analizados: {len(statistics)}")
    print(f"Tablas generadas: {len(tables)} en {tables_dir}")
    print(f"Figuras generadas: {len(figures)} en {figures_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
