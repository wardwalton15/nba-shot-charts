import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import numpy as np
import pandas as pd
from scipy.ndimage import gaussian_filter

from .court import draw_court

# Zone color mapping for color_by='zone'
_ZONE_COLORS = {
    "Restricted Area": "#1f77b4",
    "In The Paint (Non-RA)": "#aec7e8",
    "Mid-Range": "#ff7f0e",
    "Left Corner 3": "#2ca02c",
    "Right Corner 3": "#2ca02c",
    "Above the Break 3": "#9467bd",
    "Backcourt": "#7f7f7f",
}


def _build_color_series(df: pd.DataFrame, color_by: str) -> tuple[list, list, dict]:
    """Return (made_colors, missed_colors, legend_handles) for the given color_by mode."""
    if color_by == "made":
        return "#2ecc71", "#e74c3c", {
            "Made": {"color": "#2ecc71", "marker": "o"},
            "Missed": {"color": "#e74c3c", "marker": "x"},
        }
    if color_by == "zone":
        made_colors = df.loc[df["SHOT_MADE_FLAG"] == 1, "SHOT_ZONE_BASIC"].map(
            lambda z: _ZONE_COLORS.get(z, "#999999")
        )
        missed_colors = df.loc[df["SHOT_MADE_FLAG"] == 0, "SHOT_ZONE_BASIC"].map(
            lambda z: _ZONE_COLORS.get(z, "#999999")
        )
        legend = {zone: {"color": color, "marker": "o"} for zone, color in _ZONE_COLORS.items()}
        return made_colors, missed_colors, legend
    # distance: continuous colormap, ignore made/missed split for coloring
    return None, None, {}


def scatter_shot_chart(
    df: pd.DataFrame,
    title: str,
    color_by: str = "made",
    fig_size: tuple = (10, 9),
    alpha: float = 0.6,
    save_path: str | None = None,
) -> tuple[plt.Figure, plt.Axes]:
    fig, ax = plt.subplots(figsize=fig_size)
    draw_court(ax)

    made = df[df["SHOT_MADE_FLAG"] == 1]
    missed = df[df["SHOT_MADE_FLAG"] == 0]

    if color_by == "made":
        ax.scatter(made["LOC_X"], made["LOC_Y"], c="#2ecc71", marker="o",
                   s=30, alpha=alpha, linewidths=0.5, edgecolors="black", zorder=3, label="Made")
        ax.scatter(missed["LOC_X"], missed["LOC_Y"], c="#e74c3c", marker="x",
                   s=30, alpha=alpha, linewidths=1.0, zorder=3, label="Missed")
        ax.legend(loc="upper right", fontsize=9, framealpha=0.8)

    elif color_by == "zone":
        for zone, color in _ZONE_COLORS.items():
            z_made = made[made["SHOT_ZONE_BASIC"] == zone]
            z_missed = missed[missed["SHOT_ZONE_BASIC"] == zone]
            if not z_made.empty:
                ax.scatter(z_made["LOC_X"], z_made["LOC_Y"], c=color, marker="o",
                           s=30, alpha=alpha, edgecolors="black", linewidths=0.5, zorder=3, label=zone)
            if not z_missed.empty:
                ax.scatter(z_missed["LOC_X"], z_missed["LOC_Y"], c=color, marker="x",
                           s=30, alpha=alpha, linewidths=1.0, zorder=3)
        ax.legend(loc="upper right", fontsize=8, framealpha=0.8)

    elif color_by == "distance":
        sc = ax.scatter(df["LOC_X"], df["LOC_Y"], c=df["SHOT_DISTANCE"],
                        cmap="plasma", s=30, alpha=alpha, zorder=3)
        plt.colorbar(sc, ax=ax, label="Distance (ft)", shrink=0.6)

    n_made = int(made.shape[0])
    n_total = int(df.shape[0])
    pct = f"{n_made / n_total * 100:.1f}%" if n_total > 0 else "—"
    ax.set_title(f"{title}\n{n_made}/{n_total} FGM ({pct})", fontsize=13, fontweight="bold", pad=10)

    fig.tight_layout()
    if save_path:
        fig.savefig(save_path, dpi=150, bbox_inches="tight")
    return fig, ax


def hexbin_shot_chart(
    df: pd.DataFrame,
    title: str,
    cmap: str = "YlOrRd",
    gridsize: int = 20,
    fig_size: tuple = (10, 9),
    save_path: str | None = None,
) -> tuple[plt.Figure, plt.Axes]:
    fig, ax = plt.subplots(figsize=fig_size)
    draw_court(ax)

    hb = ax.hexbin(
        df["LOC_X"], df["LOC_Y"],
        gridsize=gridsize,
        cmap=cmap,
        extent=(-250, 250, -47.5, 422.5),
        mincnt=1,
        alpha=0.8,
        zorder=3,
    )
    plt.colorbar(hb, ax=ax, label="Shot attempts", shrink=0.6)

    ax.set_title(f"{title}\n{len(df)} FGA", fontsize=13, fontweight="bold", pad=10)
    fig.tight_layout()
    if save_path:
        fig.savefig(save_path, dpi=150, bbox_inches="tight")
    return fig, ax


_EXTENT = (-250, 250, -47.5, 422.5)


def _measure_hexbin_grid(x_rs, y_rs, x_po, y_po, gridsize: int):
    """
    Run hexbin on both datasets with mincnt=0 on a shared hidden figure.
    Returns (rs_counts, po_counts) arrays guaranteed to be the same length
    because the grid is determined solely by extent + gridsize.
    """
    fig_tmp, ax_tmp = plt.subplots()
    hb_rs = ax_tmp.hexbin(x_rs, y_rs, gridsize=gridsize, extent=_EXTENT, mincnt=0)
    rs_counts = hb_rs.get_array().copy()
    hb_po = ax_tmp.hexbin(x_po, y_po, gridsize=gridsize, extent=_EXTENT, mincnt=0)
    po_counts = hb_po.get_array().copy()
    plt.close(fig_tmp)
    assert len(rs_counts) == len(po_counts), "Hexbin grid mismatch — same gridsize/extent required"
    return rs_counts, po_counts


def _measure_hexbin_pts(x_rs, y_rs, pts_rs, x_po, y_po, pts_po, gridsize: int):
    """
    Run four hexbin passes to get pts_sum and count per bin for RS and PO.
    Returns (rs_pts_sum, rs_count, po_pts_sum, po_count).
    """
    fig_tmp, ax_tmp = plt.subplots()
    hb_rs_pts = ax_tmp.hexbin(x_rs, y_rs, C=pts_rs, reduce_C_function=np.sum,
                               gridsize=gridsize, extent=_EXTENT, mincnt=0)
    hb_rs_cnt = ax_tmp.hexbin(x_rs, y_rs, gridsize=gridsize, extent=_EXTENT, mincnt=0)
    hb_po_pts = ax_tmp.hexbin(x_po, y_po, C=pts_po, reduce_C_function=np.sum,
                               gridsize=gridsize, extent=_EXTENT, mincnt=0)
    hb_po_cnt = ax_tmp.hexbin(x_po, y_po, gridsize=gridsize, extent=_EXTENT, mincnt=0)
    rs_pts_sum = hb_rs_pts.get_array().copy()
    rs_count = hb_rs_cnt.get_array().copy()
    po_pts_sum = hb_po_pts.get_array().copy()
    po_count = hb_po_cnt.get_array().copy()
    plt.close(fig_tmp)
    return rs_pts_sum, rs_count, po_pts_sum, po_count


def _apply_diff_to_hexbin(ax, x_po, y_po, diff: np.ndarray, gridsize: int,
                           cmap_name: str, alpha: float):
    """Draw a hexbin on ax with the precomputed diff array applied."""
    cmap = plt.get_cmap(cmap_name).copy()
    cmap.set_bad(alpha=0.0)
    hb = ax.hexbin(x_po, y_po, gridsize=gridsize, extent=_EXTENT, mincnt=0,
                   cmap=cmap, alpha=alpha, zorder=3)
    hb.set_array(diff)
    return hb


def freq_diff_chart(
    df_rs: pd.DataFrame,
    df_po: pd.DataFrame,
    title: str,
    gridsize: int = 20,
    fig_size: tuple = (12, 9),
    min_count: int = 5,
    cmap: str = "RdBu_r",
    save_path: str | None = None,
) -> tuple[plt.Figure, plt.Axes]:
    """
    Hexbin chart showing shot frequency differential: Playoffs minus Regular Season.

    Positive (red) = team shoots from there MORE in the playoffs.
    Negative (blue) = team shoots from there LESS in the playoffs.
    Bins with fewer than min_count combined shots are masked transparent.
    """
    x_rs, y_rs = df_rs["LOC_X"].to_numpy(), df_rs["LOC_Y"].to_numpy()
    x_po, y_po = df_po["LOC_X"].to_numpy(), df_po["LOC_Y"].to_numpy()
    n_rs, n_po = len(df_rs), len(df_po)

    rs_counts, po_counts = _measure_hexbin_grid(x_rs, y_rs, x_po, y_po, gridsize)

    rs_freq = rs_counts / rs_counts.sum()
    po_freq = po_counts / po_counts.sum()
    diff = (po_freq - rs_freq).astype(float)
    diff[rs_counts + po_counts < min_count] = np.nan

    abs_max = np.nanmax(np.abs(diff))

    fig, ax = plt.subplots(figsize=fig_size)
    ax.set_facecolor("#f8f8f8")
    draw_court(ax, color="#cccccc")

    hb = _apply_diff_to_hexbin(ax, x_po, y_po, diff, gridsize, cmap, alpha=0.85)
    hb.set_clim(-abs_max, abs_max)

    cb = plt.colorbar(hb, ax=ax, label="Shot frequency\n(Playoffs − Reg. Season)",
                      shrink=0.55, pad=0.02)
    cb.ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda x, _: f"{x:+.1%}"))

    ax.set_title(
        f"{title}\nPlayoffs: {n_po} FGA  •  Regular Season: {n_rs} FGA",
        fontsize=13, fontweight="bold", pad=12,
    )
    fig.tight_layout()
    if save_path:
        fig.savefig(save_path, dpi=150, bbox_inches="tight", pad_inches=0.2)
    return fig, ax


def efficiency_diff_chart(
    df_rs: pd.DataFrame,
    df_po: pd.DataFrame,
    title: str,
    gridsize: int = 20,
    fig_size: tuple = (12, 9),
    min_count: int = 5,
    cmap: str = "RdBu_r",
    save_path: str | None = None,
) -> tuple[plt.Figure, plt.Axes]:
    """
    Hexbin chart showing shot efficiency differential: Playoffs minus Regular Season.

    Efficiency = pts per shot attempt (0, 2, or 3 per shot).
    Positive (red) = more efficient in playoffs. Negative (blue) = less efficient.
    Bins with fewer than min_count combined shots are masked transparent.
    """
    def _add_pts(df):
        df = df.copy()
        df["_pts"] = df["SHOT_MADE_FLAG"] * df["SHOT_TYPE"].str.contains("3PT").map({True: 3, False: 2})
        return df

    df_rs = _add_pts(df_rs)
    df_po = _add_pts(df_po)

    x_rs = df_rs["LOC_X"].to_numpy()
    y_rs = df_rs["LOC_Y"].to_numpy()
    pts_rs = df_rs["_pts"].to_numpy().astype(float)
    x_po = df_po["LOC_X"].to_numpy()
    y_po = df_po["LOC_Y"].to_numpy()
    pts_po = df_po["_pts"].to_numpy().astype(float)
    n_rs, n_po = len(df_rs), len(df_po)

    rs_pts_sum, rs_count, po_pts_sum, po_count = _measure_hexbin_pts(
        x_rs, y_rs, pts_rs, x_po, y_po, pts_po, gridsize
    )

    rs_eff = np.where(rs_count > 0, rs_pts_sum / rs_count, np.nan)
    po_eff = np.where(po_count > 0, po_pts_sum / po_count, np.nan)
    diff = (po_eff - rs_eff).astype(float)
    diff[rs_count + po_count < min_count] = np.nan

    # Symmetric clim at 95th percentile of abs values to avoid outlier distortion
    abs_vals = np.abs(diff[np.isfinite(diff)])
    abs_max = float(np.percentile(abs_vals, 95)) if len(abs_vals) else 1.0

    fig, ax = plt.subplots(figsize=fig_size)
    ax.set_facecolor("#f8f8f8")
    draw_court(ax, color="#cccccc")

    hb = _apply_diff_to_hexbin(ax, x_po, y_po, diff, gridsize, cmap, alpha=0.85)
    hb.set_clim(-abs_max, abs_max)

    cb = plt.colorbar(hb, ax=ax, label="Pts per shot attempt\n(Playoffs − Reg. Season)",
                      shrink=0.55, pad=0.02)
    cb.ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda x, _: f"{x:+.2f}"))

    ax.set_title(
        f"{title}\nPlayoffs: {n_po} FGA  •  Regular Season: {n_rs} FGA",
        fontsize=13, fontweight="bold", pad=12,
    )
    fig.tight_layout()
    if save_path:
        fig.savefig(save_path, dpi=150, bbox_inches="tight", pad_inches=0.2)
    return fig, ax


