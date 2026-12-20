"""Interactive Plotly figures for EGOFET calibration reports.

Mirror of ``src/plotting.py`` (Matplotlib) but built on Plotly, so the figures
are zoomable, show hover tooltips and carry Plotly's native "download plot as
PNG/SVG" toolbar button. The numeric pipeline is untouched: these functions only
draw data produced by ``src/calibration.py`` / ``src/analysis.py``.
"""

from __future__ import annotations

import re

import numpy as np
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from scipy.stats import linregress

from .analysis import forward_gm
from .calibration import i_ds_at, i_ds_window_mean, parse_measurement_name, window_bounds
from .readers.keithley_dean import read_all_curves

#: Plotly qualitative palette, shared across figures.
_PALETTE = [
    "#636EFA",
    "#EF553B",
    "#00CC96",
    "#AB63FA",
    "#FFA15A",
    "#19D3F3",
    "#FF6692",
    "#B6E880",
    "#FF97FF",
    "#FECB52",
]


def _color(idx: int) -> str:
    return _PALETTE[idx % len(_PALETTE)]


def _base_layout(fig: go.Figure, height: int, title: str | None) -> go.Figure:
    fig.update_layout(
        title=dict(text=title, font=dict(size=22)) if title else None,
        height=height,
        margin=dict(l=85, r=30, t=70 if title else 55, b=60),
        hoverlabel=dict(font=dict(size=17)),
        legend=dict(font=dict(size=16)),
        font=dict(size=17),
    )
    fig.update_xaxes(
        showgrid=True,
        gridcolor="rgba(0,0,0,0.08)",
        zeroline=False,
        title_font=dict(size=19),
        tickfont=dict(size=16),
    )
    fig.update_yaxes(
        showgrid=True,
        gridcolor="rgba(0,0,0,0.08)",
        zeroline=False,
        title_font=dict(size=19),
        tickfont=dict(size=16),
    )
    return fig


# ---------------------------------------------------------------------------
# Transfers
# ---------------------------------------------------------------------------
def transfer_traces(
    hdf5_path, measurement_name: str, direction: str = "fwd"
) -> list[go.Scatter]:
    """One trace per ``V_DS`` curve of a transfer measurement (forward branch)."""
    traces = []
    for curve in read_all_curves(hdf5_path, measurement_name, direction=direction):
        if len(curve["v_gs"]) < 2:
            continue
        v_gs = np.asarray(curve["v_gs"], dtype=float)
        i_ds = np.asarray(curve["i_ds"], dtype=float)
        v_ds = float(curve["v_ds"][0])
        traces.append(
            go.Scatter(
                x=v_gs,
                y=i_ds,
                mode="lines+markers",
                line=dict(width=1.5),
                marker=dict(size=4),
                name=f"{v_ds:.2f} V",
                hovertemplate=(
                    "V<sub>GS</sub>=%{x:.3f} V<br>"
                    "I<sub>DS</sub>=%{y:.3e} A<br>"
                    f"V<sub>DS</sub>={v_ds:.2f} V<extra></extra>"
                ),
            )
        )
    return traces


def plot_transfer_plotly(
    hdf5_path, measurement_name: str, direction: str = "fwd", height: int = 380
) -> go.Figure:
    """Single interactive transfer figure for one measurement."""
    fig = go.Figure(transfer_traces(hdf5_path, measurement_name, direction))
    fig.update_xaxes(title_text="V_GS (V)")
    fig.update_yaxes(title_text="I_DS (A)")
    return _base_layout(fig, height, f"Transfer — {measurement_name}")


