"""Generacion de graficas comparativas para informes y exposiciones.

Se usa el backend no interactivo ``Agg`` para que la generacion de figuras
funcione en pruebas y servidores sin pantalla. Las figuras se guardan a
250 dpi con etiquetas y titulos en espanol y unidades del contrato de salida.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg", force=True)

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from .statistics import _completed_mask, calculate_statistics  # noqa: E402

_DPI = 250
_DISTRIBUTION_ORDER = ("none", "random", "ordered", "grouped")
_DISTRIBUTION_RANK = {"none": 0, "random": 1, "ordered": 2, "grouped": 3}
_DISTRIBUTION_COLORS = {
    "none": "#111111",
    "random": "#1f77b4",
    "ordered": "#2ca02c",
    "grouped": "#d62728",
}
_DISTRIBUTION_MARKERS = {
    "none": "o",
    "random": "o",
    "ordered": "s",
    "grouped": "^",
}
_DISTRIBUTION_LINESTYLES = {
    "none": "-",
    "random": "-",
    "ordered": "--",
    "grouped": ":",
}
_FIGURE_NAMES = (
    "01_varianza_temporal.png",
    "02_varianza_normalizada_temporal.png",
    "03_gradiente_termico_temporal.png",
    "04_tiempo_homogenizacion_vs_densidad.png",
    "05_difusividad_efectiva_vs_densidad.png",
    "06_comparacion_distribuciones.png",
    "07_proporcion_homogenizadas.png",
)


def _origin_label(summary: pd.DataFrame, timeseries: pd.DataFrame) -> str | None:
    for frame in (summary, timeseries):
        attrs = getattr(frame, "attrs", {})
        origin = attrs.get("origin")
        if origin in {"synthetic", "experimental"}:
            return str(origin)
    return None


def _add_origin_note(
    fig: plt.Figure,
    summary: pd.DataFrame,
    timeseries: pd.DataFrame,
) -> None:
    if _origin_label(summary, timeseries) == "synthetic":
        fig.text(
            0.995,
            0.006,
            "Datos sintéticos (fixtures) - no son evidencia física",
            ha="right",
            va="bottom",
            fontsize=7,
            color="#666666",
            alpha=0.8,
        )


def _save(fig: plt.Figure, path: Path) -> Path:
    fig.savefig(path, dpi=_DPI, bbox_inches="tight", facecolor=fig.get_facecolor())
    plt.close(fig)
    return path


def _empty_axis(ax: plt.Axes, message: str = "Sin datos disponibles") -> None:
    ax.text(
        0.5,
        0.5,
        message,
        ha="center",
        va="center",
        transform=ax.transAxes,
        fontsize=10,
        color="#555555",
    )


def _style_axis(ax: plt.Axes, title: str, xlabel: str, ylabel: str) -> None:
    ax.set_title(title, fontsize=11)
    ax.set_xlabel(xlabel, fontsize=9)
    ax.set_ylabel(ylabel, fontsize=9)
    ax.grid(True, alpha=0.25, linewidth=0.6)
    ax.set_facecolor("white")
    ax.tick_params(labelsize=8)


def _maybe_log_scale(ax: plt.Axes, arrays: list[np.ndarray]) -> None:
    values = []
    for array in arrays:
        data = np.asarray(array, dtype=float).ravel()
        values.append(data[np.isfinite(data)])
    if not values:
        return
    joined = np.concatenate(values)
    if joined.size == 0:
        return
    if np.all(joined > 0) and joined.max() / joined.min() > 1e3:
        ax.set_yscale("log")


def _density_linestyle(density: float, densities: list[float]) -> str:
    styles = ["-", "--", "-.", ":"]
    if not densities:
        return "-"
    if len(densities) == 1:
        index = 0
    else:
        index = densities.index(density) if density in densities else 0
    return styles[index % len(styles)]


def _prepare_temporal(
    timeseries: pd.DataFrame,
    summary: pd.DataFrame,
    value_column: str,
    completed_runs: set[str],
    normalize: bool = False,
) -> pd.DataFrame:
    empty = pd.DataFrame(
        columns=["distribution", "density_requested", "time", "value"]
    )
    needed = {"run_id", "time", value_column}
    if not needed.issubset(timeseries.columns):
        return empty
    ts = timeseries[timeseries["run_id"].isin(completed_runs)].copy()
    if ts.empty:
        return empty

    meta_columns = ["run_id", "distribution", "density_requested"]
    if "initial_variance" in summary.columns:
        meta_columns.append("initial_variance")
    merged = ts.merge(summary[meta_columns], on="run_id", how="inner")
    if merged.empty:
        return empty

    merged["time"] = pd.to_numeric(merged["time"], errors="coerce")
    merged[value_column] = pd.to_numeric(merged[value_column], errors="coerce")
    merged["density_requested"] = pd.to_numeric(
        merged["density_requested"], errors="coerce"
    )

    first_variance = (
        timeseries.sort_values(["run_id", "time"])
        .groupby("run_id")["temperature_variance"]
        .first()
    )
    if "initial_variance" in merged.columns:
        initial = pd.to_numeric(merged["initial_variance"], errors="coerce")
    else:
        initial = pd.Series(np.nan, index=merged.index)
    fallback = merged["run_id"].map(first_variance)
    initial = initial.where(np.isfinite(initial) & (initial > 0), fallback)

    if normalize:
        with np.errstate(divide="ignore", invalid="ignore"):
            merged["value"] = merged[value_column] / initial
    else:
        merged["value"] = merged[value_column]

    merged = merged[np.isfinite(merged["time"]) & np.isfinite(merged["value"])]
    if merged.empty:
        return empty
    return (
        merged.groupby(
            ["distribution", "density_requested", "time"], dropna=False
        )["value"]
        .mean()
        .reset_index()
    )


def _plot_temporal(
    ax: plt.Axes,
    reduced: pd.DataFrame,
    title: str,
    ylabel: str,
) -> None:
    if reduced.empty:
        _empty_axis(ax)
        _style_axis(ax, title, "Tiempo (s)", ylabel)
        return
    pairs = reduced[["distribution", "density_requested"]].drop_duplicates().copy()
    pairs["_rank"] = (
        pairs["distribution"].astype(str).map(_DISTRIBUTION_RANK).fillna(9)
    )
    pairs = pairs.sort_values(["_rank", "density_requested"])
    densities = sorted(
        {
            float(value)
            for value in pairs["density_requested"].dropna()
            if float(value) > 0
        }
    )
    plotted: list[np.ndarray] = []
    for _, pair in pairs.iterrows():
        distribution = str(pair["distribution"])
        density = pair["density_requested"]
        mask = reduced["distribution"].astype(str).eq(distribution)
        if pd.isna(density):
            mask &= reduced["density_requested"].isna()
            density_label = "NaN"
        else:
            mask &= np.isclose(
                pd.to_numeric(reduced["density_requested"], errors="coerce"),
                float(density),
            )
            density_label = f"{float(density):g}"
        sub = reduced[mask].sort_values("time")
        if sub.empty:
            continue
        color = _DISTRIBUTION_COLORS.get(distribution, "#1f77b4")
        if distribution == "none" or pd.isna(density):
            linestyle = "-"
        else:
            linestyle = _density_linestyle(float(density), densities)
        label = f"{distribution} (dens={density_label})"
        ax.plot(
            sub["time"].to_numpy(),
            sub["value"].to_numpy(),
            color=color,
            linestyle=linestyle,
            linewidth=1.5 if distribution == "none" else 1.3,
            label=label,
            alpha=0.9,
        )
        plotted.append(sub["value"].to_numpy())
    if ax.lines:
        ax.legend(
            title="Distribución (densidad)",
            fontsize=6.5,
            title_fontsize=7,
            ncol=2,
            loc="best",
            framealpha=0.85,
        )
    _style_axis(ax, title, "Tiempo (s)", ylabel)
    _maybe_log_scale(ax, plotted)


def _plot_metric_vs_density(
    ax: plt.Axes,
    stats: pd.DataFrame,
    metric: str,
    title: str,
    ylabel: str,
) -> None:
    mean_column = f"{metric}_mean"
    std_column = f"{metric}_std"
    if stats.empty or mean_column not in stats.columns:
        _empty_axis(ax)
        _style_axis(ax, title, "Densidad solicitada (fracción)", ylabel)
        return
    present = [
        distribution
        for distribution in _DISTRIBUTION_ORDER
        if distribution in set(stats["distribution"].astype(str))
    ]
    drew = False
    for distribution in present:
        sub = stats[stats["distribution"].astype(str).eq(distribution)].copy()
        sub["density_requested"] = pd.to_numeric(
            sub["density_requested"], errors="coerce"
        )
        sub[mean_column] = pd.to_numeric(sub[mean_column], errors="coerce")
        if std_column in sub.columns:
            sub[std_column] = pd.to_numeric(sub[std_column], errors="coerce")
        good = np.isfinite(sub["density_requested"]) & np.isfinite(sub[mean_column])
        sub = sub[good].sort_values("density_requested")
        if sub.empty:
            continue
        x = sub["density_requested"].to_numpy(dtype=float)
        y = sub[mean_column].to_numpy(dtype=float)
        yerr = None
        if distribution != "ordered" and std_column in sub.columns:
            err = sub[std_column].to_numpy(dtype=float)
            err = np.where(np.isfinite(err), err, 0.0)
            if np.any(err > 0):
                yerr = err
        ax.errorbar(
            x,
            y,
            yerr=yerr,
            fmt=_DISTRIBUTION_MARKERS.get(distribution, "o")
            + _DISTRIBUTION_LINESTYLES.get(distribution, "-"),
            color=_DISTRIBUTION_COLORS.get(distribution, "#1f77b4"),
            label=distribution,
            capsize=3,
            linewidth=1.4,
            markersize=5,
        )
        drew = True
    if drew:
        ax.legend(fontsize=8, loc="best", framealpha=0.85)
    else:
        _empty_axis(ax)
    _style_axis(ax, title, "Densidad solicitada (fracción)", ylabel)


def _distribution_list(stats: pd.DataFrame) -> list[str]:
    present = set(stats["distribution"].astype(str))
    positive = [
        distribution
        for distribution in _DISTRIBUTION_ORDER
        if distribution != "none" and distribution in present
    ]
    if positive:
        return positive
    return [
        distribution
        for distribution in _DISTRIBUTION_ORDER
        if distribution in present
    ]


def _plot_distribution_comparison(ax: plt.Axes, stats: pd.DataFrame) -> None:
    title = "Comparación entre distribuciones: varianza final media"
    ylabel = "Varianza final media (K²)"
    xlabel = "Densidad solicitada (fracción)"
    if stats.empty or "final_variance_mean" not in stats.columns:
        _empty_axis(ax)
        _style_axis(ax, title, xlabel, ylabel)
        return
    distributions = _distribution_list(stats)
    subset = stats[stats["distribution"].astype(str).isin(distributions)].copy()
    subset["density_requested"] = pd.to_numeric(
        subset["density_requested"], errors="coerce"
    )
    subset["final_variance_mean"] = pd.to_numeric(
        subset["final_variance_mean"], errors="coerce"
    )
    subset["final_variance_std"] = pd.to_numeric(
        subset["final_variance_std"], errors="coerce"
    )
    densities = sorted(
        {float(value) for value in subset["density_requested"].dropna()}
    )
    if not distributions or not densities:
        _empty_axis(ax)
        _style_axis(ax, title, xlabel, ylabel)
        return
    x_positions = np.arange(len(densities), dtype=float)
    width = 0.8 / max(len(distributions), 1)
    drew = False
    for index, distribution in enumerate(distributions):
        offset = (index - (len(distributions) - 1) / 2.0) * width
        heights = []
        errors = []
        dist_subset = subset[subset["distribution"].astype(str).eq(distribution)]
        for density in densities:
            rows = dist_subset[
                np.isclose(dist_subset["density_requested"], density)
            ]
            if rows.empty:
                heights.append(0.0)
                errors.append(0.0)
                continue
            value = rows["final_variance_mean"].iloc[0]
            height = float(value) if np.isfinite(value) else 0.0
            heights.append(height)
            error = 0.0
            if distribution != "ordered":
                std_value = rows["final_variance_std"].iloc[0]
                if np.isfinite(std_value) and height > 0:
                    error = float(std_value)
            errors.append(error)
        yerr = errors if any(error > 0 for error in errors) else None
        ax.bar(
            x_positions + offset,
            heights,
            width=width * 0.9,
            yerr=yerr,
            capsize=3,
            label=distribution,
            color=_DISTRIBUTION_COLORS.get(distribution, "#1f77b4"),
            edgecolor="white",
            linewidth=0.5,
        )
        drew = drew or any(height > 0 for height in heights)
    if "distribution" in stats.columns:
        baseline_rows = stats[stats["distribution"].astype(str).eq("none")]
        if not baseline_rows.empty:
            baseline = pd.to_numeric(
                baseline_rows["final_variance_mean"], errors="coerce"
            ).dropna()
            if not baseline.empty and drew:
                ax.axhline(
                    float(baseline.mean()),
                    color="#111111",
                    linestyle="--",
                    linewidth=1.2,
                    label="Caso base (sin obstáculos)",
                )
    ax.set_xticks(x_positions)
    ax.set_xticklabels([f"{density:g}" for density in densities])
    if ax.patches:
        ax.legend(fontsize=8, loc="best", framealpha=0.85)
    else:
        _empty_axis(ax)
    _style_axis(ax, title, xlabel, ylabel)


def _plot_homogenization_proportion(ax: plt.Axes, stats: pd.DataFrame) -> None:
    title = "Proporción de ejecuciones homogenizadas"
    ylabel = "Proporción homogenizada (0-1)"
    xlabel = "Densidad solicitada (fracción)"
    if stats.empty or "homogenized_proportion" not in stats.columns:
        _empty_axis(ax)
        _style_axis(ax, title, xlabel, ylabel)
        return
    distributions = _distribution_list(stats)
    subset = stats[stats["distribution"].astype(str).isin(distributions)].copy()
    subset["density_requested"] = pd.to_numeric(
        subset["density_requested"], errors="coerce"
    )
    subset["homogenized_proportion"] = pd.to_numeric(
        subset["homogenized_proportion"], errors="coerce"
    )
    for count_column in ("n_homogenized", "n_completed"):
        if count_column in subset.columns:
            subset[count_column] = pd.to_numeric(
                subset[count_column], errors="coerce"
            )
    densities = sorted(
        {float(value) for value in subset["density_requested"].dropna()}
    )
    if not distributions or not densities:
        _empty_axis(ax)
        _style_axis(ax, title, xlabel, ylabel)
        return
    x_positions = np.arange(len(densities), dtype=float)
    group_width = 0.72
    width = group_width / max(len(distributions), 1)
    for index, distribution in enumerate(distributions):
        offset = (index - (len(distributions) - 1) / 2.0) * width
        heights = []
        annotations: list[tuple[int, str]] = []
        dist_subset = subset[subset["distribution"].astype(str).eq(distribution)]
        for density in densities:
            rows = dist_subset[
                np.isclose(dist_subset["density_requested"], density)
            ]
            if rows.empty:
                heights.append(0.0)
                continue
            value = rows["homogenized_proportion"].iloc[0]
            height = float(value) if np.isfinite(value) else 0.0
            n_homogenized = (
                int(rows["n_homogenized"].iloc[0])
                if "n_homogenized" in rows.columns
                and np.isfinite(rows["n_homogenized"].iloc[0])
                else None
            )
            n_completed = (
                int(rows["n_completed"].iloc[0])
                if "n_completed" in rows.columns
                and np.isfinite(rows["n_completed"].iloc[0])
                else None
            )
            label = ""
            if n_homogenized is not None and n_completed is not None:
                label = f"{n_homogenized}/{n_completed}"
            annotations.append((len(heights), label))
            heights.append(height)
        x_bar = x_positions + offset
        ax.bar(
            x_bar,
            heights,
            width=width * 0.86,
            label=distribution,
            color=_DISTRIBUTION_COLORS.get(distribution, "#1f77b4"),
            edgecolor="white",
            linewidth=0.5,
        )
        for position, label in annotations:
            if label:
                ax.text(
                    x_bar[position],
                    heights[position] + 0.025,
                    label,
                    ha="center",
                    va="bottom",
                    fontsize=7,
                    color="#333333",
                )
    ax.set_xticks(x_positions)
    ax.set_xticklabels([f"{density:g}" for density in densities])
    ax.set_xlim(-0.5, len(densities) - 0.5)
    ax.set_ylim(0.0, 1.18)
    ax.legend(
        title="Distribución (homogenizadas/completadas)",
        fontsize=8,
        title_fontsize=8,
        loc="upper left",
        bbox_to_anchor=(1.01, 1.0),
        framealpha=0.85,
    )
    _style_axis(ax, title, xlabel, ylabel)


def generate_comparison_plots(
    summary: pd.DataFrame,
    timeseries: pd.DataFrame,
    output_dir: str | Path,
) -> list[Path]:
    """Genera las graficas comparativas previstas y las guarda en disco.

    Parametros
    ----------
    summary:
        DataFrame de resumen con una fila por ejecucion.
    timeseries:
        DataFrame de series temporales con una fila por instante registrado.
    output_dir:
        Directorio de salida para las figuras (se crea si no existe).

    Retorna
    -------
    list[pathlib.Path]
        Rutas de las siete figuras generadas, en este orden:

        1. ``01_varianza_temporal.png``: evolucion temporal de la varianza
           (media por escenario; cada ejecucion es una repeticion).
        2. ``02_varianza_normalizada_temporal.png``: ``Var(t) / Var(0)``.
        3. ``03_gradiente_termico_temporal.png``: gradiente termico medio.
        4. ``04_tiempo_homogenizacion_vs_densidad.png``: tiempo medio de
           homogenizacion frente a densidad, con barras de error para
           distribuciones estocasticas; ``ordered`` no lleva error.
        5. ``05_difusividad_efectiva_vs_densidad.png``: difusividad efectiva
           media frente a densidad, con barras de error cuando hay semillas.
        6. ``06_comparacion_distribuciones.png``: varianza final media por
           distribucion y densidad, con linea del caso base.
        7. ``07_proporcion_homogenizadas.png``: proporcion de ejecuciones
           completadas homogenizadas por distribucion y densidad.

        Las figuras usan Matplotlib con backend ``Agg``, 250 dpi, etiquetas en
        espanol y unidades (``K²``, ``K/m``, ``s``, ``m²/s``). Si el origen
        propagado en ``DataFrame.attrs`` es ``"synthetic"``, se agrega una nota
        discreta indicando que no son evidencia fisica.

    Raises
    ------
    TypeError
        Si ``summary`` o ``timeseries`` no son ``pandas.DataFrame``.
    ValueError
        Si faltan las columnas minimas necesarias.
    """
    if not isinstance(summary, pd.DataFrame):
        raise TypeError("summary debe ser un pandas.DataFrame.")
    if not isinstance(timeseries, pd.DataFrame):
        raise TypeError("timeseries debe ser un pandas.DataFrame.")
    missing_summary = [
        column
        for column in ("distribution", "density_requested")
        if column not in summary.columns
    ]
    if missing_summary:
        raise ValueError(
            f"summary no contiene las columnas requeridas: {missing_summary}"
        )
    missing_timeseries = [
        column
        for column in ("run_id", "time", "temperature_variance", "thermal_gradient")
        if column not in timeseries.columns
    ]
    if missing_timeseries:
        raise ValueError(
            f"timeseries no contiene las columnas requeridas: {missing_timeseries}"
        )

    directory = Path(output_dir)
    directory.mkdir(parents=True, exist_ok=True)

    stats = calculate_statistics(summary)
    completed_mask = _completed_mask(summary)
    completed_runs = set(summary.loc[completed_mask, "run_id"])

    variance_temporal = _prepare_temporal(
        timeseries, summary, "temperature_variance", completed_runs, normalize=False
    )
    normalized_temporal = _prepare_temporal(
        timeseries, summary, "temperature_variance", completed_runs, normalize=True
    )
    gradient_temporal = _prepare_temporal(
        timeseries, summary, "thermal_gradient", completed_runs, normalize=False
    )

    paths: list[Path] = []

    fig, ax = plt.subplots(figsize=(7.5, 4.5))
    _plot_temporal(
        ax,
        variance_temporal,
        "Evolución temporal de la varianza térmica",
        "Varianza (K²)",
    )
    _add_origin_note(fig, summary, timeseries)
    paths.append(_save(fig, directory / _FIGURE_NAMES[0]))

    fig, ax = plt.subplots(figsize=(7.5, 4.5))
    _plot_temporal(
        ax,
        normalized_temporal,
        "Evolución temporal de la varianza normalizada",
        "Varianza normalizada Var(t)/Var(0) (adimensional)",
    )
    _add_origin_note(fig, summary, timeseries)
    paths.append(_save(fig, directory / _FIGURE_NAMES[1]))

    fig, ax = plt.subplots(figsize=(7.5, 4.5))
    _plot_temporal(
        ax,
        gradient_temporal,
        "Evolución temporal del gradiente térmico",
        "Gradiente térmico medio (K/m)",
    )
    _add_origin_note(fig, summary, timeseries)
    paths.append(_save(fig, directory / _FIGURE_NAMES[2]))

    fig, ax = plt.subplots(figsize=(7.0, 4.5))
    _plot_metric_vs_density(
        ax,
        stats,
        "homogenization_time",
        "Tiempo de homogenización frente a densidad",
        "Tiempo de homogenización (s)",
    )
    _add_origin_note(fig, summary, timeseries)
    paths.append(_save(fig, directory / _FIGURE_NAMES[3]))

    fig, ax = plt.subplots(figsize=(7.0, 4.5))
    _plot_metric_vs_density(
        ax,
        stats,
        "effective_diffusivity",
        "Difusividad efectiva frente a densidad",
        "Difusividad efectiva (m²/s)",
    )
    _add_origin_note(fig, summary, timeseries)
    paths.append(_save(fig, directory / _FIGURE_NAMES[4]))

    fig, ax = plt.subplots(figsize=(7.5, 4.5))
    _plot_distribution_comparison(ax, stats)
    _add_origin_note(fig, summary, timeseries)
    paths.append(_save(fig, directory / _FIGURE_NAMES[5]))

    fig, ax = plt.subplots(figsize=(7.5, 4.5))
    _plot_homogenization_proportion(ax, stats)
    _add_origin_note(fig, summary, timeseries)
    paths.append(_save(fig, directory / _FIGURE_NAMES[6]))

    return paths