# ── Smooth heatmap variants ───────────────────────────────────────────────────

_GRID_BINS = 200   # histogram resolution before smoothing
# Each bin = 500 units / 200 = 2.5 units = 0.25 ft.
# sigma=10 → ~2.5 ft blur radius, giving smooth zone-level blobs.
_SIGMA = 10.0
_X_EDGES = np.linspace(-250, 250, _GRID_BINS + 1)
_Y_EDGES = np.linspace(-47.5, 422.5, _GRID_BINS + 1)
_X_CENTERS = (_X_EDGES[:-1] + _X_EDGES[1:]) / 2
_Y_CENTERS = (_Y_EDGES[:-1] + _Y_EDGES[1:]) / 2


def _hist2d(x, y, weights=None):
    h, _, _ = np.histogram2d(x, y, bins=[_X_EDGES, _Y_EDGES], weights=weights)
    return h  # shape (X_BINS, Y_BINS)


def _smooth_chart_base(diff: np.ndarray, combined_cnt: np.ndarray, title: str,
                        cb_label: str, cb_fmt: str, n_rs: int, n_po: int,
                        cmap: str, fig_size: tuple, save_path):
    """Shared rendering for both smooth chart types."""
    # NaN-safe: fill before smoothing so gaussian_filter doesn't propagate NaNs.
    # The count-based mask below will hide regions with no real data.
    diff_smooth = gaussian_filter(np.nan_to_num(diff, nan=0.0), sigma=_SIGMA)

    # Mask using smoothed combined counts so the visible region follows the blur radius.
    cnt_smooth = gaussian_filter(combined_cnt, sigma=_SIGMA)
    diff_plot = np.where(cnt_smooth >= 0.3, diff_smooth, np.nan)

    valid = diff_plot[np.isfinite(diff_plot)]
    abs_max = float(np.nanpercentile(np.abs(valid), 97)) if len(valid) else 1.0

    fig, ax = plt.subplots(figsize=fig_size)
    ax.set_facecolor("#f8f8f8")

    cm = plt.get_cmap(cmap).copy()
    cm.set_bad(alpha=0.0)

    # pcolormesh needs the 2D array transposed: (Y, X) for (rows, cols)
    pcm = ax.pcolormesh(
        _X_CENTERS, _Y_CENTERS, diff_plot.T,
        cmap=cm, vmin=-abs_max, vmax=abs_max,
        shading="gouraud",   # bilinear interpolation → extra smooth look
        zorder=2,
    )

    draw_court(ax, color="#888888", lw=1.5)

    cb = plt.colorbar(pcm, ax=ax, label=cb_label, shrink=0.55, pad=0.02)
    cb.ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda x, _: cb_fmt.format(x=x)))

    ax.set_title(
        f"{title}\nPlayoffs: {n_po} FGA  •  Regular Season: {n_rs} FGA",
        fontsize=13, fontweight="bold", pad=12,
    )
    fig.tight_layout()
    if save_path:
        fig.savefig(save_path, dpi=150, bbox_inches="tight", pad_inches=0.2)
    return fig, ax


def smooth_freq_diff_chart(
    df_rs: pd.DataFrame,
    df_po: pd.DataFrame,
    title: str,
    fig_size: tuple = (12, 9),
    min_count: int = 5,
    cmap: str = "RdBu_r",
    save_path: str | None = None,
) -> tuple[plt.Figure, plt.Axes]:
    """
    Smooth heatmap showing shot frequency differential: Playoffs minus Regular Season.

    Uses a 2D histogram + Gaussian blur instead of discrete hexbins.
    Positive (red) = more shots in playoffs. Negative (blue) = fewer.
    """
    x_rs, y_rs = df_rs["LOC_X"].to_numpy(), df_rs["LOC_Y"].to_numpy()
    x_po, y_po = df_po["LOC_X"].to_numpy(), df_po["LOC_Y"].to_numpy()
    n_rs, n_po = len(df_rs), len(df_po)

    rs_hist = _hist2d(x_rs, y_rs)
    po_hist = _hist2d(x_po, y_po)

    rs_freq = rs_hist / rs_hist.sum()
    po_freq = po_hist / po_hist.sum()
    # Scale to "per 1000 shots" so colorbar shows readable numbers (~±1–5 range).
    diff = (po_freq - rs_freq) * 1000

    return _smooth_chart_base(
        diff, rs_hist + po_hist, title,
        cb_label="Extra shots per 1,000 FGA\n(Playoffs − Reg. Season)",
        cb_fmt="{x:+.2f}",
        n_rs=n_rs, n_po=n_po,
        cmap=cmap, fig_size=fig_size, save_path=save_path,
    )


def smooth_efficiency_diff_chart(
    df_rs: pd.DataFrame,
    df_po: pd.DataFrame,
    title: str,
    fig_size: tuple = (12, 9),
    min_count: int = 5,
    cmap: str = "RdBu_r",
    save_path: str | None = None,
) -> tuple[plt.Figure, plt.Axes]:
    """
    Smooth heatmap showing shot efficiency differential: Playoffs minus Regular Season.

    Efficiency = pts per shot attempt. Gaussian blur applied to pts and count
    histograms separately before dividing, which preserves spatial structure.
    Positive (red) = more efficient in playoffs. Negative (blue) = less efficient.
    """
    def _add_pts(df):
        df = df.copy()
        df["_pts"] = df["SHOT_MADE_FLAG"] * df["SHOT_TYPE"].str.contains("3PT").map({True: 3, False: 2})
        return df

    df_rs = _add_pts(df_rs)
    df_po = _add_pts(df_po)

    x_rs, y_rs = df_rs["LOC_X"].to_numpy(), df_rs["LOC_Y"].to_numpy()
    x_po, y_po = df_po["LOC_X"].to_numpy(), df_po["LOC_Y"].to_numpy()
    pts_rs = df_rs["_pts"].to_numpy().astype(float)
    pts_po = df_po["_pts"].to_numpy().astype(float)
    n_rs, n_po = len(df_rs), len(df_po)

    rs_cnt = _hist2d(x_rs, y_rs)
    rs_pts = _hist2d(x_rs, y_rs, weights=pts_rs)
    po_cnt = _hist2d(x_po, y_po)
    po_pts = _hist2d(x_po, y_po, weights=pts_po)

    # Smooth numerator and denominator separately before dividing
    rs_eff = np.where(
        gaussian_filter(rs_cnt, _SIGMA) > 0.1,
        gaussian_filter(rs_pts, _SIGMA) / gaussian_filter(rs_cnt, _SIGMA),
        np.nan,
    )
    po_eff = np.where(
        gaussian_filter(po_cnt, _SIGMA) > 0.1,
        gaussian_filter(po_pts, _SIGMA) / gaussian_filter(po_cnt, _SIGMA),
        np.nan,
    )
    diff = po_eff - rs_eff

    return _smooth_chart_base(
        diff, rs_cnt + po_cnt, title,
        cb_label="Pts per shot attempt\n(Playoffs − Reg. Season)",
        cb_fmt="{x:+.2f}",
        n_rs=n_rs, n_po=n_po,
        cmap=cmap, fig_size=fig_size, save_path=save_path,
    )


# --- Three-point zone chart -------------------------------------------------

# (SHOT_ZONE_BASIC, SHOT_ZONE_AREA, short label, label position)
_THREE_ZONES = [
    ("Left Corner 3", "Left Side(L)", "Left corner", (-215, -85)),
    ("Above the Break 3", "Left Side Center(LC)", "Left wing", (-205, 255)),
    ("Above the Break 3", "Center(C)", "Top of key", (0, 385)),
    ("Above the Break 3", "Right Side Center(RC)", "Right wing", (205, 255)),
    ("Right Corner 3", "Right Side(R)", "Right corner", (215, -85)),
]

_DIVERGING_3PT = ["#b8302a", "#e8a49b", "#f0efec", "#9dbbe0", "#2a62b0"]