def plot_grid_transfers_plotly(
    hdf5_path,
    measurements: list[str],
    ncols: int = 3,
    height_per: int = 300,
    title: str | None = None,
) -> go.Figure:
    """Grid of transfer figures, one subplot per measurement."""
    n = len(measurements)
    nrows = max(1, (n + ncols - 1) // ncols)
    height = nrows * height_per
    spacing = _grid_spacing(nrows, height)
    grid_kwargs = {"vertical_spacing": spacing} if nrows > 1 else {}
    fig = make_subplots(
        rows=nrows,
        cols=ncols,
        subplot_titles=measurements,
        horizontal_spacing=0.04,
        **grid_kwargs,
    )
    fig.update_annotations(font=dict(size=20))
    for k, name in enumerate(measurements):
        r, c = k // ncols + 1, k % ncols + 1
        for tr in transfer_traces(hdf5_path, name, direction="fwd"):
            tr.showlegend = False
            fig.add_trace(tr, row=r, col=c)
    _label_grid_axes(fig, nrows, ncols, "V_GS (V)", "I_DS (A)")
    return _base_layout(fig, height, title)


def _grid_spacing(nrows: int, height: int, gap_px: float = 42.0) -> float:
    """``vertical_spacing`` (fracción de la figura) que deja ``gap_px`` reales.

    En ``make_subplots`` ``vertical_spacing`` es una fracción de la altura
    total, no de cada fila; un valor fijo deja las gráficas casi sin altura
    cuando hay muchas filas. Con ~42 px por espacio los títulos de cada
    subplot caben y cada fila ocupa el resto de su altura.
    """
    if nrows <= 1:
        return 0.0
    max_allowed = 0.9 / (nrows - 1)
    return min(gap_px / max(height, 1), max_allowed)


# ---------------------------------------------------------------------------
# Transconductance and V_READ
# ---------------------------------------------------------------------------
def gm_traces(hdf5_path, measurement_name: str) -> list[go.Scatter]:
    """``g_m`` vs ``V_GS`` per replica of a measurement."""
    traces = []
    for k, curve in enumerate(
        read_all_curves(hdf5_path, measurement_name, direction="fwd"), start=1
    ):
        if len(curve["v_gs"]) < 2:
            continue
        v, _i, gm = forward_gm(curve["v_gs"], curve["i_ds"])
        if gm.size == 0:
            continue
        traces.append(
            go.Scatter(
                x=v,
                y=gm,
                mode="lines+markers",
                line=dict(width=1.6),
                marker=dict(size=4),
                name=f"réplica {k}",
                hovertemplate=(
                    "V<sub>GS</sub>=%{x:.3f} V<br>"
                    "g<sub>m</sub>=%{y:.3e} A/V<extra></extra>"
                ),
            )
        )
    return traces


def plot_gm_plotly(
    hdf5_path, measurement_name: str, v_read: float | None = None, height: int = 420
) -> go.Figure:
    """Transconductance figure with the ``V_READ`` line when provided."""
    fig = go.Figure(gm_traces(hdf5_path, measurement_name))
    if v_read is not None and np.isfinite(v_read):
        fig.add_vline(
            x=v_read,
            line=dict(color="#EF553B", width=2, dash="dash"),
            annotation=dict(
                text=f"V_READ={v_read:.2f} V",
                font=dict(size=16, color="#EF553B"),
                showarrow=False,
                yanchor="top",
                y=1.0,
            ),
        )
    fig.update_xaxes(title_text="V_GS (V)")
    fig.update_yaxes(title_text="g_m (A/V)")
    return _base_layout(fig, height, f"Transconductancia — {measurement_name}")


# ---------------------------------------------------------------------------
# Reading at V_READ
# ---------------------------------------------------------------------------
def plot_grid_vread_plotly(
    hdf5_path,
    measurements: list[str],
    v_read: float,
    ncols: int = 3,
    height_per: int = 300,
    title: str | None = None,
) -> go.Figure:
    """Grid of transfers with the interpolated ``I_DS(V_READ)`` marked."""
    n = len(measurements)
    nrows = max(1, (n + ncols - 1) // ncols)
    height = nrows * height_per
    spacing = _grid_spacing(nrows, height)
    grid_kwargs = {"vertical_spacing": spacing} if nrows > 1 else {}
    fig = make_subplots(
        rows=nrows,
        cols=ncols,
        subplot_titles=measurements,
        horizontal_spacing=0.04,
        **grid_kwargs,
    )
    fig.update_annotations(font=dict(size=20))
    for k, name in enumerate(measurements):
        r, c = k // ncols + 1, k % ncols + 1
        for tr in transfer_traces(hdf5_path, name, direction="fwd"):
            tr.showlegend = False
            tr.opacity = 0.45
            fig.add_trace(tr, row=r, col=c)

        points_x, points_y = [], []
        for curve in read_all_curves(hdf5_path, name, direction="fwd"):
            if len(curve["v_gs"]) < 2:
                continue
            i_read = i_ds_at(curve["v_gs"], curve["i_ds"], v_read)
            points_x.append(v_read)
            points_y.append(i_read)
        if points_x:
            fig.add_trace(
                go.Scatter(
                    x=points_x,
                    y=points_y,
                    mode="markers",
                    marker=dict(size=7, color="#EF553B", symbol="star"),
                    name="lectura",
                    showlegend=False,
                    hovertemplate=(
                        "V<sub>READ</sub>=%{x:.2f} V<br>"
                        "I<sub>DS</sub>=%{y:.3e} A<extra></extra>"
                    ),
                ),
                row=r,
                col=c,
            )
            fig.add_vline(
                x=v_read,
                line=dict(color="rgba(0,0,0,0.4)", width=1, dash="dot"),
                row=r,
                col=c,
            )
    _label_grid_axes(fig, nrows, ncols, "V_GS (V)", "I_DS (A)")
    return _base_layout(fig, height, title)


# ---------------------------------------------------------------------------
# Calibration curve
# ---------------------------------------------------------------------------
def plot_calibration_plotly(
    cal_frame,
    batch,
    height: int = 490,
) -> go.Figure:
    """``R`` vs ``log10(C)``: per-device traces, batch mean ± SD and fit line.

    Parameters
    ----------
    cal_frame : pandas.DataFrame
        Output of :func:`src.calibration.calibration_frame` (columns ``device``,
        ``logC``, ``R``).
    batch : pandas.DataFrame
        Batch curve for a single method (columns ``logC``, ``R_mean``, ``R_sd``).
    """
    fig = go.Figure()

    for k, (device, group) in enumerate(cal_frame.groupby("device")):
        group = group.sort_values("logC")
        fig.add_trace(
            go.Scatter(
                x=group["logC"],
                y=group["R"],
                mode="lines+markers",
                line=dict(width=1.5, color=_color(k)),
                marker=dict(size=6, color=_color(k)),
                name=device,
                opacity=0.55,
                hovertemplate=(
                    f"<b>{device}</b><br>"
                    "log<sub>10</sub>(C/M)=%{x:.2f}<br>"
                    "R=%{y:+.4f}<extra></extra>"
                ),
            )
        )

    if not batch.empty:
        batch = batch.sort_values("logC")
        fig.add_trace(
            go.Scatter(
                x=batch["logC"],
                y=batch["R_mean"],
                mode="markers",
                marker=dict(size=10, symbol="square", color="#111111"),
                error_y=dict(type="data", array=batch["R_sd"], visible=True, thickness=1.5),
                name="Batch: media ± SD",
                hovertemplate=(
                    "log<sub>10</sub>(C/M)=%{x:.2f}<br>"
                    "R=%{y:+.4f} ± %{error_y.array:.4f}<extra></extra>"
                ),
            )
        )
        if len(batch) >= 2:
            res = linregress(batch["logC"], batch["R_mean"])
            xs = np.linspace(batch["logC"].min(), batch["logC"].max(), 100)
            fig.add_trace(
                go.Scatter(
                    x=xs,
                    y=res.intercept + res.slope * xs,
                    mode="lines",
                    line=dict(color="#EF553B", width=2, dash="dash"),
                    name="ajuste batch",
                    hovertemplate=(
                        f"R = {res.intercept:+.3f} {res.slope:+.3f}·log<sub>10</sub>(C)<br>"
                        f"R² = {res.rvalue**2:.3f}<extra></extra>"
                    ),
                )
            )
            fig.add_annotation(
                x=0.98,
                y=0.04,
                xref="paper",
                yref="paper",
                xanchor="right",
                yanchor="bottom",
                text=(
                    f"<b>R = {res.intercept:+.3f} {res.slope:+.3f}·log<sub>10</sub>(C)</b>"
                    f"   ·   R² = {res.rvalue**2:.3f}"
                ),
                showarrow=False,
                font=dict(size=17),
                bgcolor="rgba(255,255,255,0.85)",
            )

    fig.add_hline(y=0, line=dict(color="rgba(0,0,0,0.35)", width=1, dash="dot"))
    fig.update_xaxes(title_text="log₁₀(C / M)")
    fig.update_yaxes(title_text="R = (I_DS − I_DS,0) / I_DS,0")
    return _base_layout(fig, height, "Curva de calibración — respuesta normalizada")


# ---------------------------------------------------------------------------
# Curves by device
# ---------------------------------------------------------------------------
def plot_curves_by_device_plotly(
    hdf5_path,
    measurements: list[str],
    v_read: float,
    height: int = 500,
) -> go.Figure:
    """Transfer curves grouped by device and colored by condition.

    One subplot per device. Each condition (``Ref``, ``E-XX``, …) has one
    color; the square marks the mean ``I_DS(V_READ)`` of that condition for the
    device, showing how the transfer shifts with concentration.
    """
    devices = sorted({parse_measurement_name(m)[0] for m in measurements})
    conditions = sorted({parse_measurement_name(m)[2] for m in measurements})

    def _cond_key(cond: str):
        if cond == "Ref":
            return (0, 0)
        match = re.match(r"^E-(\d+)$", cond)
        return (1, int(match.group(1))) if match else (2, cond)

    condition_order = sorted(conditions, key=_cond_key)
    colors = {c: _color(k) for k, c in enumerate(condition_order)}

    n = len(devices)
    fig = make_subplots(
        rows=1,
        cols=n,
        subplot_titles=devices,
        horizontal_spacing=0.05,
    )

    for col, dev in enumerate(devices, start=1):
        for cond in condition_order:
            y_pts = []
            for m in measurements:
                d, _stage, c, _suf = parse_measurement_name(m)
                if d != dev or c != cond:
                    continue
                for curve in read_all_curves(hdf5_path, m, direction="fwd"):
                    if len(curve["v_gs"]) < 2:
                        continue
                    fig.add_trace(
                        go.Scatter(
                            x=curve["v_gs"],
                            y=curve["i_ds"],
                            mode="lines",
                            line=dict(width=1.2, color=colors[cond]),
                            opacity=0.55,
                            showlegend=False,
                            hovertemplate=(
                                f"<b>{m}</b><br>"
                                "V<sub>GS</sub>=%{x:.3f} V<br>"
                                "I<sub>DS</sub>=%{y:.3e} A<extra></extra>"
                            ),
                        ),
                        row=1,
                        col=col,
                    )
                    y_pts.append(i_ds_at(curve["v_gs"], curve["i_ds"], v_read))
            if y_pts:
                fig.add_trace(
                    go.Scatter(
                        x=[v_read],
                        y=[float(np.nanmean(y_pts))],
                        mode="markers",
                        marker=dict(
                            size=9,
                            symbol="square",
                            color=colors[cond],
                            line=dict(color="black", width=1),
                        ),
                        showlegend=False,
                        hovertemplate=(
                            f"<b>{dev} · {cond}</b><br>"
                            f"media en V<sub>READ</sub>={v_read:.2f} V<br>"
                            "I<sub>DS</sub>=%{y:.3e} A<extra></extra>"
                        ),
                    ),
                    row=1,
                    col=col,
                )
        fig.add_vline(
            x=v_read,
            line=dict(color="rgba(0,0,0,0.4)", width=1, dash="dot"),
            row=1,
            col=col,
        )

    for cond in condition_order:
        fig.add_trace(
            go.Scatter(
                x=[None],
                y=[None],
                mode="lines+markers",
                line=dict(color=colors[cond], width=2),
                marker=dict(size=8, color=colors[cond]),
                name=cond,
            )
        )
    fig.add_trace(
        go.Scatter(
            x=[None],
            y=[None],
            mode="markers",
            marker=dict(
                size=9, symbol="square", color="gray", line=dict(color="black", width=1)
            ),
            name="media en V_READ",
        )
    )

    fig.update_layout(
        height=height,
        title=dict(
            text=f"Curvas por dispositivo — lectura en V_READ={v_read:.2f} V",
            font=dict(size=22),
        ),
        margin=dict(l=80, r=25, t=100, b=65),
        hoverlabel=dict(font=dict(size=17)),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.01,
            xanchor="left",
            x=0,
            font=dict(size=15),
        ),
        font=dict(size=17),
    )
    fig.update_annotations(font=dict(size=20))
    fig.update_xaxes(
        title_text="V_GS (V)",
        title_font=dict(size=19),
        tickfont=dict(size=16),
        showgrid=True,
        gridcolor="rgba(0,0,0,0.08)",
        zeroline=False,
    )
    fig.update_yaxes(
        title_text="I_DS (A)",
        col=1,
        title_font=dict(size=19),
        tickfont=dict(size=16),
        showgrid=True,
        gridcolor="rgba(0,0,0,0.08)",
        zeroline=False,
    )
    return fig


# ---------------------------------------------------------------------------
# Window of points (advanced)
# ---------------------------------------------------------------------------
def plot_window_plotly(
    hdf5_path,
    measurement_name: str,
    v_read: float,
    window: float,
    side: str,
    height: int = 430,
) -> go.Figure:
    """Window-of-points reading overlaid on the replicas of one measurement."""
    fig = go.Figure()
    curves = [
        c for c in read_all_curves(hdf5_path, measurement_name, direction="fwd")
        if len(c["v_gs"]) >= 2
    ]
    if not curves:
        return _base_layout(fig, height, f"Ventana — {measurement_name}")

    ref = max(curves, key=lambda c: abs(float(c["v_ds"][0])))
    lo, hi = window_bounds(ref["v_gs"], v_read, window, side)
    means = []
    for k, curve in enumerate(curves, start=1):
        fig.add_trace(
            go.Scatter(
                x=curve["v_gs"],
                y=curve["i_ds"],
                mode="lines+markers",
                line=dict(width=1.2),
                marker=dict(size=3),
                name=f"réplica {k}",
                opacity=0.55,
            )
        )
        means.append(i_ds_window_mean(curve["v_gs"], curve["i_ds"], v_read, window, side))

    fig.add_vrect(
        x0=lo,
        x1=hi,
        fillcolor="rgba(0,204,150,0.18)",
        line_width=0,
        annotation=dict(text=f"ventana w={window:.2f} V", font=dict(size=16)),
    )
    fig.add_vline(
        x=v_read,
        line=dict(color="#EF553B", width=2, dash="dash"),
        annotation=dict(text=f"V_READ={v_read:.2f} V", font=dict(size=16, color="#EF553B"), showarrow=False),
    )
    mean = float(np.nanmean(means)) if means else float("nan")
    if np.isfinite(mean):
        fig.add_hline(
            y=mean,
            line=dict(color="#00CC96", width=2, dash="dash"),
            annotation=dict(text="media de la ventana", font=dict(size=16, color="#00CC96"), showarrow=False),
        )
    fig.update_xaxes(title_text="V_GS (V)")
    fig.update_yaxes(title_text="I_DS (A)")
    return _base_layout(fig, height, f"Ventana de lectura — {measurement_name}")


def plot_compare_plotly(batch_pt, batch_win, height: int = 440) -> go.Figure:
    """Batch calibration curves for point vs window methods overlaid."""
    fig = go.Figure()
    for batch, label, color, symbol in (
        (batch_pt, "Punto único", "#636EFA", "circle"),
        (batch_win, "Ventana", "#EF553B", "diamond"),
    ):
        if batch.empty:
            continue
        batch = batch.sort_values("logC")
        fig.add_trace(
            go.Scatter(
                x=batch["logC"],
                y=batch["R_mean"],
                mode="markers",
                marker=dict(size=9, symbol=symbol, color=color),
                error_y=dict(type="data", array=batch["R_sd"], visible=True, thickness=1.5),
                name=label,
                hovertemplate=(
                    f"<b>{label}</b><br>"
                    "log<sub>10</sub>(C/M)=%{x:.2f}<br>"
                    "R=%{y:+.4f} ± %{error_y.array:.4f}<extra></extra>"
                ),
            )
        )
        if len(batch) >= 2:
            res = linregress(batch["logC"], batch["R_mean"])
            xs = np.linspace(batch["logC"].min(), batch["logC"].max(), 100)
            fig.add_trace(
                go.Scatter(
                    x=xs,
                    y=res.intercept + res.slope * xs,
                    mode="lines",
                    line=dict(color=color, width=2, dash="dash"),
                    name=f"{label} (ajuste)",
                    hovertemplate=(
                        f"<b>{label}</b><br>"
                        f"b={res.slope:+.3f}, R²={res.rvalue**2:.3f}<extra></extra>"
                    ),
                )
            )
    fig.add_hline(y=0, line=dict(color="rgba(0,0,0,0.35)", width=1, dash="dot"))
    fig.update_xaxes(title_text="log₁₀(C / M)")
    fig.update_yaxes(title_text="R")
    return _base_layout(fig, height, "Punto único vs ventana (batch)")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _label_grid_axes(fig, nrows: int, ncols: int, x_title: str, y_title: str) -> None:
    """Label only the edge axes of a subplot grid to avoid clutter."""
    for r in range(1, nrows + 1):
        for c in range(1, ncols + 1):
            if r == nrows:
                fig.update_xaxes(title_text=x_title, row=r, col=c)
            if c == 1:
                fig.update_yaxes(title_text=y_title, row=r, col=c)