def _three_zone_index(x: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Map court coordinates to an index into _THREE_ZONES (-1 = inside the arc)."""
    zone = np.full(x.shape, -1)
    corner = (np.abs(x) >= 220) & (y <= 92.5)
    above = (np.hypot(x, y) >= 237.5) & ~corner & (y > 0)
    ang = np.degrees(np.arctan2(y, x))
    zone[corner & (x < 0)] = 0
    zone[above & (ang >= 108)] = 1
    zone[above & (ang >= 72) & (ang < 108)] = 2
    zone[above & (ang < 72)] = 3
    zone[corner & (x > 0)] = 4
    return zone


def three_point_zone_chart(
    df: pd.DataFrame,
    league_avg: pd.DataFrame,
    title: str,
    subtitle: str = "",
    footer: str = "",
    max_diff: float = 10.0,
    fig_size: tuple = (10, 10),
    save_path: str | None = None,
) -> tuple[plt.Figure, plt.Axes]:
    """
    Three-point shot chart: each 3PT zone is shaded by FG% minus league average
    (red = below, blue = above), with every attempt plotted as a make or miss.

    Args:
        df:          Shot chart rows (all shots; 2PT attempts are dropped)
        league_avg:  LeagueAverages frame from ShotChartDetail
        max_diff:    Percentage-point difference at which the color saturates
    """
    from matplotlib.colors import LinearSegmentedColormap

    threes = df[df["SHOT_TYPE"] == "3PT Field Goal"]
    lg3 = league_avg.groupby(["SHOT_ZONE_BASIC", "SHOT_ZONE_AREA"])[["FGA", "FGM"]].sum()
    cmap = LinearSegmentedColormap.from_list("div3", _DIVERGING_3PT)

    # Per-zone team vs. league numbers
    zone_stats = []
    for basic, area, _, _ in _THREE_ZONES:
        z = threes[(threes["SHOT_ZONE_BASIC"] == basic) & (threes["SHOT_ZONE_AREA"] == area)]
        fgm, fga = int(z["SHOT_MADE_FLAG"].sum()), len(z)
        lg = lg3.loc[(basic, area)] if (basic, area) in lg3.index else None
        lg_pct = lg["FGM"] / lg["FGA"] * 100 if lg is not None and lg["FGA"] else np.nan
        pct = fgm / fga * 100 if fga else np.nan
        zone_stats.append((fgm, fga, pct, pct - lg_pct))

    fig, ax = plt.subplots(figsize=fig_size)

    # Zone fills: rasterize the court and color each pixel by its zone's differential
    gx, gy = np.meshgrid(np.linspace(-250, 250, 501), np.linspace(-47.5, 422.5, 471))
    zidx = _three_zone_index(gx, gy)
    fill = np.full(gx.shape, np.nan)
    for i, (_, _, _, diff) in enumerate(zone_stats):
        fill[zidx == i] = diff
    ax.imshow(
        np.ma.masked_invalid(fill), extent=_EXTENT, origin="lower",
        cmap=cmap, vmin=-max_diff, vmax=max_diff, alpha=0.85, zorder=1,
    )

    # Surface-colored gaps between zones
    gap = dict(color="white", lw=3, zorder=2)
    for side in (-1, 1):
        ax.plot([side * 220, side * 250], [92.5, 92.5], **gap)
        for deg in (72, 108):
            r = np.array([237.5, 470])
            ax.plot(r * np.cos(np.radians(deg)), r * np.sin(np.radians(deg)), **gap)

    draw_court(ax, color="#555555", lw=1.5)
    ax.set_ylim(-120, 422.5)

    made = threes[threes["SHOT_MADE_FLAG"] == 1]
    missed = threes[threes["SHOT_MADE_FLAG"] == 0]
    ax.scatter(missed["LOC_X"], missed["LOC_Y"], marker="x", s=36, c="#3a3a3a",
               linewidths=1.4, alpha=0.75, zorder=4, label=f"Missed ({len(missed)})")
    ax.scatter(made["LOC_X"], made["LOC_Y"], marker="o", s=60, c="#111111",
               edgecolors="white", linewidths=1.5, zorder=5, label=f"Made ({len(made)})")

    for (_, _, label, (lx, ly)), (fgm, fga, pct, diff) in zip(_THREE_ZONES, zone_stats):
        if not fga:
            continue
        ax.text(
            lx, ly, f"{label}\n{fgm}/{fga}  {pct:.0f}%\n{diff:+.1f} vs lg",
            ha="center", va="center", fontsize=9.5, color="#1a1a1a", zorder=6,
            bbox=dict(boxstyle="round,pad=0.35", fc="white", ec="none", alpha=0.9),
        )

    ax.legend(loc="lower center", bbox_to_anchor=(0.5, 0.0), ncol=2,
              fontsize=9, frameon=False)

    sm = plt.cm.ScalarMappable(cmap=cmap, norm=plt.Normalize(-max_diff, max_diff))
    cb = plt.colorbar(sm, ax=ax, shrink=0.5, pad=0.02)
    cb.set_label("3P% vs. league average (pct. pts)")
    cb.ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda x, _: f"{x:+.0f}"))

    ax.set_title(title, fontsize=15, fontweight="bold", pad=28)
    if subtitle:
        ax.text(0.5, 1.015, subtitle, transform=ax.transAxes, ha="center",
                va="bottom", fontsize=10.5, color="#444444")
    if footer:
        ax.text(0.5, -0.01, footer, transform=ax.transAxes, ha="center",
                va="top", fontsize=9.5, color="#444444", linespacing=1.6)

    fig.tight_layout()
    if save_path:
        fig.savefig(save_path, dpi=150, bbox_inches="tight", facecolor="white")
    return fig, ax


# Net-rating tiers, best first: (label, lower bound, fill, text color)
_TIERS = [
    ("ELITE", 10, "#cfe3d8", "#2e6b52"),
    ("STRONG", 4, "#e1e8d3", "#5b6b3a"),
    ("MIDDLE", -4, "#e8e4dc", "#666666"),
    ("SHAKY", -10, "#f0e3cf", "#8a6236"),
    ("STRUGGLING", -np.inf, "#eed8d4", "#9a4a48"),
]
# Clutch samples are tiny, so net ratings swing far wider; same tiers, wider cutoffs
CLUTCH_TIERS = [
    ("ELITE", 25, "#cfe3d8", "#2e6b52"),
    ("STRONG", 10, "#e1e8d3", "#5b6b3a"),
    ("MIDDLE", -10, "#e8e4dc", "#666666"),
    ("SHAKY", -25, "#f0e3cf", "#8a6236"),
    ("STRUGGLING", -np.inf, "#eed8d4", "#9a4a48"),
]
_TIER_BG = "#f6f2ea"
_TIER_INK = "#222222"
_TIER_ACCENT = "#2e7656"


def _spread_points(pts: np.ndarray, min_dist: float, bounds: tuple, iters: int = 400) -> np.ndarray:
    """Nudge overlapping points apart while pulling each gently back to its anchor."""
    pos = pts.astype(float).copy()
    # Identical points have no direction to push along; a tiny fixed offset breaks the tie
    pos += np.random.default_rng(0).normal(scale=min_dist * 1e-3, size=pos.shape)
    lo, hi = bounds
    for _ in range(iters):
        delta = pos[:, None, :] - pos[None, :, :]
        dist = np.hypot(delta[..., 0], delta[..., 1])
        np.fill_diagonal(dist, np.inf)
        overlap = np.clip(min_dist - dist, 0, None)
        if not overlap.any():
            break
        push = (delta / np.where(dist == 0, 1e-6, dist)[..., None]) * overlap[..., None] / 2
        pos += push.sum(axis=1) + 0.02 * (pts - pos)
        pos = np.clip(pos, lo + min_dist / 2, hi - min_dist / 2)
    return pos


def team_tiers_chart(
    df: pd.DataFrame,
    logos: dict,
    league_avg: float,
    tag: str,
    note: str = "",
    credit: str = "",
    title: str = "NBA TEAM TIERS",
    tiers: list | None = None,
    fig_size: tuple = (9, 16),
    logo_in: float = 0.5,
    save_path: str | None = None,
) -> tuple[plt.Figure, plt.Axes]:
    """
    Portrait offense-vs-defense scatter: ORtg on x, DRtg on y (inverted, so better
    defense is up), team logos as markers, diagonal bands shading net-rating tiers.

    Args:
        df:          Rows with abbreviation, OFF_RATING, DEF_RATING
        logos:       abbreviation -> RGBA array
        league_avg:  League points per 100 possessions; drawn as the dashed reference lines
        tag:         Text for the banner above the title, e.g. "ENTERING OCT 28"
        logo_in:     Logo size in inches
    """
    from matplotlib.offsetbox import AnnotationBbox, OffsetImage
    from matplotlib.patches import Rectangle

    tiers = tiers or _TIERS

    plt.rcParams["font.family"] = ["Arial", "DejaVu Sans"]  # DejaVu covers the ↗
    fig = plt.figure(figsize=fig_size, facecolor=_TIER_BG)

    # Header
    fig.patches.append(Rectangle((0.06, 0.948), 0.29, 0.03, transform=fig.transFigure,
                                 fc=_TIER_ACCENT, ec="none"))
    fig.text(0.205, 0.963, tag, ha="center", va="center", fontsize=15,
             fontweight="bold", color="white")
    fig.text(0.06, 0.905, title, ha="left", va="center", fontsize=46,
             fontweight="bold", color=_TIER_INK)
    fig.add_artist(plt.Line2D([0.06, 0.94], [0.866, 0.866], color="#cfc8ba", lw=1))
    fig.text(0.065, 0.845, "RATING / 100 POSS.", ha="left", va="center", fontsize=13,
             fontweight="bold", color=_TIER_INK)
    fig.text(0.935, 0.845, "BETTER TEAMS  ↗", ha="right", va="center", fontsize=13,
             fontweight="bold", color=_TIER_ACCENT)

    # Fit each axis to the teams independently so they fill the whole plot. The scales
    # differ, so the tier bands are steeper than 45° but still exact (net = ORtg - DRtg).
    ax_rect = [0.12, 0.275, 0.82, 0.545]
    ax_in = np.array([ax_rect[2] * fig_size[0], ax_rect[3] * fig_size[1]])
    pad_in = 0.45  # margin around the outermost logos, in inches
    pts = df[["OFF_RATING", "DEF_RATING"]].to_numpy()
    data_lo, data_hi = pts.min(axis=0), pts.max(axis=0)
    units_per_in = (data_hi - data_lo) / (ax_in - 2 * pad_in)  # per axis: [x, y]
    lo, hi = data_lo - pad_in * units_per_in, data_hi + pad_in * units_per_in

    ax = fig.add_axes(ax_rect)
    ax.set_xlim(lo[0], hi[0])
    ax.set_ylim(hi[1], lo[1])  # lower DRtg is better, so it goes on top
    ax.set_facecolor(_TIER_BG)

    # Tier bands: net = ORtg - DRtg, so each boundary is the line DRtg = ORtg - bound
    xs = np.array([lo.min() - 50, hi.max() + 50])
    bounds = [np.inf] + [t[1] for t in tiers]
    for (_, floor, fill, _), ceiling in zip(tiers, bounds):
        ax.fill_between(xs, xs - np.clip(ceiling, -100, 100), xs - np.clip(floor, -100, 100),
                        color=fill, lw=0, zorder=0)
        if np.isfinite(floor):
            ax.plot(xs, xs - floor, color="#c9c2b4", lw=0.8, zorder=1)

    ax.axvline(league_avg, color="#9a9488", lw=1, ls=(0, (4, 4)), zorder=1)
    ax.axhline(league_avg, color="#9a9488", lw=1, ls=(0, (4, 4)), zorder=1)
    ax.text(league_avg + 0.3, hi[1] - 0.4, f"LG AVG {league_avg:.1f}", ha="left", va="bottom",
            fontsize=9, color="#7d776c")

    # Logos, nudged apart where they collide, with a leader line back to the true spot
    # (spread in inches, since the two axes no longer share a scale)
    anchors = pts
    placed = _spread_points(anchors / units_per_in, logo_in * 1.08,
                            (lo / units_per_in, hi / units_per_in)) * units_per_in
    for abbr, (ax0, ay0), (px, py) in zip(df["abbreviation"], anchors, placed):
        if np.hypot((px - ax0) / units_per_in[0], (py - ay0) / units_per_in[1]) > logo_in * 0.15:
            ax.plot([ax0, px], [ay0, py], color="#77716a", lw=1, zorder=2)
            ax.scatter([ax0], [ay0], s=14, color="#77716a", zorder=2, lw=0)
        img = logos[abbr]
        zoom = logo_in * 72 / max(img.shape[:2])
        ax.add_artist(AnnotationBbox(OffsetImage(img, zoom=zoom), (px, py),
                                     frameon=False, zorder=3))

    ax.set_xticks(np.arange(np.ceil(lo[0] / 5) * 5, hi[0], 5))
    ax.set_yticks(np.arange(np.ceil(lo[1] / 5) * 5, hi[1], 5))
    ax.tick_params(length=0, labelsize=12, labelcolor="#6b665d", pad=8)
    for spine in ax.spines.values():
        spine.set_color("#cfc8ba")
    ax.set_xlabel("OFFENSIVE RATING  →", fontsize=14, fontweight="bold",
                  color=_TIER_INK, labelpad=14)
    ax.set_ylabel("DEFENSIVE RATING  →", fontsize=14, fontweight="bold",
                  color=_TIER_INK, labelpad=14)

    # Tier legend
    fig.text(0.065, 0.2, "TIERS BY NET RATING", ha="left", va="center", fontsize=14,
             fontweight="bold", color=_TIER_INK)
    box_w, gap = 0.162, 0.0125
    for i, ((label, floor, fill, ink), ceiling) in enumerate(zip(tiers, bounds)):
        x0 = 0.062 + i * (box_w + gap)
        fig.patches.append(Rectangle((x0, 0.157), box_w, 0.026, transform=fig.transFigure,
                                     fc=fill, ec="none"))
        fig.text(x0 + box_w / 2, 0.17, label, ha="center", va="center", fontsize=12,
                 fontweight="bold", color=ink)
        if not np.isfinite(ceiling):
            rng = f"≥ +{floor}"
        elif not np.isfinite(floor):
            rng = f"< −{abs(ceiling)}"
        else:
            rng = f"{floor:+d} to {ceiling:+d}".replace("-", "−")
        fig.text(x0 + box_w / 2, 0.14, rng, ha="center", va="center", fontsize=11,
                 color="#6b665d")

    if note:
        fig.text(0.065, 0.098, note, ha="left", va="center", fontsize=10.5,
                 color="#6b665d", linespacing=1.5)
    fig.text(0.065, 0.05, "SOURCE: NBA.COM/STATS", ha="left", va="center", fontsize=12,
             fontweight="bold", color="#77716a")
    if credit:
        fig.text(0.935, 0.05, credit, ha="right", va="center", fontsize=12,
                 fontweight="bold", color="#77716a")

    if save_path:
        fig.savefig(save_path, dpi=240, facecolor=_TIER_BG)
    return fig, ax


# Labels for players whose last name is too long to sit under a headshot
_SHORT_NAMES = {
    "Shai Gilgeous-Alexander": "SGA",
    "Giannis Antetokounmpo": "GIANNIS",
    "Victor Wembanyama": "WEMBY",
}


def _circle_headshot(img: np.ndarray, ring: str, ring_frac: float = 0.06) -> np.ndarray:
    """Crop a 1040x760 NBA headshot to a circle (face-centered) with a colored ring."""
    from matplotlib.colors import to_rgba

    h, w = img.shape[:2]
    side = h
    x0 = (w - side) // 2
    sq = img[:, x0:x0 + side].astype(float) / 255
    yy, xx = np.mgrid[:side, :side]
    r = np.hypot(xx - side / 2, yy - side / 2) / (side / 2)

    out = np.zeros((side, side, 4))
    out[...] = (0.93, 0.91, 0.87, 1.0)  # backdrop behind the cutout
    alpha = sq[..., 3:4]
    out[..., :3] = sq[..., :3] * alpha + out[..., :3] * (1 - alpha)
    out[r >= 1 - ring_frac] = to_rgba(ring)
    out[r >= 1, 3] = 0
    return out


def volume_efficiency_chart(
    df: pd.DataFrame,
    headshots: dict,
    league_ts: float,
    tag: str,
    note: str = "",
    credit: str = "",
    fig_size: tuple = (9, 16),
    head_in: float = 0.62,
    save_path: str | None = None,
) -> tuple[plt.Figure, plt.Axes]:
    """
    Portrait usage-vs-true-shooting scatter. Players with a headshot get a circular
    photo and name; everyone else is a plain dot.

    Args:
        df:         Rows with PLAYER_ID, PLAYER_NAME, USG_PCT, TS_PCT (as fractions)
        headshots:  PLAYER_ID -> RGBA array, for the players to call out
        league_ts:  League-wide true shooting %; sets each headshot's ring color
        tag:        Text for the banner above the title, e.g. "ENTERING NOV 2"
        head_in:    Headshot diameter in inches
    """
    from matplotlib.offsetbox import AnnotationBbox, OffsetImage
    from matplotlib.patches import Rectangle

    plt.rcParams["font.family"] = ["Arial", "DejaVu Sans"]
    fig = plt.figure(figsize=fig_size, facecolor=_TIER_BG)

    # Header
    fig.patches.append(Rectangle((0.06, 0.948), 0.29, 0.03, transform=fig.transFigure,
                                 fc=_TIER_ACCENT, ec="none"))
    fig.text(0.205, 0.963, tag, ha="center", va="center", fontsize=15,
             fontweight="bold", color="white")
    fig.text(0.06, 0.905, "VOLUME VS. EFFICIENCY", ha="left", va="center", fontsize=40,
             fontweight="bold", color=_TIER_INK)
    fig.add_artist(plt.Line2D([0.06, 0.94], [0.866, 0.866], color="#cfc8ba", lw=1))
    fig.text(0.065, 0.845, "NBA SCORERS", ha="left", va="center", fontsize=13,
             fontweight="bold", color=_TIER_INK)
    fig.text(0.935, 0.845, "MORE & BETTER  ↗", ha="right", va="center", fontsize=13,
             fontweight="bold", color=_TIER_ACCENT)

    usg = df["USG_PCT"].to_numpy() * 100
    ts = df["TS_PCT"].to_numpy() * 100
    league_ts *= 100

    ax_rect = [0.12, 0.215, 0.82, 0.605]
    ax_w_in, ax_h_in = ax_rect[2] * fig_size[0], ax_rect[3] * fig_size[1]
    pad = 2.5
    xlo, xhi = usg.min() - pad, usg.max() + pad
    # Extra room at the bottom so the lower quadrant captions clear the lowest player
    ylo, yhi = ts.min() - pad - 2, ts.max() + pad
    ax = fig.add_axes(ax_rect)
    ax.set_xlim(xlo, xhi)
    ax.set_ylim(ylo, yhi)
    ax.set_facecolor(_TIER_BG)

    # Quadrant captions in the corners
    corner = dict(fontsize=11, fontweight="bold", alpha=0.75)
    ax.text(xhi - 0.3, yhi - 0.4, "HEAVY LOAD, EFFICIENT", ha="right", va="top",
            color=_TIER_ACCENT, **corner)
    ax.text(xlo + 0.3, yhi - 0.4, "LIGHT LOAD, EFFICIENT", ha="left", va="top",
            color="#5b6b3a", **corner)
    ax.text(xhi - 0.3, ylo + 0.4, "HEAVY LOAD, INEFFICIENT", ha="right", va="bottom",
            color="#8a6236", **corner)
    ax.text(xlo + 0.3, ylo + 0.4, "LIGHT LOAD, INEFFICIENT", ha="left", va="bottom",
            color="#9a4a48", **corner)

    # The pack: plain dots
    called = df["PLAYER_ID"].isin(headshots).to_numpy()
    ax.scatter(usg[~called], ts[~called], s=70, color="#9a9488", edgecolor=_TIER_BG,
               lw=1.5, zorder=2)

    # Outliers: circular headshots, nudged apart, leader line back to the true spot
    x_per_in, y_per_in = (xhi - xlo) / ax_w_in, (yhi - ylo) / ax_h_in
    anchors = np.c_[usg[called] / x_per_in, ts[called] / y_per_in]  # inches, so spacing is round
    lab_in = 0.3  # room for the name below the photo
    placed = _spread_points(anchors, head_in + lab_in,
                            (np.array([xlo / x_per_in, ylo / y_per_in]),
                             np.array([xhi / x_per_in, yhi / y_per_in])))
    for (_, row), (ax0, ay0), (px, py) in zip(df[called].iterrows(), anchors, placed):
        a = (ax0 * x_per_in, ay0 * y_per_in)
        p = (px * x_per_in, py * y_per_in)
        good = row["TS_PCT"] * 100 >= league_ts
        ring = _TIER_ACCENT if good else "#9a4a48"
        if np.hypot(px - ax0, py - ay0) > head_in * 0.15:
            ax.plot([a[0], p[0]], [a[1], p[1]], color="#77716a", lw=1, zorder=3)
            ax.scatter([a[0]], [a[1]], s=14, color="#77716a", zorder=3, lw=0)
        img = _circle_headshot(headshots[row["PLAYER_ID"]], ring)
        zoom = head_in * 72 / img.shape[0]
        ax.add_artist(AnnotationBbox(OffsetImage(img, zoom=zoom), p, frameon=False, zorder=4))
        name = row["PLAYER_NAME"]
        ax.annotate(_SHORT_NAMES.get(name, name.split(" ", 1)[-1].upper()), p,
                    xytext=(0, -head_in * 72 / 2 - 2), textcoords="offset points",
                    ha="center", va="top", fontsize=8.5, fontweight="bold",
                    color=_TIER_INK, zorder=5)

    ax.xaxis.set_major_formatter(mticker.FuncFormatter(lambda v, _: f"{v:.0f}%"))
    ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda v, _: f"{v:.0f}%"))
    ax.set_xticks(np.arange(np.ceil(xlo / 5) * 5, xhi, 5))
    ax.set_yticks(np.arange(np.ceil(ylo / 5) * 5, yhi, 5))
    ax.tick_params(length=0, labelsize=12, labelcolor="#6b665d", pad=8)
    ax.grid(color="#e4ded2", lw=0.8, zorder=0)
    ax.set_axisbelow(True)
    for spine in ax.spines.values():
        spine.set_color("#cfc8ba")
    ax.set_xlabel("USAGE RATE  →", fontsize=14, fontweight="bold",
                  color=_TIER_INK, labelpad=14)
    ax.set_ylabel("TRUE SHOOTING %  →", fontsize=14, fontweight="bold",
                  color=_TIER_INK, labelpad=14)

    if note:
        fig.text(0.065, 0.105, note, ha="left", va="center", fontsize=10.5,
                 color="#6b665d", linespacing=1.5)
    fig.text(0.065, 0.05, "SOURCE: NBA.COM/STATS", ha="left", va="center", fontsize=12,
             fontweight="bold", color="#77716a")
    if credit:
        fig.text(0.935, 0.05, credit, ha="right", va="center", fontsize=12,
                 fontweight="bold", color="#77716a")

    if save_path:
        fig.savefig(save_path, dpi=240, facecolor=_TIER_BG)
    return fig, ax


# --- Single-game shot card (9:16, sized for TikTok / Reels / Shorts) ---
_CARD_BG = "#0e1116"
_CARD_COURT = "#3b4350"
_CARD_INK = "#f2f4f7"
_CARD_INK_2 = "#a3abb8"
_CARD_INK_3 = "#6b7380"
_CARD_MADE = "#2dd4bf"
_CARD_MISS = "#8a919c"

_CARD_ZONES = [
    ("AT THE RIM", ["Restricted Area"]),
    ("PAINT", ["In The Paint (Non-RA)"]),
    ("MIDRANGE", ["Mid-Range"]),
    ("THREE", ["Left Corner 3", "Right Corner 3", "Above the Break 3", "Backcourt"]),
]


def game_shot_card(
    shots: pd.DataFrame,
    player_name: str,
    stat_line: dict,
    matchup: str,
    result: str,
    headshot: np.ndarray | None = None,
    accent: str = _CARD_MADE,
    credit: str = "",
    save_path: str | None = None,
) -> tuple[plt.Figure, plt.Axes]:
    """
    Vertical 1080x1920 shot chart for one player's game. Made shots are filled dots,
    misses are gray X's, so make/miss never depends on color alone.

    Args:
        shots:       ShotChartDetail rows for the player in this game
        player_name: Display name
        stat_line:   Ordered {label: value} for the stat row, e.g. {"PTS": 52, ...};
                     the first entry is also the headline number
        matchup:     e.g. "VS DAL  ·  NOV 4, 2026"
        result:      e.g. "W 112–111"
        headshot:    Optional RGBA headshot (NBA CDN 1040x760)
        accent:      Color for made shots and highlights
        credit:      Byline at the bottom
    """
    fig = plt.figure(figsize=(9, 16), facecolor=_CARD_BG)

    # Header -------------------------------------------------------------
    text_x = 0.07
    if headshot is not None:
        hax = fig.add_axes((0.05, 0.835, 0.25, 0.25 * 9 / 16))
        hax.imshow(_card_headshot(headshot, accent))
        hax.axis("off")
        text_x = 0.33

    head_label, head_val = next(iter(stat_line.items()))
    fig.text(text_x, 0.935, player_name.upper(), color=_CARD_INK_2, fontsize=19,
             fontweight="bold", va="center")
    big = fig.text(text_x, 0.888, f"{head_val}", color=_CARD_INK, fontsize=74,
                   fontweight="heavy", va="center")
    big_box = big.get_window_extent(fig.canvas.get_renderer()).transformed(fig.transFigure.inverted())
    fig.text(big_box.x1 + 0.015, big_box.y0 + 0.016, head_label, color=accent,
             fontsize=30, fontweight="heavy", va="baseline")
    fig.text(text_x, 0.845, f"{matchup}   ·   {result}", color=_CARD_INK_2, fontsize=15,
             fontweight="bold", va="center")

    # Stat row -------------------------------------------------------------
    rest = list(stat_line.items())[1:]
    n = len(rest)
    x0, x1 = 0.06, 0.94
    for i, (label, val) in enumerate(rest):
        cx = x0 + (x1 - x0) * (i + 0.5) / n
        fig.text(cx, 0.775, str(val), color=_CARD_INK, fontsize=27, fontweight="heavy",
                 ha="center", va="center")
        fig.text(cx, 0.748, label, color=_CARD_INK_3, fontsize=13, fontweight="bold",
                 ha="center", va="center")
    fig.add_artist(plt.Line2D([0.06, 0.94], [0.725, 0.725], color=_CARD_COURT, lw=1))

    # Court ----------------------------------------------------------------
    ax = fig.add_axes((0.03, 0.27, 0.94, 0.45))
    ax.set_facecolor(_CARD_BG)
    draw_court(ax, color=_CARD_COURT, lw=2)
    ax.set_ylim(-60, 330)  # every shot here is inside ~30 ft; drop the empty backcourt strip

    made = shots[shots["SHOT_MADE_FLAG"] == 1]
    missed = shots[shots["SHOT_MADE_FLAG"] == 0]
    ax.scatter(missed["LOC_X"], missed["LOC_Y"], marker="x", s=110, c=_CARD_MISS,
               linewidths=2.5, zorder=3)
    ax.scatter(made["LOC_X"], made["LOC_Y"], marker="o", s=130, c=accent,
               edgecolors=_CARD_BG, linewidths=1.5, zorder=4)

    # Legend just under the court
    lx = 0.33
    fig.add_artist(plt.Line2D([lx], [0.255], marker="o", markersize=13, color=accent,
                              markeredgecolor=_CARD_BG, transform=fig.transFigure))
    fig.text(lx + 0.03, 0.255, f"MADE  {len(made)}", color=_CARD_INK_2, fontsize=14,
             fontweight="bold", va="center")
    fig.add_artist(plt.Line2D([lx + 0.22], [0.255], marker="x", markersize=12, color=_CARD_MISS,
                              markeredgewidth=3, transform=fig.transFigure))
    fig.text(lx + 0.25, 0.255, f"MISSED  {len(missed)}", color=_CARD_INK_2, fontsize=14,
             fontweight="bold", va="center")

    # Zone breakdown ---------------------------------------------------------
    for i, (label, zones) in enumerate(_CARD_ZONES):
        z = shots[shots["SHOT_ZONE_BASIC"].isin(zones)]
        fgm, fga = int(z["SHOT_MADE_FLAG"].sum()), len(z)
        cx = x0 + (x1 - x0) * (i + 0.5) / len(_CARD_ZONES)
        fig.text(cx, 0.205, f"{fgm}/{fga}", color=_CARD_INK, fontsize=24, fontweight="heavy",
                 ha="center", va="center")
        fig.text(cx, 0.18, label, color=_CARD_INK_3, fontsize=12, fontweight="bold",
                 ha="center", va="center")

    if credit:
        fig.text(0.5, 0.135, credit, color=_CARD_INK_3, fontsize=12, fontweight="bold",
                 ha="center", va="center")

    if save_path:
        fig.savefig(save_path, dpi=120, facecolor=_CARD_BG)
    return fig, ax


def _card_headshot(img: np.ndarray, ring: str) -> np.ndarray:
    """Circle-cropped headshot on a dark backdrop with an accent ring."""
    from matplotlib.colors import to_rgba

    out = _circle_headshot(img, ring, ring_frac=0.04)
    h, w = out.shape[:2]
    yy, xx = np.mgrid[:h, :w]
    r = np.hypot(xx - w / 2, yy - h / 2) / (w / 2)
    # _circle_headshot paints a light backdrop; swap it for a dark one inside the ring
    src = img[:, (img.shape[1] - img.shape[0]) // 2:][:, :h].astype(float) / 255
    alpha = src[..., 3:4]
    back = np.array(to_rgba("#1c222b")[:3])
    inner = r < 0.96
    out[inner, :3] = (src[..., :3] * alpha + back * (1 - alpha))[inner]
    return out


def mystery_shot_card(
    shots: pd.DataFrame,
    accent: str = _CARD_MADE,
    credit: str = "",
    save_path: str | None = None,
) -> tuple[plt.Figure, plt.Axes]:
    """
    Vertical 1080x1920 season shot chart with nothing that identifies the player: no
    name, headshot, team, games or dates. Meant as a "guess the player" video background,
    so the top of the frame is left clear for on-screen captions.

    Args:
        shots:   ShotChartDetail rows for the player
        accent:  Color for made shots
        credit:  Byline at the bottom
    """
    fig = plt.figure(figsize=(9, 16), facecolor=_CARD_BG)

    # Court ----------------------------------------------------------------
    ax = fig.add_axes((0.03, 0.30, 0.94, 0.47))
    ax.set_facecolor(_CARD_BG)
    draw_court(ax, color=_CARD_COURT, lw=2)
    # Same frame for every player so a series of cards lines up; heaves past ~33 ft
    # fall off the top but still count in the totals below
    ax.set_ylim(-60, 330)

    made = shots[shots["SHOT_MADE_FLAG"] == 1]
    missed = shots[shots["SHOT_MADE_FLAG"] == 0]
    ax.scatter(missed["LOC_X"], missed["LOC_Y"], marker="x", s=55, c=_CARD_MISS,
               linewidths=1.8, alpha=0.8, zorder=3)
    ax.scatter(made["LOC_X"], made["LOC_Y"], marker="o", s=70, c=accent,
               edgecolors=_CARD_BG, linewidths=1.0, alpha=0.9, zorder=4)

    # Legend just under the court
    lx = 0.33
    ly = 0.28
    fig.add_artist(plt.Line2D([lx], [ly], marker="o", markersize=13, color=accent,
                              markeredgecolor=_CARD_BG, transform=fig.transFigure))
    fig.text(lx + 0.03, ly, f"MADE  {len(made)}", color=_CARD_INK_2, fontsize=14,
             fontweight="bold", va="center")
    fig.add_artist(plt.Line2D([lx + 0.22], [ly], marker="x", markersize=12, color=_CARD_MISS,
                              markeredgewidth=3, transform=fig.transFigure))
    fig.text(lx + 0.25, ly, f"MISSED  {len(missed)}", color=_CARD_INK_2, fontsize=14,
             fontweight="bold", va="center")

    # Zone breakdown ---------------------------------------------------------
    x0, x1 = 0.06, 0.94
    for i, (label, zones) in enumerate(_CARD_ZONES):
        z = shots[shots["SHOT_ZONE_BASIC"].isin(zones)]
        fgm, fga = int(z["SHOT_MADE_FLAG"].sum()), len(z)
        pct = f"{fgm / fga * 100:.0f}%" if fga else "–"
        cx = x0 + (x1 - x0) * (i + 0.5) / len(_CARD_ZONES)
        fig.text(cx, 0.225, f"{fgm}/{fga}", color=_CARD_INK, fontsize=24, fontweight="heavy",
                 ha="center", va="center")
        fig.text(cx, 0.198, pct, color=accent, fontsize=15, fontweight="bold",
                 ha="center", va="center")
        fig.text(cx, 0.175, label, color=_CARD_INK_3, fontsize=12, fontweight="bold",
                 ha="center", va="center")

    if credit:
        fig.text(0.5, 0.135, credit, color=_CARD_INK_3, fontsize=12, fontweight="bold",
                 ha="center", va="center")

    if save_path:
        fig.savefig(save_path, dpi=120, facecolor=_CARD_BG)
    return fig, ax


def three_rate_chart(
    df: pd.DataFrame,
    logos: dict,
    league_rate: float,
    league_pct: float,
    tag: str,
    note: str = "",
    credit: str = "",
    fig_size: tuple = (9, 16),
    logo_in: float = 0.5,
    save_path: str | None = None,
) -> tuple[plt.Figure, plt.Axes]:
    """
    Portrait 3-point attempt rate vs. 3P% scatter with team logos as markers and
    dashed league-average lines splitting it into quadrants.

    Args:
        df:           Rows with abbreviation, FG3A_RATE, FG3_PCT (as fractions)
        logos:        abbreviation -> RGBA array
        league_rate:  League 3PA / FGA (fraction)
        league_pct:   League 3P% (fraction)
        tag:          Text for the banner above the title, e.g. "ENTERING NOV 9"
        logo_in:      Logo size in inches
    """
    from matplotlib.offsetbox import AnnotationBbox, OffsetImage
    from matplotlib.patches import Rectangle

    plt.rcParams["font.family"] = ["Arial", "DejaVu Sans"]
    fig = plt.figure(figsize=fig_size, facecolor=_TIER_BG)

    # Header
    fig.patches.append(Rectangle((0.06, 0.948), 0.29, 0.03, transform=fig.transFigure,
                                 fc=_TIER_ACCENT, ec="none"))
    fig.text(0.205, 0.963, tag, ha="center", va="center", fontsize=15,
             fontweight="bold", color="white")
    fig.text(0.06, 0.905, "THREE-POINT DIET", ha="left", va="center", fontsize=44,
             fontweight="bold", color=_TIER_INK)
    fig.add_artist(plt.Line2D([0.06, 0.94], [0.866, 0.866], color="#cfc8ba", lw=1))
    fig.text(0.065, 0.845, "NBA TEAMS", ha="left", va="center", fontsize=13,
             fontweight="bold", color=_TIER_INK)
    fig.text(0.935, 0.845, "MORE & BETTER  ↗", ha="right", va="center", fontsize=13,
             fontweight="bold", color=_TIER_ACCENT)

    rate = df["FG3A_RATE"].to_numpy() * 100
    pct = df["FG3_PCT"].to_numpy() * 100
    league_rate *= 100
    league_pct *= 100

    ax_rect = [0.12, 0.215, 0.82, 0.605]
    ax_w_in, ax_h_in = ax_rect[2] * fig_size[0], ax_rect[3] * fig_size[1]
    pad = 2.0
    xlo, xhi = rate.min() - pad, rate.max() + pad
    ylo, yhi = pct.min() - pad - 1, pct.max() + pad + 1  # room for corner captions
    ax = fig.add_axes(ax_rect)
    ax.set_xlim(xlo, xhi)
    ax.set_ylim(ylo, yhi)
    ax.set_facecolor(_TIER_BG)

    corner = dict(fontsize=11, fontweight="bold", alpha=0.75)
    ax.text(xhi - 0.3, yhi - 0.3, "LET IT FLY, MAKING THEM", ha="right", va="top",
            color=_TIER_ACCENT, **corner)
    ax.text(xlo + 0.3, yhi - 0.3, "PICKY, MAKING THEM", ha="left", va="top",
            color="#5b6b3a", **corner)
    ax.text(xhi - 0.3, ylo + 0.3, "LET IT FLY, MISSING", ha="right", va="bottom",
            color="#8a6236", **corner)
    ax.text(xlo + 0.3, ylo + 0.3, "FEW & MISSING", ha="left", va="bottom",
            color="#9a4a48", **corner)

    ax.axvline(league_rate, color="#9a9488", lw=1, ls=(0, (4, 4)), zorder=1)
    ax.axhline(league_pct, color="#9a9488", lw=1, ls=(0, (4, 4)), zorder=1)
    ax.text(league_rate + 0.2, yhi - 0.3, f"LG AVG {league_rate:.1f}%", ha="left",
            va="top", fontsize=9, color="#7d776c", rotation=90)
    ax.text(xlo + 0.3, league_pct + 0.1, f"LG AVG {league_pct:.1f}%", ha="left",
            va="bottom", fontsize=9, color="#7d776c")

    # Logos in inch space so the collision spacing is round; leader line to true spot
    x_per_in, y_per_in = (xhi - xlo) / ax_w_in, (yhi - ylo) / ax_h_in
    anchors = np.c_[rate / x_per_in, pct / y_per_in]
    placed = _spread_points(anchors, logo_in * 1.08,
                            (np.array([xlo / x_per_in, ylo / y_per_in]),
                             np.array([xhi / x_per_in, yhi / y_per_in])))
    for abbr, (ax0, ay0), (px, py) in zip(df["abbreviation"], anchors, placed):
        a = (ax0 * x_per_in, ay0 * y_per_in)
        p = (px * x_per_in, py * y_per_in)
        if np.hypot(px - ax0, py - ay0) > logo_in * 0.15:
            ax.plot([a[0], p[0]], [a[1], p[1]], color="#77716a", lw=1, zorder=2)
            ax.scatter([a[0]], [a[1]], s=14, color="#77716a", zorder=2, lw=0)
        img = logos[abbr]
        zoom = logo_in * 72 / max(img.shape[:2])
        ax.add_artist(AnnotationBbox(OffsetImage(img, zoom=zoom), p,
                                     frameon=False, zorder=3))

    fmt = mticker.FuncFormatter(lambda v, _: f"{v:.0f}%")
    ax.xaxis.set_major_formatter(fmt)
    ax.yaxis.set_major_formatter(fmt)
    ax.set_xticks(np.arange(np.ceil(xlo / 5) * 5, xhi, 5))
    ax.set_yticks(np.arange(np.ceil(ylo / 2) * 2, yhi, 2))
    ax.tick_params(length=0, labelsize=12, labelcolor="#6b665d", pad=8)
    ax.grid(color="#e4ded2", lw=0.8, zorder=0)
    ax.set_axisbelow(True)
    for spine in ax.spines.values():
        spine.set_color("#cfc8ba")
    ax.set_xlabel("3PT ATTEMPT RATE (3PA / FGA)  →", fontsize=14, fontweight="bold",
                  color=_TIER_INK, labelpad=14)
    ax.set_ylabel("3PT %  →", fontsize=14, fontweight="bold",
                  color=_TIER_INK, labelpad=14)

    if note:
        fig.text(0.065, 0.12, note, ha="left", va="center", fontsize=10.5,
                 color="#6b665d", linespacing=1.5)
    fig.text(0.065, 0.05, "SOURCE: NBA.COM/STATS", ha="left", va="center", fontsize=12,
             fontweight="bold", color="#77716a")
    if credit:
        fig.text(0.935, 0.05, credit, ha="right", va="center", fontsize=12,
                 fontweight="bold", color="#77716a")

    if save_path:
        fig.savefig(save_path, dpi=240, facecolor=_TIER_BG)
    return fig, ax


def pace_three_rate_chart(
    df: pd.DataFrame,
    logos: dict,
    league_pace: float,
    league_rate: float,
    tag: str,
    note: str = "",
    credit: str = "",
    fig_size: tuple = (9, 16),
    logo_in: float = 0.5,
    save_path: str | None = None,
) -> tuple[plt.Figure, plt.Axes]:
    """
    Portrait pace vs. 3-point attempt rate scatter with team logos as markers and
    dashed league-average lines splitting it into quadrants.

    Args:
        df:           Rows with abbreviation, PACE, FG3A_RATE (fraction)
        logos:        abbreviation -> RGBA array
        league_pace:  League possessions per 48 minutes
        league_rate:  League 3PA / FGA (fraction)
        tag:          Text for the banner above the title, e.g. "ENTERING NOV 18"
        logo_in:      Logo size in inches
    """
    from matplotlib.offsetbox import AnnotationBbox, OffsetImage
    from matplotlib.patches import Rectangle

    plt.rcParams["font.family"] = ["Arial", "DejaVu Sans"]
    fig = plt.figure(figsize=fig_size, facecolor=_TIER_BG)

    # Header
    fig.patches.append(Rectangle((0.06, 0.948), 0.29, 0.03, transform=fig.transFigure,
                                 fc=_TIER_ACCENT, ec="none"))
    fig.text(0.205, 0.963, tag, ha="center", va="center", fontsize=15,
             fontweight="bold", color="white")
    fig.text(0.06, 0.905, "PACE & SPACE", ha="left", va="center", fontsize=44,
             fontweight="bold", color=_TIER_INK)
    fig.add_artist(plt.Line2D([0.06, 0.94], [0.866, 0.866], color="#cfc8ba", lw=1))
    fig.text(0.065, 0.845, "NBA TEAMS", ha="left", va="center", fontsize=13,
             fontweight="bold", color=_TIER_INK)
    fig.text(0.935, 0.845, "FASTER & MORE THREES  ↗", ha="right", va="center",
             fontsize=13, fontweight="bold", color=_TIER_ACCENT)

    pace = df["PACE"].to_numpy()
    rate = df["FG3A_RATE"].to_numpy() * 100
    league_rate *= 100

    ax_rect = [0.12, 0.215, 0.82, 0.605]
    ax_w_in, ax_h_in = ax_rect[2] * fig_size[0], ax_rect[3] * fig_size[1]
    xpad = (pace.max() - pace.min()) * 0.12
    ypad = (rate.max() - rate.min()) * 0.12
    xlo, xhi = pace.min() - xpad, pace.max() + xpad
    ylo, yhi = rate.min() - ypad * 1.6, rate.max() + ypad * 1.6  # room for corner captions
    ax = fig.add_axes(ax_rect)
    ax.set_xlim(xlo, xhi)
    ax.set_ylim(ylo, yhi)
    ax.set_facecolor(_TIER_BG)

    dx, dy = (xhi - xlo) * 0.015, (yhi - ylo) * 0.01
    corner = dict(fontsize=11, fontweight="bold", alpha=0.75)
    ax.text(xhi - dx, yhi - dy, "RUN & GUN", ha="right", va="top",
            color=_TIER_ACCENT, **corner)
    ax.text(xlo + dx, yhi - dy, "PATIENT BOMBERS", ha="left", va="top",
            color="#5b6b3a", **corner)
    ax.text(xhi - dx, ylo + dy, "RUN TO THE RIM", ha="right", va="bottom",
            color="#8a6236", **corner)
    ax.text(xlo + dx, ylo + dy, "GRIND IT OUT", ha="left", va="bottom",
            color="#9a4a48", **corner)

    ax.axvline(league_pace, color="#9a9488", lw=1, ls=(0, (4, 4)), zorder=1)
    ax.axhline(league_rate, color="#9a9488", lw=1, ls=(0, (4, 4)), zorder=1)
    ax.text(league_pace + dx * 0.6, yhi - dy * 6, f"LG AVG {league_pace:.1f}", ha="left",
            va="top", fontsize=9, color="#7d776c", rotation=90)
    ax.text(xlo + dx, league_rate + dy * 0.5, f"LG AVG {league_rate:.1f}%", ha="left",
            va="bottom", fontsize=9, color="#7d776c")

    # Logos in inch space so the collision spacing is round; leader line to true spot
    x_per_in, y_per_in = (xhi - xlo) / ax_w_in, (yhi - ylo) / ax_h_in
    anchors = np.c_[pace / x_per_in, rate / y_per_in]
    placed = _spread_points(anchors, logo_in * 1.08,
                            (np.array([xlo / x_per_in, ylo / y_per_in]),
                             np.array([xhi / x_per_in, yhi / y_per_in])))
    for abbr, (ax0, ay0), (px, py) in zip(df["abbreviation"], anchors, placed):
        a = (ax0 * x_per_in, ay0 * y_per_in)
        p = (px * x_per_in, py * y_per_in)
        if np.hypot(px - ax0, py - ay0) > logo_in * 0.15:
            ax.plot([a[0], p[0]], [a[1], p[1]], color="#77716a", lw=1, zorder=2)
            ax.scatter([a[0]], [a[1]], s=14, color="#77716a", zorder=2, lw=0)
        img = logos[abbr]
        zoom = logo_in * 72 / max(img.shape[:2])
        ax.add_artist(AnnotationBbox(OffsetImage(img, zoom=zoom), p,
                                     frameon=False, zorder=3))

    ax.xaxis.set_major_locator(mticker.MaxNLocator(6, integer=True))
    ax.yaxis.set_major_locator(mticker.MaxNLocator(7, integer=True))
    ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda v, _: f"{v:.0f}%"))
    ax.tick_params(length=0, labelsize=12, labelcolor="#6b665d", pad=8)
    ax.grid(color="#e4ded2", lw=0.8, zorder=0)
    ax.set_axisbelow(True)
    for spine in ax.spines.values():
        spine.set_color("#cfc8ba")
    ax.set_xlabel("PACE (POSSESSIONS PER 48 MIN)  →", fontsize=14, fontweight="bold",
                  color=_TIER_INK, labelpad=14)
    ax.set_ylabel("3PT ATTEMPT RATE (3PA / FGA)  →", fontsize=14, fontweight="bold",
                  color=_TIER_INK, labelpad=14)

    if note:
        fig.text(0.065, 0.12, note, ha="left", va="center", fontsize=10.5,
                 color="#6b665d", linespacing=1.5)
    fig.text(0.065, 0.05, "SOURCE: NBA.COM/STATS", ha="left", va="center", fontsize=12,
             fontweight="bold", color="#77716a")
    if credit:
        fig.text(0.935, 0.05, credit, ha="right", va="center", fontsize=12,
                 fontweight="bold", color="#77716a")

    if save_path:
        fig.savefig(save_path, dpi=240, facecolor=_TIER_BG)
    return fig, ax


def scoring_runs_chart(
    df: pd.DataFrame,
    logos: dict,
    league_avg: float,
    tag: str,
    min_run: int = 10,
    note: str = "",
    credit: str = "",
    fig_size: tuple = (9, 16),
    logo_in: float = 0.5,
    save_path: str | None = None,
) -> tuple[plt.Figure, plt.Axes]:
    """
    Portrait scatter of scoring runs made (x) vs. allowed (y, inverted so fewer allowed is
    up), both per game, team logos as markers, dashed lines at the league average.

    Args:
        df:          Rows with abbreviation, RUNS_FOR_PG, RUNS_AGAINST_PG
        logos:       abbreviation -> RGBA array
        league_avg:  League runs per team-game (same value for made and allowed)
        tag:         Text for the banner above the title, e.g. "ENTERING NOV 19"
        min_run:     Run threshold, used in the title and axis labels
        logo_in:     Logo size in inches
    """
    from matplotlib.offsetbox import AnnotationBbox, OffsetImage
    from matplotlib.patches import Rectangle

    plt.rcParams["font.family"] = ["Arial", "DejaVu Sans"]
    fig = plt.figure(figsize=fig_size, facecolor=_TIER_BG)

    # Header
    fig.patches.append(Rectangle((0.06, 0.948), 0.29, 0.03, transform=fig.transFigure,
                                 fc=_TIER_ACCENT, ec="none"))
    fig.text(0.205, 0.963, tag, ha="center", va="center", fontsize=15,
             fontweight="bold", color="white")
    fig.text(0.06, 0.905, f"{min_run}-0 RUNS", ha="left", va="center", fontsize=46,
             fontweight="bold", color=_TIER_INK)
    fig.add_artist(plt.Line2D([0.06, 0.94], [0.866, 0.866], color="#cfc8ba", lw=1))
    fig.text(0.065, 0.845, "PER GAME", ha="left", va="center", fontsize=13,
             fontweight="bold", color=_TIER_INK)
    fig.text(0.935, 0.845, "MORE RUNS, FEWER ALLOWED  ↗", ha="right", va="center",
             fontsize=13, fontweight="bold", color=_TIER_ACCENT)

    ax_rect = [0.12, 0.215, 0.82, 0.605]
    ax_in = np.array([ax_rect[2] * fig_size[0], ax_rect[3] * fig_size[1]])
    pad_in = np.array([0.45, 0.7])  # extra vertical room for the corner captions
    pts = df[["RUNS_FOR_PG", "RUNS_AGAINST_PG"]].to_numpy()
    data_lo, data_hi = pts.min(axis=0), pts.max(axis=0)
    units_per_in = (data_hi - data_lo) / (ax_in - 2 * pad_in)
    lo, hi = data_lo - pad_in * units_per_in, data_hi + pad_in * units_per_in

    ax = fig.add_axes(ax_rect)
    ax.set_xlim(lo[0], hi[0])
    ax.set_ylim(hi[1], lo[1])  # fewer runs allowed is better, so it goes on top
    ax.set_facecolor(_TIER_BG)

    dx, dy = (hi[0] - lo[0]) * 0.015, (hi[1] - lo[1]) * 0.01
    corner = dict(fontsize=11, fontweight="bold", alpha=0.75)
    ax.text(hi[0] - dx, lo[1] + dy, "WAVE MAKERS", ha="right", va="top",
            color=_TIER_ACCENT, **corner)
    ax.text(lo[0] + dx, lo[1] + dy, "STEADY", ha="left", va="top",
            color="#5b6b3a", **corner)
    ax.text(hi[0] - dx, hi[1] - dy, "ROLLER COASTERS", ha="right", va="bottom",
            color="#8a6236", **corner)
    ax.text(lo[0] + dx, hi[1] - dy, "GETTING RUN OVER", ha="left", va="bottom",
            color="#9a4a48", **corner)

    # Break-even diagonal: as many runs made as allowed
    xs = np.array([min(lo) - 5, max(hi) + 5])
    ax.plot(xs, xs, color="#d6cfc1", lw=1, zorder=1)
    ax.axvline(league_avg, color="#9a9488", lw=1, ls=(0, (4, 4)), zorder=1)
    ax.axhline(league_avg, color="#9a9488", lw=1, ls=(0, (4, 4)), zorder=1)
    ax.text(league_avg + dx * 0.6, hi[1] - dy * 6, f"LG AVG {league_avg:.2f}", ha="left",
            va="bottom", fontsize=9, color="#7d776c", rotation=90)
    ax.text(hi[0] - dx, league_avg - dy * 0.5, f"LG AVG {league_avg:.2f}", ha="right",
            va="bottom", fontsize=9, color="#7d776c")

    # Logos, nudged apart in inch space, with a leader line back to the true spot
    placed = _spread_points(pts / units_per_in, logo_in * 1.08,
                            (lo / units_per_in, hi / units_per_in)) * units_per_in
    for abbr, (ax0, ay0), (px, py) in zip(df["abbreviation"], pts, placed):
        if np.hypot((px - ax0) / units_per_in[0], (py - ay0) / units_per_in[1]) > logo_in * 0.15:
            ax.plot([ax0, px], [ay0, py], color="#77716a", lw=1, zorder=2)
            ax.scatter([ax0], [ay0], s=14, color="#77716a", zorder=2, lw=0)
        img = logos[abbr]
        zoom = logo_in * 72 / max(img.shape[:2])
        ax.add_artist(AnnotationBbox(OffsetImage(img, zoom=zoom), (px, py),
                                     frameon=False, zorder=3))

    for axis in (ax.xaxis, ax.yaxis):
        axis.set_major_locator(mticker.MaxNLocator(8, steps=[1, 2, 5, 10]))
        axis.set_major_formatter(mticker.FuncFormatter(lambda v, _: f"{v:.1f}"))
    ax.tick_params(length=0, labelsize=12, labelcolor="#6b665d", pad=8)
    ax.grid(color="#e4ded2", lw=0.8, zorder=0)
    ax.set_axisbelow(True)
    for spine in ax.spines.values():
        spine.set_color("#cfc8ba")
    ax.set_xlabel(f"{min_run}-0+ RUNS MADE PER GAME  →", fontsize=14, fontweight="bold",
                  color=_TIER_INK, labelpad=14)
    ax.set_ylabel(f"←  {min_run}-0+ RUNS ALLOWED PER GAME", fontsize=14, fontweight="bold",
                  color=_TIER_INK, labelpad=14)

    if note:
        fig.text(0.065, 0.12, note, ha="left", va="center", fontsize=10.5,
                 color="#6b665d", linespacing=1.5)
    fig.text(0.065, 0.05, "SOURCE: NBA.COM/STATS PLAY-BY-PLAY", ha="left", va="center",
             fontsize=12, fontweight="bold", color="#77716a")
    if credit:
        fig.text(0.935, 0.05, credit, ha="right", va="center", fontsize=12,
                 fontweight="bold", color="#77716a")

    if save_path:
        fig.savefig(save_path, dpi=240, facecolor=_TIER_BG)
    return fig, ax


# --- Zone leaders (9:16) ------------------------------------------------------

# (label, fill, headshot center, label side). The fill groups zones by shot type.
_LEADER_ZONES = [
    ("AT THE RIM", "#cfe3d8", (0, 2), "below"),
    ("PAINT", "#dfe6d2", (0, 98), "above"),
    ("LEFT BASELINE MID", "#ece4d3", (-150, 30), "below"),
    ("LEFT ELBOW MID", "#ece4d3", (-112, 172), "below"),
    ("RIGHT ELBOW MID", "#ece4d3", (112, 172), "below"),
    ("RIGHT BASELINE MID", "#ece4d3", (150, 30), "below"),
    ("LEFT CORNER 3", "#f0e0c8", (-247, 30), "below"),
    ("LEFT WING 3", "#f0e0c8", (-200, 262), "below"),
    ("TOP OF KEY 3", "#f0e0c8", (0, 322), "below"),
    ("RIGHT WING 3", "#f0e0c8", (200, 262), "below"),
    ("RIGHT CORNER 3", "#f0e0c8", (247, 30), "below"),
]
_BASELINE_DEG = 40  # midrange below this angle from the baseline counts as "baseline"


def leader_zone_index(df: pd.DataFrame) -> np.ndarray:
    """
    Index into _LEADER_ZONES for each shot (-1 = backcourt). The NBA's own
    SHOT_ZONE_BASIC decides rim / paint / midrange / three; the left-right and
    baseline-elbow-wing splits come from the shot's angle around the basket.
    """
    x, y = df["LOC_X"].to_numpy(), df["LOC_Y"].to_numpy()
    basic = df["SHOT_ZONE_BASIC"].to_numpy()
    ang = np.degrees(np.arctan2(y, x))            # 0 = right baseline, 180 = left
    low = np.degrees(np.arctan2(y, np.abs(x))) < _BASELINE_DEG

    zone = np.full(len(df), -1)
    zone[basic == "Restricted Area"] = 0
    zone[basic == "In The Paint (Non-RA)"] = 1
    mid = basic == "Mid-Range"
    zone[mid & (x < 0) & low] = 2
    zone[mid & (x < 0) & ~low] = 3
    zone[mid & (x >= 0) & ~low] = 4
    zone[mid & (x >= 0) & low] = 5
    zone[basic == "Left Corner 3"] = 6
    atb = basic == "Above the Break 3"
    zone[atb & (ang >= 108)] = 7
    zone[atb & (ang >= 72) & (ang < 108)] = 8
    zone[atb & (ang < 72)] = 9
    zone[basic == "Right Corner 3"] = 10
    return zone


def _leader_zone_grid(x: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Same zones as leader_zone_index, from court geometry, for shading the floor."""
    r = np.hypot(x, y)
    ang = np.degrees(np.arctan2(y, x))
    low = np.degrees(np.arctan2(y, np.abs(x))) < _BASELINE_DEG
    corner = (np.abs(x) >= 220) & (y <= 90)
    three = corner | (r >= 237.5)
    rim = ((r <= 40) & (y >= 0)) | ((np.abs(x) <= 40) & (y < 0))
    paint = (np.abs(x) <= 80) & (y <= 142.5) & ~rim

    zone = np.full(x.shape, -1)
    mid = ~three & ~rim & ~paint
    zone[mid & (x < 0) & low] = 2
    zone[mid & (x < 0) & ~low] = 3
    zone[mid & (x >= 0) & ~low] = 4
    zone[mid & (x >= 0) & low] = 5
    zone[paint] = 1
    zone[rim] = 0
    zone[corner & (x < 0)] = 6
    atb = three & ~corner
    zone[atb & (ang >= 108)] = 7
    zone[atb & (ang >= 72) & (ang < 108)] = 8
    zone[atb & (ang < 72)] = 9
    zone[corner & (x > 0)] = 10
    return zone


def _short_name(name: str) -> str:
    return _SHORT_NAMES.get(name, name.split(" ", 1)[-1].upper())


def zone_leaders_chart(
    leaders: pd.DataFrame,
    headshots: dict,
    tag: str,
    season: str,
    note: str = "",
    credit: str = "",
    title: str = "WHO OWNS EACH ZONE",
    subtitle: str = "MOST MADE FIELD GOALS BY ZONE",
    fig_size: tuple = (9, 16),
    head_in: float = 1.02,
    save_path: str | None = None,
) -> tuple[plt.Figure, plt.Axes]:
    """
    Portrait half-court split into 11 zones, each showing the headshot of the player
    with the most made field goals there, plus a leaderboard table underneath.

    Args:
        leaders:    One row per zone, in _LEADER_ZONES order, with PLAYER_ID,
                    PLAYER_NAME, TEAM, FGM, FGA, RUNNER_UP, RUNNER_UP_FGM.
                    Assist mode: AST, TOP_TARGET, TOP_TARGET_AST, RUNNER_UP,
                    RUNNER_UP_AST instead of the FGM/FGA columns.
        headshots:  PLAYER_ID -> RGBA array
        tag:        Text for the banner above the title, e.g. "ENTERING NOV 10"
        season:     Shown top-right, e.g. "2026-27"
        head_in:    Headshot diameter in inches
    """
    from matplotlib.colors import ListedColormap
    from matplotlib.offsetbox import AnnotationBbox, OffsetImage
    from matplotlib.patches import Rectangle

    plt.rcParams["font.family"] = ["Arial", "DejaVu Sans"]
    fig = plt.figure(figsize=fig_size, facecolor=_TIER_BG)

    # Header
    fig.patches.append(Rectangle((0.06, 0.948), 0.29, 0.03, transform=fig.transFigure,
                                 fc=_TIER_ACCENT, ec="none"))
    fig.text(0.205, 0.963, tag, ha="center", va="center", fontsize=15,
             fontweight="bold", color="white")
    fig.text(0.06, 0.905, title, ha="left", va="center", fontsize=42,
             fontweight="bold", color=_TIER_INK)
    fig.add_artist(plt.Line2D([0.06, 0.94], [0.866, 0.866], color="#cfc8ba", lw=1))
    fig.text(0.065, 0.845, subtitle, ha="left", va="center",
             fontsize=13, fontweight="bold", color=_TIER_INK)
    fig.text(0.935, 0.845, season, ha="right", va="center", fontsize=13,
             fontweight="bold", color=_TIER_ACCENT)

    # Court ------------------------------------------------------------------
    ax_rect = (0.03, 0.405, 0.94, 0.42)
    xlim = (-285, 285)
    units_per_in = (xlim[1] - xlim[0]) / (ax_rect[2] * fig_size[0])
    y_span = units_per_in * ax_rect[3] * fig_size[1]
    ylim = (-64, -64 + y_span)
    ax = fig.add_axes(ax_rect)
    ax.set_facecolor(_TIER_BG)

    top = min(ylim[1], 422.5)
    gx, gy = np.meshgrid(np.linspace(-250, 250, 1001), np.linspace(-47.5, top, 941))
    grid = _leader_zone_grid(gx, gy)
    ax.imshow(grid, extent=(-250, 250, -47.5, top), origin="lower", vmin=0, vmax=10,
              cmap=ListedColormap([z[1] for z in _LEADER_ZONES]), zorder=1,
              interpolation="nearest")

    # Background-colored gaps between zones that share a fill
    gap = dict(color=_TIER_BG, lw=4, zorder=2, solid_capstyle="butt")
    for deg in (72, 108):
        rr = np.array([237.5, 480])
        ax.plot(rr * np.cos(np.radians(deg)), rr * np.sin(np.radians(deg)), **gap)
    ax.plot([0, 0], [142.5, 237.5], **gap)
    for side in (-1, 1):
        ax.plot([side * 220, side * 250], [90, 90], **gap)
        t = np.radians(_BASELINE_DEG)
        rr = np.array([80 / np.cos(t), 237.5])
        ax.plot(side * rr * np.cos(t), rr * np.sin(t), **gap)

    draw_court(ax, color="#8f887a", lw=1.6)
    ax.set_xlim(*xlim)
    ax.set_ylim(*ylim)

    size = head_in * units_per_in  # headshot diameter in court units
    for (label, _, (cx, cy), side), (_, row) in zip(_LEADER_ZONES, leaders.iterrows()):
        img = _circle_headshot(headshots[row["PLAYER_ID"]], _TIER_ACCENT, ring_frac=0.05)
        ax.add_artist(AnnotationBbox(OffsetImage(img, zoom=head_in * 72 / img.shape[0]),
                                     (cx, cy), frameon=False, zorder=4))
        sign, va = (-1, "top") if side == "below" else (1, "bottom")
        # Double-barrelled surnames go on two lines so they stay inside the frame
        ax.text(cx, cy + sign * (size / 2 + 3),
                _short_name(row["PLAYER_NAME"]).replace("-", "-\n"),
                ha="center", va=va, fontsize=10.5, fontweight="bold", color=_TIER_INK,
                zorder=5, linespacing=1.0,
                bbox=dict(boxstyle="round,pad=0.18", fc=_TIER_BG, ec="none", alpha=0.85))

    # Leaderboard ------------------------------------------------------------
    assists = "AST" in leaders.columns
    if assists:
        cols = [(0.065, "left", "ZONE"), (0.335, "left", "LEADER"), (0.62, "right", "AST"),
                (0.65, "left", "TOP TARGET"), (0.80, "left", "NEXT UP")]
    else:
        cols = [(0.065, "left", "ZONE"), (0.335, "left", "LEADER"), (0.655, "right", "FGM"),
                (0.735, "right", "FG%"), (0.775, "left", "NEXT UP")]
    top_y, row_h = 0.378, 0.0222
    for x, ha, head in cols:
        fig.text(x, top_y, head, ha=ha, va="center", fontsize=10.5, fontweight="bold",
                 color="#77716a")
    fig.add_artist(plt.Line2D([0.06, 0.94], [top_y - row_h / 2] * 2, color="#cfc8ba", lw=1))
    for i, ((label, fill, _, _), (_, row)) in enumerate(zip(_LEADER_ZONES, leaders.iterrows())):
        y = top_y - row_h * (i + 1)
        fig.patches.append(Rectangle((0.065, y - 0.006), 0.012, 0.012,
                                     transform=fig.transFigure, fc=fill, ec="#b9b2a3", lw=0.6))
        fig.text(0.087, y, label, ha="left", va="center", fontsize=10.5,
                 fontweight="bold", color=_TIER_INK)
        fig.text(0.335, y, f"{row['PLAYER_NAME']}  ", ha="left", va="center", fontsize=11.5,
                 color=_TIER_INK)
        if assists:
            fig.text(0.62, y, f"{row['AST']}", ha="right", va="center", fontsize=12,
                     fontweight="bold", color=_TIER_ACCENT)
            fig.text(0.65, y, f"{_short_name(row['TOP_TARGET']).title()} {row['TOP_TARGET_AST']}",
                     ha="left", va="center", fontsize=10.5, color="#6b665d")
            fig.text(0.80, y, f"{_short_name(row['RUNNER_UP']).title()} {row['RUNNER_UP_AST']}",
                     ha="left", va="center", fontsize=10.5, color="#6b665d")
            continue
        fig.text(0.655, y, f"{row['FGM']}", ha="right", va="center", fontsize=12,
                 fontweight="bold", color=_TIER_ACCENT)
        fig.text(0.735, y, f"{row['FGM'] / row['FGA'] * 100:.0f}%", ha="right", va="center",
                 fontsize=11.5, color="#6b665d")
        fig.text(0.775, y, f"{_short_name(row['RUNNER_UP']).title()} {row['RUNNER_UP_FGM']}",
                 ha="left", va="center", fontsize=10.5, color="#6b665d")

    if note:
        fig.text(0.065, 0.092, note, ha="left", va="center", fontsize=10.5,
                 color="#6b665d", linespacing=1.5)
    fig.text(0.065, 0.05, "SOURCE: NBA.COM/STATS", ha="left", va="center", fontsize=12,
             fontweight="bold", color="#77716a")
    if credit:
        fig.text(0.935, 0.05, credit, ha="right", va="center", fontsize=12,
                 fontweight="bold", color="#77716a")

    if save_path:
        fig.savefig(save_path, dpi=240, facecolor=_TIER_BG)
    return fig, ax


# --- Scoring breakdown (9:16) -------------------------------------------------

# (column, legend label, fill, label ink), drawn left to right from the logo outward
_SCORING_SEGMENTS = [
    ("PAINT_PPG", "PAINT 2s", "#1f8a5a", "white"),
    ("MID_PPG", "MID-RANGE 2s", "#d4952a", _TIER_INK),
    ("THREE_PPG", "3s", "#2f6fb3", "white"),
    ("FT_PPG", "FREE THROWS", "#c4523a", "white"),
]


def scoring_breakdown_chart(
    df: pd.DataFrame,
    logos: dict,
    headshots: dict,
    tag: str,
    title: str = "HOW THEY SCORE",
    subtitle: str = "EACH TEAM'S LEADING SCORER",
    note: str = "",
    credit: str = "",
    fig_size: tuple = (9, 16),
    save_path: str | None = None,
) -> tuple[plt.Figure, plt.Axes]:
    """
    Portrait stacked horizontal bars: one row per player, points per game split into
    paint 2s, mid-range 2s, 3s and free throws. Team logo before each bar, circular
    headshot at its end, then PPG and name.

    Args:
        df:        Rows in display order with abbreviation, PLAYER_ID, PLAYER_NAME, PPG
                   and the per-game columns in _SCORING_SEGMENTS
        logos:     abbreviation -> RGBA array
        headshots: PLAYER_ID -> RGBA array (NBA CDN 1040x760)
        tag:       Text for the banner above the title, e.g. "ENTERING NOV 19"
    """
    from matplotlib.offsetbox import AnnotationBbox, OffsetImage
    from matplotlib.patches import Rectangle

    plt.rcParams["font.family"] = ["Arial", "DejaVu Sans"]
    fig = plt.figure(figsize=fig_size, facecolor=_TIER_BG)

    # Header
    fig.patches.append(Rectangle((0.06, 0.948), 0.29, 0.03, transform=fig.transFigure,
                                 fc=_TIER_ACCENT, ec="none"))
    fig.text(0.205, 0.963, tag, ha="center", va="center", fontsize=15,
             fontweight="bold", color="white")
    fig.text(0.06, 0.905, title, ha="left", va="center", fontsize=44,
             fontweight="bold", color=_TIER_INK)
    fig.add_artist(plt.Line2D([0.06, 0.94], [0.866, 0.866], color="#cfc8ba", lw=1))
    fig.text(0.065, 0.848, subtitle, ha="left", va="center", fontsize=13,
             fontweight="bold", color=_TIER_INK)
    fig.text(0.935, 0.848, "POINTS PER GAME", ha="right", va="center", fontsize=13,
             fontweight="bold", color=_TIER_ACCENT)

    # Legend: swatch + label, spaced by label width
    for x, (_, label, fill, _) in zip((0.065, 0.27, 0.515, 0.625), _SCORING_SEGMENTS):
        fig.patches.append(Rectangle((x, 0.818), 0.022, 0.0115, transform=fig.transFigure,
                                     fc=fill, ec="none"))
        fig.text(x + 0.03, 0.8238, label, ha="left", va="center", fontsize=11.5,
                 fontweight="bold", color="#4a463f")

    # Rows
    ax_rect = [0.04, 0.13, 0.92, 0.675]
    ax_w_in, ax_h_in = ax_rect[2] * fig_size[0], ax_rect[3] * fig_size[1]
    n = len(df)
    row_in = ax_h_in / n
    logo_space_in, tail_in = 0.5, 2.3  # room before the bar and after its end
    bar_in = ax_w_in - logo_space_in - tail_in
    ppg_max = df["PPG"].max()
    per_in = ppg_max / bar_in  # PPG per inch
    xlo, xhi = -logo_space_in * per_in, ppg_max + tail_in * per_in

    ax = fig.add_axes(ax_rect)
    ax.set_xlim(xlo, xhi)
    ax.set_ylim(n - 0.5, -0.5)
    ax.set_facecolor(_TIER_BG)
    ax.axis("off")

    for v in range(10, int(ppg_max) + 1, 10):
        ax.axvline(v, color="#e4ded2", lw=0.8, zorder=0)
        ax.text(v, n - 0.5 + 0.15, f"{v}", ha="center", va="top", fontsize=10,
                color="#9a9488")
    ax.axvline(0, color="#cfc8ba", lw=1, zorder=0)

    bar_h = 0.66
    shot_in = min(row_in * 0.95, 0.42)
    logo_in = min(row_in * 0.8, 0.34)
    for i, row in enumerate(df.itertuples(index=False)):
        left = 0.0
        for col, _, fill, ink in _SCORING_SEGMENTS:
            w = getattr(row, col)
            ax.barh(i, w, left=left, height=bar_h, color=fill, ec=_TIER_BG, lw=1.2, zorder=2)
            if w / per_in >= 0.3:
                ax.text(left + w / 2, i, f"{w:.1f}", ha="center", va="center", fontsize=8.5,
                        fontweight="bold", color=ink, zorder=3)
            left += w

        img = logos[row.abbreviation]
        ax.add_artist(AnnotationBbox(
            OffsetImage(img, zoom=logo_in * 72 / max(img.shape[:2])),
            (xlo + logo_space_in * per_in * 0.45, i), frameon=False, zorder=3))

        shot_x = left + (0.08 + shot_in / 2) * per_in
        face = _circle_headshot(headshots[row.PLAYER_ID], "#cfc8ba", ring_frac=0.05)
        ax.add_artist(AnnotationBbox(
            OffsetImage(face, zoom=shot_in * 72 / face.shape[0]),
            (shot_x, i), frameon=False, zorder=4))

        text_x = shot_x + (shot_in / 2 + 0.08) * per_in
        ppg = ax.text(text_x, i, f"{row.PPG:.1f}", ha="left", va="center", fontsize=14,
                      fontweight="bold", color=_TIER_INK, zorder=3)
        name = _SHORT_NAMES.get(row.PLAYER_NAME, row.PLAYER_NAME).upper()
        ax.annotate(name, xy=(1, 0.5), xycoords=ppg, xytext=(6, 0),
                    textcoords="offset points", ha="left", va="center", fontsize=9.5,
                    fontweight="bold", color="#6b665d")

    if note:
        fig.text(0.065, 0.085, note, ha="left", va="center", fontsize=10.5,
                 color="#6b665d", linespacing=1.5)
    fig.text(0.065, 0.035, "SOURCE: NBA.COM/STATS", ha="left", va="center", fontsize=12,
             fontweight="bold", color="#77716a")
    if credit:
        fig.text(0.935, 0.035, credit, ha="right", va="center", fontsize=12,
                 fontweight="bold", color="#77716a")

    if save_path:
        fig.savefig(save_path, dpi=240, facecolor=_TIER_BG)
    return fig, ax
