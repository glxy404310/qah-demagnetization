"""Analysis and publication-quality plotting for Phase 2 shape design."""
from __future__ import annotations

import argparse
import csv
import json
import os
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
os.environ.setdefault("MPLCONFIGDIR", str(SCRIPT_DIR / "archive_temp" / "matplotlib-cache"))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from verify_all_p_cutoff import production_meshes

RUNS_DIR = SCRIPT_DIR / "runs"
ANALYSIS_DIR = SCRIPT_DIR / "analysis"
FIGURES_DIR = SCRIPT_DIR / "figures"

GROUP_A_ORDER = [
    "ref_square",
    "ref_rect4",
    "strip_w80",
    "strip_w50",
    "strip_w40",
    "strip_w32",
    "strip_w20",
]

GROUP_B_ORDER = [
    "iso_400x20",
    "array_5x400x20_g10",
    "array_5x400x20_g20",
    "array_5x400x20_g40",
    "iso_200x50",
    "array_4x200x50_g10",
    "array_4x200x50_g20",
    "array_4x200x50_g40",
    "ref_circle",
    "ring_w58",
    "ring_w40",
    "slotted_frame",
]

GROUP_C_ORDER = [
    "hallbar_sharp",
    "hallbar_fillet",
    "hallbar_narrow_probe",
]

GROUP_D_DIR = SCRIPT_DIR / "runs_group_d"
GROUP_D_SHAPES = [
    "ref_square",
    "ref_rect4",
    "hallbar_narrow_probe",
    "ring_w40",
    "strip_w20",
]

GROUP_E_GPU_DIR = SCRIPT_DIR / "runs_group_e"
GROUP_E_OOMMF_DIR = SCRIPT_DIR / "runs_group_e_oommf"
GROUP_E_SHAPES = [
    "ref_square",
    "hallbar_narrow_probe",
    "ring_w40",
    "strip_w20",
]


def setup_style():
    plt.rcParams.update({
        "font.family": ["Microsoft YaHei", "SimHei", "DejaVu Sans"],
        "axes.unicode_minus": False,
        "font.size": 10,
        "axes.labelsize": 10.5,
        "axes.titlesize": 11.5,
        "xtick.labelsize": 9.5,
        "ytick.labelsize": 9.5,
        "legend.fontsize": 9.5,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "figure.facecolor": "white",
        "axes.facecolor": "white",
        "savefig.dpi": 300,
        "savefig.bbox": "tight",
    })


def load_run_summary(shape: str, cell_nm: float = 2.0, ku: float = 8e4, eps: float = 1e-3, tol: float = 0.01) -> dict[str, Any] | None:
    run_id = f"{shape}_{cell_nm:g}nm_Ku{ku/1e3:g}k_eps{eps:g}_tol{tol:g}"
    p = RUNS_DIR / run_id / "summary.json"
    if not p.exists():
        return None
    return json.loads(p.read_text(encoding="utf-8"))


def analyze_group_a() -> list[dict[str, Any]]:
    ANALYSIS_DIR.mkdir(parents=True, exist_ok=True)
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, Any]] = []
    for shape in GROUP_A_ORDER:
        s = load_run_summary(shape)
        if s is None:
            continue
        geo = s["geometry"]
        st = s["static"]
        hy = s["hysteresis"]
        hc = hy.get("coercivity") or {}
        nuc_raw = s.get("nucleation") or {}
        nuc = nuc_raw
        if nuc_raw and not nuc_raw.get("llg_flipped") and nuc_raw.get("retry_minus_1mT"):
            nuc = nuc_raw["retry_minus_1mT"]
        first_rev = (nuc.get("snapshots") or {}).get("first_reverse") or {}
        sp = first_rev.get("spatial_nm") or {}
        rows.append({
            "shape": shape,
            "lx_nm": geo["params"]["lx_nm"],
            "ly_nm": geo["params"]["ly_nm"],
            "w_nm": geo["min_width_nm"],
            "w_over_t": geo["width_over_thickness"],
            "w_over_lex": geo["width_over_lex"],
            "aspect_ratio": geo["aspect_ratio"],
            "area_nm2": geo["area_nm2"],
            "p_demag": s["p_demag"],
            "Nx": st["Nx"],
            "Ny": st["Ny"],
            "Nz_full": st["Nz"],
            "Nz_core": st["core_local_Nz"],
            "core_Hd_z_mT": st["core_Hd_z_mT"],
            "edge_Hd_z_mT": st["edge_Hd_z_mT"],
            "Mr_pos": hy["Mr_pos_over_Ms"],
            "Mr_neg": hy["Mr_neg_over_Ms"],
            "bc_down_mT": hy["refinement"].get("down", {}).get("brackets", {}).get("bulk_flip_bracket_mT"),
            "bc_up_mT": hy["refinement"].get("up", {}).get("brackets", {}).get("bulk_flip_bracket_mT"),
            "Hc_lo_mT": hc.get("Hc_bracket_mT", [None, None])[0],
            "Hc_hi_mT": hc.get("Hc_bracket_mT", [None, None])[1],
            "Hc_mid_mT": hc.get("Hc_mid_mT"),
            "llg_field_mT": nuc.get("b_target_mT"),
            "llg_flipped": nuc.get("llg_flipped"),
            "llg_min_mnorm": nuc.get("min_mean_m_norm"),
            "nuc_first_step": first_rev.get("step"),
            "nuc_first_cells": first_rev.get("reversed_cells"),
            "nuc_r_max_nm": sp.get("r_max"),
            "nuc_x_range_nm": [sp.get("x_min"), sp.get("x_max")] if sp else None,
            "nuc_y_range_nm": [sp.get("y_min"), sp.get("y_max")] if sp else None,
            "fallback_count": hy["fallback_count"],
            "elapsed_s": s["total_elapsed_s"],
            "disk_MB": s["disk_bytes"] / 1e6,
        })

    (ANALYSIS_DIR / "group_a_summary.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
    if rows:
        keys = list(rows[0].keys())
        with (ANALYSIS_DIR / "group_a_summary.csv").open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=keys)
            w.writeheader()
            w.writerows(rows)

    if len(rows) >= 2:
        plot_group_a(rows)
    return rows


def plot_group_a(rows: list[dict[str, Any]]):
    setup_style()
    ws = np.array([r["w_nm"] for r in rows], dtype=float)
    nz_full = np.array([r["Nz_full"] for r in rows], dtype=float)
    nz_core = np.array([r["Nz_core"] for r in rows], dtype=float)
    hc_mid = np.array([r["Hc_mid_mT"] for r in rows], dtype=float)
    hc_err = np.array([0.5 * (r["Hc_hi_mT"] - r["Hc_lo_mT"]) for r in rows], dtype=float)
    min_mn = np.array([r["llg_min_mnorm"] for r in rows], dtype=float)

    fig, axes = plt.subplots(1, 2, figsize=(12.6, 4.8), layout="constrained")
    fig.suptitle(r"Group A：等面积窄条带宽度扫描（$S=40{,}000\ \mathrm{nm}^2,\ t=4\ \mathrm{nm},\ K_u=8\times10^4\ \mathrm{J/m}^3$）", fontsize=12.5)

    # Panel 1: Nz full vs core
    ax = axes[0]
    ax.plot(ws, nz_core, "o-", color="#c92a2a", lw=2.0, ms=6.5, label=r"中心核心区局域 $N_z$（$r\leq\ell_{\mathrm{ex}}$）")
    ax.plot(ws, nz_full, "s--", color="#1864ab", lw=1.8, ms=6.0, label=r"全片体积平均 $N_z$")
    ax.set_xlabel("最小特征宽度 $w$ (nm)")
    ax.set_ylabel(r"面外退磁因子 $N_z$")
    ax.set_title("几何压缩对中心核心与全片退磁因子的作用")
    ax.invert_xaxis()
    ax.grid(True, alpha=0.25, linestyle=":")
    ax.legend(frameon=False, loc="lower left")

    # Top twin axis for w / l_ex
    ax_top = ax.twiny()
    ax_top.set_xlim(ax.get_xlim())
    ax_top.set_xticks(ws)
    ax_top.set_xticklabels([f"{w/9.403:.1f}" for w in ws], fontsize=8.5)
    ax_top.set_xlabel(r"$w / \ell_{\mathrm{ex}}$", fontsize=9.5)
    ax_top.spines["right"].set_visible(False)

    # Panel 2: Hc (1 mT bracket) and min |<m>|
    ax2 = axes[1]
    ax2.errorbar(ws, hc_mid, yerr=hc_err, fmt="o-", color="#0b7285", lw=2.0, ms=6.5, capsize=3.5, label=r"矫顽场 $H_c$（1 mT 夹逼）")
    for w_val, hc_val in zip(ws, hc_mid):
        ax2.annotate(f"{hc_val:.1f}", (w_val, hc_val), textcoords="offset points", xytext=((-12, 2) if w_val in (32, 40, 50) else (0, -14) if w_val == 80 else (0, 8)), ha="right" if w_val in (32, 40, 50) else "center", fontsize=8.5, color="#0b7285")
    ax2.set_xlabel("最小特征宽度 $w$ (nm)")
    ax2.set_ylabel(r"矫顽场 $\mu_0 H_c$ (mT)")
    ax2.set_title("1 mT 精细翻转场随条带宽度变化")
    ax2.margins(y=.15)
    ax2.invert_xaxis()
    ax2.grid(True, alpha=0.25, linestyle=":")

    ax2_r = ax2.twinx()
    ax2_r.plot(ws, min_mn, "^:", color="#e67700", lw=1.5, ms=5.5, label=r"LLG 翻转中途 $|\langle\mathbf{m}\rangle|_{\min}$")
    ax2_r.set_ylabel(r"最小平均磁化模长 $|\langle\mathbf{m}\rangle|_{\min}$", color="#e67700")
    ax2_r.tick_params(axis="y", colors="#e67700")
    ax2_r.set_ylim(0.0, 1.05)
    ax2_r.spines["top"].set_visible(False)

    h1, l1 = ax2.get_legend_handles_labels()
    h2, l2 = ax2_r.get_legend_handles_labels()
    ax2.legend(h1 + h2, l1 + l2, frameon=False, loc="upper left")

    out_png = FIGURES_DIR / "group_a_width_scan.png"
    fig.savefig(out_png)
    plt.close(fig)
    print(f"Saved {out_png}")


def analyze_group_b() -> list[dict[str, Any]]:
    ANALYSIS_DIR.mkdir(parents=True, exist_ok=True)
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, Any]] = []
    for shape in GROUP_B_ORDER:
        s = load_run_summary(shape)
        if s is None:
            continue
        geo = s["geometry"]
        st = s["static"]
        hy = s["hysteresis"]
        hc = hy.get("coercivity") or {}
        dn_br = hy["refinement"].get("down", {}).get("brackets", {})
        up_br = hy["refinement"].get("up", {}).get("brackets", {})
        nuc_raw = s.get("nucleation") or {}
        nuc = nuc_raw
        if nuc_raw and not nuc_raw.get("llg_any_reversed", nuc_raw.get("llg_flipped")) and nuc_raw.get("retry_minus_1mT"):
            nuc = nuc_raw["retry_minus_1mT"]
        fr = (nuc.get("snapshots") or {}).get("first_reverse") or {}
        sp = fr.get("spatial_nm") or {}
        dn_first = dn_br.get("first_reverse_bracket_mT")
        path = RUNS_DIR / s["run_id"]
        regions = json.loads((path / "static.json").read_text())["regions"]
        dn_rows = json.loads((path / "refine_down_1mT.json").read_text())
        full_idx = next(i for i, row in enumerate(dn_rows)
                        if row["reversed_frac"] >= .999 and row["mean_mz"] <= -.999)
        dn_full = [dn_rows[full_idx]["b_mT"], dn_rows[full_idx-1]["b_mT"]]
        if dn_br.get("full_flip_bracket_mT", dn_full) != dn_full:
            raise ValueError(f"Stale full-flip bracket in {path}")
        full_lo, full_hi = map(abs, reversed(dn_full))
        up_rows = json.loads((path / "refine_up_1mT.json").read_text())
        up_idx = next(i for i, row in enumerate(up_rows)
                      if row["positive_frac"] >= .999 and row["mean_mz"] >= .999)
        up_full = [up_rows[up_idx-1]["b_mT"], up_rows[up_idx]["b_mT"]]
        if up_br.get("full_flip_bracket_mT", up_full) != up_full:
            raise ValueError(f"Stale return bracket in {path}")
        rows.append({
            "shape": shape,
            "kind": geo["kind"],
            "box_nm": f"{geo['box_nm'][0]:g}x{geo['box_nm'][1]:g}",
            "area_nm2": geo["area_nm2"],
            "area_err_pct": geo["area_rel_err"] * 100.0,
            "min_w_nm": geo["min_width_nm"],
            "Nz_full": st["Nz"],
            "Nz_core": st.get("core_local_Nz"),
            "Mr_pos": hy["Mr_pos_over_Ms"],
            "first_rev_lo_mT": abs(dn_first[1]) if dn_first else None,
            "first_rev_hi_mT": abs(dn_first[0]) if dn_first else None,
            "first_rev_mid_mT": 0.5 * (abs(dn_first[0]) + abs(dn_first[1])) if dn_first else None,
            "Hc_lo_mT": hc.get("Hc_bracket_mT", [None, None])[0],
            "Hc_hi_mT": hc.get("Hc_bracket_mT", [None, None])[1],
            "Hc_mid_mT": hc.get("Hc_mid_mT"),
            "full_flip_lo_mT": full_lo,
            "full_flip_hi_mT": full_hi,
            "full_flip_mid_mT": (full_lo + full_hi) / 2,
            "first_rev_down_mT": dn_first,
            "first_rev_up_mT": up_br["first_reverse_bracket_mT"],
            "bulk_down_mT": dn_br["bulk_flip_bracket_mT"],
            "bulk_up_mT": up_br["bulk_flip_bracket_mT"],
            "full_flip_down_mT": dn_full,
            "full_flip_up_mT": up_full,
            "plateau_width_up_mT": up_full[1] - up_br["first_reverse_bracket_mT"][1],
            "plateau_width_mT": abs(dn_full[0] - dn_first[0]),
            "multi_step": dn_first != dn_full or any(
                row["converged"] and .05 < row["reversed_frac"] < .95 for row in dn_rows),
            **{f"{region}_Hd_z_mT": regions.get(region, {}).get("mean_Hd_z_mT")
               for region in ("midline_band", "bridge_mid", "strip_mid", "core", "outer_core")},
            "llg_field_mT": nuc.get("b_target_mT"),
            "llg_final_mz": nuc.get("final_mean_mz"),
            "llg_min_mnorm": nuc.get("min_mean_m_norm"),
            "nuc_r_range_nm": [round(sp["r_min"], 2), round(sp["r_max"], 2)] if sp else None,
            "fallback_count": hy["fallback_count"],
            "elapsed_s": s["total_elapsed_s"],
        })

    (ANALYSIS_DIR / "group_b_summary.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
    if rows:
        with (ANALYSIS_DIR / "group_b_summary.csv").open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)

    if len(rows) == len(GROUP_B_ORDER):
        plot_group_b(rows)
    return rows


def plot_group_b(rows: list[dict[str, Any]]):
    setup_style()
    by_name = {r["shape"]: r for r in rows}
    ref_sq = load_run_summary("ref_square")
    ref_w40 = load_run_summary("strip_w40")
    ref_w50 = load_run_summary("strip_w50")

    fig = plt.figure(figsize=(13.8, 6.3), layout="constrained")
    grid = fig.add_gridspec(1, 2, width_ratios=(1.08, 1))
    fig.suptitle("Group B   平行阵列与连通薄膜的翻转场（2 nm，区间中点 ± 0.5 mT）", fontsize=13)
    # Show the two families separately. Hollow markers reveal overlapping thresholds.
    left = grid[0].subgridspec(2, 1, hspace=.08)
    gaps = np.array([10, 20, 40])
    for panel, family, iso, title in (
        (0, "5x400x20", "iso_400x20", "5 × (400 × 20 nm)   中心条先翻转"),
        (1, "4x200x50", "iso_200x50", "4 × (200 × 50 nm)   内侧两条先翻转，外侧两条后翻转"),
    ):
        ax = fig.add_subplot(left[panel])
        sub = [by_name[f"array_{family}_g{g}"] for g in gaps]
        iso_hc = by_name[iso]["Hc_mid_mT"]
        ax.axhline(iso_hc, color="#687482", ls=":", lw=1.4, label="孤立单条")
        for field, label, color, fmt, size in [
            ("first_rev", "首次反向（降）", "#005a9c", "o-", 5),
            ("Hc", "整体过零", "#9a6100", "s--", 9),
            ("full_flip", "完全翻转（降）", "#ae3652", "^-", 6),
        ]:
            vals = [r[field + "_mid_mT"] for r in sub]
            ax.errorbar(gaps, vals, yerr=.5, fmt=fmt, color=color, lw=1.5, ms=size,
                        markerfacecolor="none" if field == "Hc" else color,
                        capsize=3, label=label)
        for gap, row in zip(gaps, sub):
            lo, hi = row["full_flip_lo_mT"], row["full_flip_hi_mT"]
            ax.annotate(f"{lo:.0f}–{hi:.0f}", (gap, row["full_flip_mid_mT"]),
                        xytext=(0, 8), textcoords="offset points", ha="center", fontsize=8, color="#96304a")
        ax.set_title(title, fontsize=10.5)
        ax.set_xticks(gaps)
        ax.margins(x=.10, y=.22)
        ax.set_ylabel("反向场幅值 (mT)")
        ax.grid(True, alpha=.25, linestyle=":")
        if panel == 1:
            ax.set_xlabel("条间隙 $g$ (nm)    ·    方框与圆点重合表示首次反向时已过零")
            ax.legend(loc="upper center", bbox_to_anchor=(.5, -.34), ncol=4, frameon=False,
                      fontsize=8.5, columnspacing=1.1)

    # Panel 2: Connected compact architectures vs baselines
    ax2 = fig.add_subplot(grid[1])
    comp_items = [
        ("实心圆\nref_circle", by_name["ref_circle"]["Hc_mid_mT"], by_name["ref_circle"]["Nz_full"], "#868e96"),
        ("方形基准\nref_square", ref_sq["hysteresis"]["coercivity"]["Hc_mid_mT"], ref_sq["static"]["Nz"], "#adb5bd"),
        ("长条 50 nm\nstrip_w50", ref_w50["hysteresis"]["coercivity"]["Hc_mid_mT"], ref_w50["static"]["Nz"], "#74c0fc"),
        ("圆环 w≈58\nring_w58", by_name["ring_w58"]["Hc_mid_mT"], by_name["ring_w58"]["Nz_full"], "#1c7ed6"),
        ("长条 40 nm\nstrip_w40", ref_w40["hysteresis"]["coercivity"]["Hc_mid_mT"], ref_w40["static"]["Nz"], "#63e6be"),
        ("连通开槽\nslotted_frame", by_name["slotted_frame"]["Hc_mid_mT"], by_name["slotted_frame"]["Nz_full"], "#0ca678"),
        ("圆环 w≈40\nring_w40", by_name["ring_w40"]["Hc_mid_mT"], by_name["ring_w40"]["Nz_full"], "#087f5b"),
    ]
    for i, (name, hc, _, color) in enumerate(comp_items):
        ax2.errorbar(hc, i, xerr=.5, fmt="o", color=color, ms=8, capsize=4, lw=1.8)
        ax2.text(hc+1.2, i, f"{hc:.1f}", va="center", fontsize=9)
    ax2.set_yticks(range(len(comp_items)), [x[0].replace("\n", "  ") for x in comp_items], fontsize=9)
    ax2.set_xlim(178, 214)
    ax2.set_xlabel(r"双支矫顽场 $\mu_0 H_c$ (mT)")
    ax2.set_title("近等面积连通结构与基准")
    ax2.grid(True, axis="x", alpha=.3, linestyle=":")

    out_png = FIGURES_DIR / "group_b_compact_comparison.png"
    fig.savefig(out_png)
    plt.close(fig)
    print(f"Saved {out_png}")


def analyze_group_c() -> list[dict[str, Any]]:
    ANALYSIS_DIR.mkdir(parents=True, exist_ok=True)
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, Any]] = []
    for shape in GROUP_C_ORDER:
        s = load_run_summary(shape)
        if s is None:
            continue
        run_dir = RUNS_DIR / s["run_id"]
        st_full = json.loads((run_dir / "static.json").read_text(encoding="utf-8"))
        geo = s["geometry"]
        st = s["static"]
        hy = s["hysteresis"]
        hc = hy.get("coercivity") or {}
        nuc = s.get("nucleation") or {}
        if nuc and not nuc.get("llg_any_reversed", nuc.get("llg_flipped")) and nuc.get("retry_minus_1mT"):
            nuc = nuc["retry_minus_1mT"]
        fr = (nuc.get("snapshots") or {}).get("first_reverse") or {}
        sp = fr.get("spatial_nm") or {}
        reg_cross = st_full["regions"]["cross_center"]
        reg_chan = st_full["regions"]["channel_mid"]
        rows.append({
            "shape": shape,
            "lc_nm": geo["params"]["lc_nm"],
            "wc_nm": geo["params"]["wc_nm"],
            "wp_nm": geo["params"]["wp_nm"],
            "rf_nm": geo["params"]["rf_nm"],
            "area_nm2": geo["area_nm2"],
            "area_err_pct": geo["area_rel_err"] * 100.0,
            "Nz_full": st["Nz"],
            "cross_Hd_z_mT": reg_cross["mean_Hd_z_mT"],
            "cross_Nz": reg_cross["local_Nz"],
            "chan_Hd_z_mT": reg_chan["mean_Hd_z_mT"],
            "chan_Nz": reg_chan["local_Nz"],
            "cross_minus_chan_mT": abs(reg_cross["mean_Hd_z_mT"]) - abs(reg_chan["mean_Hd_z_mT"]),
            "Hc_lo_mT": hc.get("Hc_bracket_mT", [None, None])[0],
            "Hc_hi_mT": hc.get("Hc_bracket_mT", [None, None])[1],
            "Hc_mid_mT": hc.get("Hc_mid_mT"),
            "llg_field_mT": nuc.get("b_target_mT"),
            "llg_min_mnorm": nuc.get("min_mean_m_norm"),
            "nuc_x_range_nm": [round(sp["x_min"], 1), round(sp["x_max"], 1)] if sp else None,
            "nuc_y_range_nm": [round(sp["y_min"], 1), round(sp["y_max"], 1)] if sp else None,
            "nuc_cells": fr.get("reversed_cells"),
            "fallback_count": hy["fallback_count"],
            "elapsed_s": s["total_elapsed_s"],
        })

    (ANALYSIS_DIR / "group_c_summary.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
    if rows:
        with (ANALYSIS_DIR / "group_c_summary.csv").open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)

    if len(rows) == 3:
        plot_group_c(rows)
    return rows


def plot_group_c(rows: list[dict[str, Any]]):
    setup_style()
    fig, axes = plt.subplots(3, 1, figsize=(10.5, 8.6), layout="constrained")
    fig.suptitle(r"Group C：六端 QAH Hall bar 静态退磁场 $\mu_0 H_{d,z}$ 云图与首次成核定位（2 nm，$w_c=50\ \mathrm{nm}$）", fontsize=12)

    titles = {
        "hallbar_sharp": "1. 直角宽探针（$w_p=50$ nm，直角）",
        "hallbar_fillet": "2. 圆角宽探针（$w_p=50$ nm，$r_f=12$ nm）",
        "hallbar_narrow_probe": "3. 颈缩窄探针（$w_p=20$ nm，$r_f=12$ nm）",
    }
    vmin, vmax = -372.0, -280.0
    im_last = None
    for ax, r in zip(axes, rows):
        run_id = f"{r['shape']}_2nm_Ku80k_eps0.001_tol0.01"
        run_dir = RUNS_DIR / run_id
        cfg = json.loads((run_dir / "config.json").read_text(encoding="utf-8"))
        hd = np.load(run_dir / "static_hd_z_mT_2d.npy")  # (nx, ny)
        ox, oy, _ = cfg["geometry"]["origin_nm"]
        lx, ly, _ = cfg["geometry"]["box_nm"]
        extent = [ox, ox + lx, oy, oy + ly]

        im = ax.imshow(hd.T, origin="lower", extent=extent, cmap="viridis", vmin=vmin, vmax=vmax, aspect="equal")
        im_last = im

        # Overlay first-reverse nucleation contour from LLG replay
        m_fr = np.load(run_dir / "nuc_first_reverse.npy")
        rev2d = (m_fr[..., 2].mean(axis=2) < 0.0).T
        nx, ny, _ = cfg["geometry"]["mesh_n"]
        xs = np.linspace(ox + 1.0, ox + lx - 1.0, nx)
        ys = np.linspace(oy + 1.0, oy + ly - 1.0, ny)
        ax.contour(xs, ys, rev2d.astype(float), levels=[0.5], colors=["#ff3b30"], linewidths=1.5)

        ax.set_title(
            f"{titles[r['shape']]}  |  交叉中心 {r['cross_Hd_z_mT']:.2f} mT vs 沟道 {r['chan_Hd_z_mT']:.2f} mT "
            f"| $H_c$=[{r['Hc_lo_mT']:.0f}, {r['Hc_hi_mT']:.0f}] mT（红圈：LLG 首次反向）",
            fontsize=10,
        )
        ax.set_xlim(-355, 355)
        ax.set_ylim(-90, 90)
        ax.set_ylabel("y (nm)")

    axes[-1].set_xlabel("x (nm)")
    if im_last is not None:
        cbar = fig.colorbar(im_last, ax=axes, shrink=0.85, pad=0.02)
        cbar.set_label(r"均匀 $+z$ 态静态退磁场 $\mu_0 H_{d,z}$ (mT)")

    out_png = FIGURES_DIR / "group_c_hallbar_comparison.png"
    fig.savefig(out_png)
    plt.close(fig)
    print(f"Saved {out_png}")


def analyze_group_d() -> list[dict[str, Any]]:
    if not GROUP_D_DIR.exists():
        return []
    ANALYSIS_DIR.mkdir(parents=True, exist_ok=True)
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, Any]] = []
    for d in sorted(GROUP_D_DIR.iterdir()):
        sp = d / "summary.json"
        if not sp.exists():
            continue
        j = json.loads(sp.read_text(encoding="utf-8"))
        hy = j["hysteresis"]
        zm = j["zero_multistate"]
        hc = hy.get("coercivity") or {}
        rows.append({
            "shape": j["shape"],
            "Ku_1e4": j["ku"] / 1e4,
            "Mr_pos": hy["Mr_pos_over_Ms"],
            "Mr_neg": hy["Mr_neg_over_Ms"],
            "first_reverse_down_mT": hy["refinement"]["down"]["brackets"]["first_reverse_bracket_mT"],
            "first_reverse_up_mT": hy["refinement"]["up"]["brackets"]["first_reverse_bracket_mT"],
            "bc_down_mT": hy["refinement"]["down"]["brackets"]["bulk_flip_bracket_mT"],
            "bc_up_mT": hy["refinement"]["up"]["brackets"]["bulk_flip_bracket_mT"],
            "Mr_abs_mz": hy["Mr_pos_abs_mz"],
            "Mr_rev_frac": hy["Mr_pos_rev_frac"],
            "Hc_lo_mT": hc.get("Hc_bracket_mT", [None, None])[0],
            "Hc_hi_mT": hc.get("Hc_bracket_mT", [None, None])[1],
            "Hc_mid_mT": hc.get("Hc_mid_mT"),
            "zero_lowest_state": zm["lowest_energy_state"],
            "zero_lowest_abs_mz": zm["lowest_mean_abs_mz"],
            "zero_lowest_mz": zm["lowest_mean_mz"],
            "zero_lowest_edens": zm["lowest_energy_density_J_m3"],
            "fallback_count": hy["fallback_count"],
            "elapsed_s": j["total_elapsed_s"],
        })

    rows.sort(key=lambda r: (GROUP_D_SHAPES.index(r["shape"]) if r["shape"] in GROUP_D_SHAPES else 99, -r["Ku_1e4"]))
    (ANALYSIS_DIR / "group_d_summary.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
    if rows:
        with (ANALYSIS_DIR / "group_d_summary.csv").open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)

    if len(rows) >= 15:
        plot_group_d(rows)
    return rows


def plot_group_d(rows: list[dict[str, Any]]):
    setup_style()
    style_map = {
        "ref_square": ("方形基准 200×200", "#868e96", "s", "--"),
        "ref_rect4": ("长方形基准 400×100", "#495057", "D", "-."),
        "hallbar_narrow_probe": ("窄探针 Hall bar", "#1c7ed6", "^", "-"),
        "ring_w40": ("无尖角圆环 w≈40", "#0ca678", "o", "-"),
        "strip_w20": ("极窄条带 2000×20", "#c92a2a", "*", "-"),
    }

    fig, axes = plt.subplots(1, 2, figsize=(12.2, 4.7), layout="constrained")
    fig.suptitle(r"Group D：弱各向异性临界区相图（$K_u$—形状面外稳定窗口，2 nm，$S=40{,}000\ \mathrm{nm}^2$）", fontsize=12)

    ku_inf = 5.654867  # 0.5 * mu0 * Ms^2 / 1e4
    for ax in axes:
        ax.axvline(ku_inf, color="#adb5bd", ls=":", lw=1.4, label=r"无限大膜临界点 $K_{u,\mathrm{crit}}^\infty=5.655$" if ax is axes[0] else None)

    for shape in GROUP_D_SHAPES:
        sub = sorted([r for r in rows if r["shape"] == shape], key=lambda r: r["Ku_1e4"])
        if not sub:
            continue
        lbl, col, mk, ls = style_map[shape]
        kus = np.array([r["Ku_1e4"] for r in sub], dtype=float)
        mrs = np.array([abs(r["Mr_pos"]) for r in sub], dtype=float)
        hcs = np.array([r["Hc_mid_mT"] for r in sub], dtype=float)
        ms = 8.5 if mk == "*" else 6.0
        axes[0].plot(kus, mrs, marker=mk, ls=ls, color=col, lw=2.0, ms=ms, label=lbl)
        axes[1].plot(kus, hcs, marker=mk, ls=ls, color=col, lw=2.0, ms=ms, label=lbl)

    axes[0].set_xlabel(r"单轴各向异性常数 $K_u\ (\times 10^4\ \mathrm{J/m}^3)$")
    axes[0].set_ylabel(r"撤场归一化面外剩磁 $|M_r|/M_s$")
    axes[0].set_title("面外单畴剩磁保持窗口对比")
    axes[0].set_ylim(-0.04, 1.07)
    axes[0].set_xlim(4.25, 8.2)
    axes[0].grid(True, alpha=0.25, linestyle=":")
    axes[0].legend(frameon=False, fontsize=8.5, loc="lower right")

    axes[1].set_xlabel(r"单轴各向异性常数 $K_u\ (\times 10^4\ \mathrm{J/m}^3)$")
    axes[1].set_ylabel(r"1 mT 矫顽场 $\mu_0 H_c$ (mT)")
    axes[1].set_title(r"矫顽场随 $K_u$ 衰减曲线")
    axes[1].set_xlim(4.25, 8.2)
    axes[1].set_ylim(-5, 245)
    axes[1].grid(True, alpha=0.25, linestyle=":")
    axes[1].legend(frameon=False, fontsize=8.5, loc="upper left")

    out_png = FIGURES_DIR / "group_d_ku_phase_diagram.png"
    fig.savefig(out_png)
    plt.close(fig)
    print(f"Saved {out_png}")


def resolve_m20_dir(explicit: Path | None = None) -> Path:
    candidates = [explicit] if explicit is not None else [
        RUNS_DIR / "fullflip_20261207_101705", RUNS_DIR / "repro_full"]
    for directory in candidates:
        if (directory / "1e-8.jsonl").is_file():
            return directory.resolve()
    raise FileNotFoundError(
        f"Missing M2-0 1e-8.jsonl in {', '.join(map(str, candidates))}. "
        "Run m20_tolerance_probe.py prepare and full as described in shape_design/README.md, "
        "then run analyze.py --m20-fullflip-dir simulations/shape_design/runs/repro_full.")


def source_path(path: Path) -> str:
    return (path.relative_to(SCRIPT_DIR) if path.is_relative_to(SCRIPT_DIR) else path).as_posix()


def square_replay(m20: Path):
    """Read the archived M2-0 trajectory and derive positions from its first reversed spins."""
    import torch

    traj = [json.loads(line) for line in (m20 / "1e-8.jsonl").read_text().splitlines()]
    first = next(row for row in traj if row["reversed_cells"])
    bulk = next(row for row in traj if row["mean_mz"] < 0)
    m = torch.load(m20 / f"first_reverse_{first['step']}.pt", map_location="cpu", weights_only=True).numpy()
    ix, iy, _ = np.where(m[..., 2] < 0)
    if len(ix) != first["reversed_cells"]:
        raise ValueError("M2-0 first-reversal snapshot mismatch")
    x, y = ix + .5 - m.shape[0]/2, iy + .5 - m.shape[1]/2
    radius = np.hypot(x, y)
    first["spatial_nm"] = {k + suffix: float(fn(v))
                           for k, v in (("x", x), ("y", y), ("r", radius))
                           for suffix, fn in (("_min", np.min), ("_max", np.max))}
    final = torch.load(m20 / f"converged_{traj[-1]['step']}.pt", map_location="cpu", weights_only=True)
    return {
        "b_target_mT": -185.,  # runs/fullflip_20261207_101705/RESULTS.md
        "snapshots": {"first_reverse": first, "bulk_flip": bulk},
        "converged_sustained": traj[-1]["streak"] >= 20,
        "max_step_dE_J": max(0., float(np.diff([row["energy_J"] for row in traj]).max())),
        "final_max_norm_err": float((final.norm(dim=-1)-1).abs().max()),
        "elapsed_s": traj[-1]["elapsed_s"], "total_steps": traj[-1]["step"],
    }


def spatial_summary(shape, base2, mesh1, m20):
    nuc2 = base2["nucleation"]
    nuc2 = nuc2.get("retry_minus_1mT", nuc2)
    if shape == "ref_square":
        source = m20
        nuc = square_replay(m20)
    else:
        source = GROUP_E_GPU_DIR / mesh1["run_id"]
        nuc = mesh1["nucleation"]
    if not nuc:
        raise ValueError(f"Missing 1 nm replay for {shape}")
    first = nuc["snapshots"]["first_reverse"]
    flip = mesh1["hysteresis"]["refinement"]["down"]["brackets"]["first_reverse_bracket_mT"][0]
    metrics = {
        "nuc_source_1nm": source_path(source),
        "llg_field_1nm_mT": nuc["b_target_mT"],
        "overdrive_1nm_mT": flip - nuc["b_target_mT"],
        "llg_field_2nm_mT": nuc2["b_target_mT"],
        "nuc_first_step_1nm": first["step"],
        "nuc_first_cells_1nm": first["reversed_cells"],
        "nuc_bulk_step_1nm": nuc["snapshots"]["bulk_flip"]["step"],
        "nuc_final_step_1nm": nuc["total_steps"],
        "nuc_converged_sustained_1nm": nuc["converged_sustained"],
        "nuc_max_step_dE_1nm_J": nuc["max_step_dE_J"],
        "nuc_energy_nonincreasing_1nm": nuc["max_step_dE_J"] == 0,
        "nuc_final_max_norm_err_1nm": nuc["final_max_norm_err"],
        "nuc_elapsed_1nm_s": nuc["elapsed_s"],
        "nuc_elapsed_first_1nm_s": first["elapsed_s"],
    }
    for cell, replay in [(1, nuc), (2, nuc2)]:
        pos = replay["snapshots"]["first_reverse"]["spatial_nm"]
        for key in "xyr":
            metrics[f"nuc_{key}_range_{cell}nm"] = [pos[key + suffix] for suffix in ("_min", "_max")]
    return metrics


def analyze_group_e(m20: Path) -> list[dict[str, Any]]:
    if not GROUP_E_GPU_DIR.exists():
        return []
    ANALYSIS_DIR.mkdir(parents=True, exist_ok=True)
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, Any]] = []
    for s in GROUP_E_SHAPES:
        base2 = json.loads((RUNS_DIR / f"{s}_2nm_Ku80k_eps0.001_tol0.01" / "summary.json").read_text(encoding="utf-8"))
        tol005 = json.loads((GROUP_E_GPU_DIR / f"{s}_2nm_Ku80k_eps0.001_tol0.005" / "summary.json").read_text(encoding="utf-8"))
        eps1e4 = json.loads((GROUP_E_GPU_DIR / f"{s}_2nm_Ku80k_eps0.0001_tol0.01" / "summary.json").read_text(encoding="utf-8"))
        eps1e2 = json.loads((GROUP_E_GPU_DIR / f"{s}_2nm_Ku80k_eps0.01_tol0.01" / "summary.json").read_text(encoding="utf-8"))
        mesh1 = json.loads((GROUP_E_GPU_DIR / f"{s}_1nm_Ku80k_eps0.001_tol0.01" / "summary.json").read_text(encoding="utf-8"))
        oommf_p = GROUP_E_OOMMF_DIR / f"{s}_2nm_oommf" / "summary.json"
        oommf = json.loads(oommf_p.read_text(encoding="utf-8")) if oommf_p.exists() else None

        nz_2 = base2["static"]["Nz"]
        nz_1 = mesh1["static"]["Nz"]
        mr_2 = base2["hysteresis"]["Mr_pos_over_Ms"]
        mr_1 = mesh1["hysteresis"]["Mr_pos_over_Ms"]
        hc_2 = base2["hysteresis"]["coercivity"]["Hc_bracket_mT"]
        hc_1 = mesh1["hysteresis"]["coercivity"]["Hc_bracket_mT"]
        hc_t = tol005["hysteresis"]["coercivity"]["Hc_bracket_mT"]
        hc_e4 = eps1e4["hysteresis"]["coercivity"]["Hc_bracket_mT"]
        hc_e2 = eps1e2["hysteresis"]["coercivity"]["Hc_bracket_mT"]

        oommf_nz = oommf["static"]["Nz_field"] if oommf else None
        oommf_mr = oommf["Mr_pos_over_Ms"] if oommf else None
        oommf_dn = oommf["down_flip_bracket_mT"] if oommf else None
        oommf_hc = [abs(oommf_dn[1]), abs(oommf_dn[0])] if oommf_dn else None

        rows.append({
            "shape": s,
            "Nz_2nm": nz_2,
            "Nz_1nm": nz_1,
            "dNz_mesh": abs(nz_1 - nz_2),
            "Mr_2nm": mr_2,
            "Mr_1nm": mr_1,
            "dMr_mesh": abs(mr_1 - mr_2),
            "Hc_2nm_std": hc_2,
            "Hc_1nm": hc_1,
            "Hc_tol005": hc_t,
            "Hc_eps1e4": hc_e4,
            "Hc_eps1e2": hc_e2,
            "Nz_oommf_2nm": oommf_nz,
            "dNz_oommf": abs(oommf_nz - nz_2) if oommf_nz is not None else None,
            "Mr_oommf_2nm": oommf_mr,
            "dMr_oommf": abs(oommf_mr - mr_2) if oommf_mr is not None else None,
            "Hc_oommf_2nm_down": oommf_hc,
            "fb_1nm": mesh1["hysteresis"]["fallback_count"],
            "time_1nm_s": mesh1["total_elapsed_s"],
            **spatial_summary(s, base2, mesh1, m20),
        })

    (ANALYSIS_DIR / "group_e_summary.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
    with (ANALYSIS_DIR / "group_e_summary.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    plot_group_e(rows)
    return rows


def plot_group_e(rows: list[dict[str, Any]]):
    setup_style()
    labels_map = {
        "ref_square": "方形基准\nref_square",
        "hallbar_narrow_probe": "窄探针霍尔条\nhallbar_narrow",
        "ring_w40": "无尖角圆环\nring_w40",
        "strip_w20": "极窄条带\nstrip_w20",
    }
    x = np.arange(len(rows))
    fig, axes = plt.subplots(1, 2, figsize=(13.6, 5.4), layout="constrained")
    fig.suptitle(r"Group E：最终推荐方案的跨网格（2→1 nm）、跨阈值、微扰与 OOMMF 2.0b0 交叉验收", fontsize=12)

    # Panel 1: Hc comparison across 6 verification protocols
    ax = axes[0]
    series = [
        ("GPU 2 nm 标准", [0.5 * sum(r["Hc_2nm_std"]) for r in rows], -0.30, "#1864ab", "o"),
        ("GPU 1 nm 细化", [0.5 * sum(r["Hc_1nm"]) for r in rows], -0.18, "#0ca678", "s"),
        ("GPU 阈值 0.005", [0.5 * sum(r["Hc_tol005"]) for r in rows], -0.06, "#7950f2", "^"),
        (r"GPU $\varepsilon=10^{-4}$", [0.5 * sum(r["Hc_eps1e4"]) for r in rows], +0.06, "#e67700", "D"),
        (r"GPU $\varepsilon=10^{-2}$", [0.5 * sum(r["Hc_eps1e2"]) for r in rows], +0.18, "#f03e3e", "v"),
    ]
    for lbl, vals, dx, col, mk in series:
        ax.errorbar(x + dx, vals, yerr=0.5, fmt=mk, color=col, ms=6.0, capsize=2.5, lw=1.2, label=lbl)

    # OOMMF points (3 shapes)
    ox, ov = [], []
    for i, r in enumerate(rows):
        if r["Hc_oommf_2nm_down"] is not None:
            ox.append(i + 0.30)
            ov.append(0.5 * sum(r["Hc_oommf_2nm_down"]))
    ax.errorbar(ox, ov, yerr=0.5, fmt="*", color="#212529", ms=9.0, capsize=2.5, lw=1.2, label="CPU OOMMF 下降支（2 nm）")

    ax.set_xticks(x)
    ax.set_xticklabels([labels_map[r["shape"]] for r in rows], fontsize=9)
    ax.set_ylabel("反向场幅值 (mT)")
    ax.set_title("GPU 双支矫顽场与 CPU 下降支反向场幅值")
    ax.set_ylim(174, 240)
    ax.grid(True, axis="y", alpha=0.25, linestyle=":")
    ax.legend(frameon=False, fontsize=8.3, ncol=2, loc="upper center", bbox_to_anchor=(.5, -.13))

    # Panel 2: Mesh & Solver deviation bars (log scale)
    ax2 = axes[1]
    dnz_mesh = [max(r["dNz_mesh"], 1e-15) for r in rows]
    dmr_mesh = [max(r["dMr_mesh"], 1e-15) for r in rows]
    w_bar = 0.28
    ax2.bar(x - w_bar / 2, dnz_mesh, width=w_bar, color="#1c7ed6", label=r"$|\Delta N_z|$（2→1 nm）")
    ax2.bar(x + w_bar / 2, dmr_mesh, width=w_bar, color="#12b886", label=r"$|\Delta (M_r/M_s)|$（2→1 nm）")
    ax2.axhline(1e-3, color="#c92a2a", ls="--", lw=1.3, label=r"$N_z$ 验收红线 ($10^{-3}$)")
    ax2.axhline(1e-2, color="#e67700", ls=":", lw=1.3, label=r"$M_r/M_s$ 验收红线 ($10^{-2}$)")
    ax2.set_yscale("log")
    ax2.set_ylim(1e-13, 5e-2)
    ax2.set_xticks(x)
    ax2.set_xticklabels([labels_map[r["shape"]] for r in rows], fontsize=9)
    ax2.set_ylabel("跨网格绝对变化量（对数坐标）")
    ax2.set_title("2→1 nm 网格收敛度（全部优于验收红线）")
    ax2.grid(True, axis="y", alpha=0.25, linestyle=":")
    ax2.legend(frameon=False, fontsize=8.5, loc="upper center", bbox_to_anchor=(.5, -.13), ncol=2)

    out_png = FIGURES_DIR / "group_e_verification.png"
    fig.savefig(out_png)
    plt.close(fig)
    print(f"Saved {out_png}")


def audit_p_cutoff():
    expected = set(production_meshes())
    report = json.loads((RUNS_DIR / "m20_all_p_check.json").read_text(encoding="utf-8"))
    cases = report["cases"]
    observed = {(c["shape"], c["cell_nm"], tuple(c["mesh_n"])) for c in cases}
    if observed != expected or len(cases) != len(expected) or report["expected_count"] != len(expected):
        raise ValueError(f"cutoff coverage: missing {expected-observed}, extra {observed-expected}")
    if report["all_passed"] is not True or report["dtype"] != "float64" or report["device"] != "cuda:0":
        raise ValueError("Expected all_passed=true on cuda:0 with float64")
    for case in cases:
        for key in ("p50", "p100"):
            r = case[key]
            if not (r["max_field_energy_diff"] < 1e-8 and r["trace_err"] < 1e-6
                    and (case["kind"] != "rect" or r["analytic"]["max_abs_err"] < 1e-4)):
                raise ValueError(f"{case['shape']} {key}: failed static checks")
        delta = max(abs(case["p50"][f"N{a}_field"] - case["p100"][f"N{a}_field"]) for a in "xyz")
        if not (case["passed"] and delta == case["max_abs_diff"] < 1e-9):
            raise ValueError(f"{case['shape']}: cutoff discrepancy {delta}")
    worst = max(c["max_abs_diff"] for c in cases)
    if report["max_abs_diff"] != worst:
        raise ValueError("Inconsistent maximum cutoff discrepancy")
    return {"all_passed": True, "required": len(expected), "checked": len(cases), "max_abs_diff": worst,
            "meshes": sorted(observed)}


def audit_cases(m20: Path):
    """Fail on missing cases, unacceptable endpoints or non-finite physical data."""
    from collections import Counter

    counts = Counter()
    log = {"counts": counts, "replays_1nm": {}, "retry_minus_1mT": [], "positive_energy_steps": [], "failures": []}
    log["m20_fullflip_dir"] = source_path(m20)
    budgets = log["iteration_limits"] = {
        "bb_maxiter": Counter(), "oommf_iteration_limit": Counter(),
        "bb_exit_records": Counter(converged=0, maxiter=0, not_recorded=0), "oommf_max_iterations": 0,
        "array_extension_bb_maxiter": {
            "script": "extend_array_4x200x50.py", "default_bb_maxiter": 100000,
            "cases": 0, "branches": 0, "appended_points": 0,
        },
    }
    protocol = log["group_d_protocol"] = {
        "seed_rule": "b_mT * mean_mz <= 0 or abs(b_mT) <= 100.0", "cases": 0,
        "resolved_branches": 0, "seed_checked": 0, "anchors_checked": 0, "seed_drift": 0,
    }

    def require(ok, label):
        if not ok:
            raise ValueError(label)

    def finite(obj):
        if isinstance(obj, dict):
            return all(map(finite, obj.values()))
        if isinstance(obj, list):
            return all(map(finite, obj))
        return not isinstance(obj, float) or np.isfinite(obj)

    def check_point(row, tol, anchor=False):
        require(row["converged"] and row["rate_deg_ns"] <= tol, "unconverged")
        require(row["max_norm_err"] < 1e-6, "norm")
        require(row["energy_ok"] and row["energy_mnp_J"] <= row["energy_limit_mnp_J"], "energy")
        if not anchor:
            status = {True: "converged", False: "maxiter", None: "not_recorded"}[row.get("bb_converged")]
            budgets["bb_exit_records"][status] += 1
            if row["solver"] == "LLGSolver_fallback":
                counts["GPU_LLG_fallbacks"] += 1

    def check_seeds(rows, anchor=False):
        # The rule uses the incoming state, including the turnaround at -600 mT.
        for i in range(int(anchor), len(rows)):
            r = rows[i]
            prev = rows[i-1]["mean_mz"] if i else 1.0
            b = r["b_mT"]
            protocol["seed_checked"] += 1
            expected = b * prev <= 0 or abs(b) <= 100.0
            if r["seeded"] is not expected or r["eps"] != .001:
                protocol["seed_drift"] += 1

    def check_trajectory(file, nuc, key="energy_mnp_J"):
        data = [json.loads(line) for line in file.read_text().splitlines()]
        require(finite(data), f"nonfinite {file}")
        require(all(r["step"] == i and r["time_ps"] == i*10 for i, r in enumerate(data)), "time grid")
        require(data[-1]["streak"] >= 20 and all(
            r["converged"] and r["rate_deg_ns"] <= .01 for r in data[-20:]), "LLG endpoint")
        energy = np.array([r[key] for r in data])
        increments = np.diff(energy)
        delta = max(0., float(increments.max()))
        for i in np.flatnonzero(increments > 0):
            ulps = float(increments[i] / abs(np.spacing(energy[i])))
            log["positive_energy_steps"].append(dict(path=source_path(file),
                step=int(i+1), dE_J=float(increments[i]), ulps=ulps))
            require(ulps <= 2 and data[i+1]["converged"], f"LLG energy increase {delta}")
        if nuc is not None:
            require(nuc["converged_sustained"] and nuc["final_max_norm_err"] < 1e-6
                    and nuc["total_steps"] == data[-1]["step"] and nuc["max_step_dE_J"] == delta,
                    "LLG summary")
            for name, test in [("first_reverse", lambda r: r["reversed_cells"] > 0),
                               ("bulk_flip", lambda r: r["mean_mz"] < 0)]:
                step = next((r["step"] for r in data if test(r)), None)
                require(nuc["snapshots"].get(name, {}).get("step") == step, name)
            for snap in nuc["snapshots"].values():
                require((file.parent / snap["file"]).is_file(), snap["file"])
        counts["LLG_paths"] += 1
        counts["LLG_samples"] += len(data)

    def check_case(d, root):
        files = {f.stem: json.loads(f.read_text(encoding="utf-8")) for f in d.glob("*.json")}
        require(finite(files), "nonfinite JSON")
        s = files["summary"]
        cfg = files["config"]
        params = cfg["protocol"]
        if root == GROUP_E_OOMMF_DIR:
            limit = params["iteration_limit"]
            budgets["oommf_iteration_limit"][limit] += 1
            require(limit == 150000 and cfg["shape"] == s["shape"], "OOMMF budget")
            require(s["static"]["max_fe_diff"] < 1e-8 and s["static"]["trace_err"] < 1e-6, "static")
            for point in s["steps"]:
                require(point["converged"] and point["independent_dm_dt_deg_ns"] <= .01
                        and point["norm_err"] < 1e-6 and point["iterations"] < limit, "OOMMF endpoint")
                budgets["oommf_max_iterations"] = max(budgets["oommf_max_iterations"], point["iterations"])
                counts["OOMMF_points"] += 1
            pre, post = reversed(s["down_flip_bracket_mT"])
            mz = {r["b_mT"]: r["mean_mz"] for r in s["steps"]}
            require(pre-post == 1 and mz[pre] > 0 >= mz[post] and mz[0] == s["Mr_pos_over_Ms"], "OOMMF")
            return
        require(s["run_id"] == cfg["run_id"] == d.name, "run ID")
        require(cfg["p_demag"] == s["p_demag"] and cfg["geometry"] == s["geometry"], "geometry/config")
        require(cfg["dtype"] == "float64", "dtype")
        budgets["bb_maxiter"][params["bb_maxiter"]] += 1
        tol = s.get("stop_deg_ns", .01)
        if root != GROUP_D_DIR:
            require(params["bb_maxiter"] in (20000, 100000), "BB budget")
            require(all(files["static"]["checks"].values()), "static")
        else:
            require(params["bb_maxiter"] == 80000 and params["seed_rule"] == protocol["seed_rule"]
                    and params["eps"] == .001 and params["stop_deg_ns"] == tol, "Group D protocol")
            require(len(files["zero_multistate"]) == 5, "zero-state count")
            for row in files["zero_multistate"].values():
                check_point(row, tol)
                counts["GPU_zero_initializations"] += 1
        for f in d.glob("*.npy"):
            a = np.load(f)
            if f.name == "static_hd_z_mT_2d.npy":
                # The plot is explicitly masked with NaN outside the magnetic film.
                mask = np.linalg.norm(np.load(d / "sat_pos.npy")[:, :, 0], axis=-1) > .5
                require(mask.sum() == s["geometry"]["mag_cells_2d"] and np.isfinite(a[mask]).all()
                        and np.isnan(a[~mask]).all(), f.name)
            else:
                require(np.isfinite(a).all(), f.name)
            counts["arrays_npy"] += 1
        coarse = files["hysteresis_coarse"]
        require([r["b_mT"] for r in coarse] == list(range(600,-601,-20)) + list(range(-580,601,20)),
                "coarse grid")
        for row in coarse:
            check_point(row, tol)
            counts["GPU_coarse"] += 1
        if root == GROUP_D_DIR:
            drift_before = protocol["seed_drift"]
            check_seeds(coarse)
        for branch, sign in (("down", -1), ("up", 1)):
            parent = coarse[:61] if branch == "down" else coarse[60:]
            rev_key = "reversed_cells" if branch == "down" else "positive_frac"
            for step in (5, 1):
                rows = files[f"refine_{branch}_{step}mT"]
                if root == GROUP_D_DIR:
                    first = next(i for i, r in enumerate(parent) if r[rev_key] > 0)
                    bulk = next(i for i, r in enumerate(parent) if sign*r["mean_mz"] >= 0)
                    require(first > 0 and rows[0] == parent[first-1]
                            and sign*(rows[-1]["b_mT"] - parent[bulk]["b_mT"]) >= 0,
                            f"{branch} {step} mT window")
                    protocol["anchors_checked"] += 1
                    check_seeds(rows, anchor=True)
                    parent = rows
                for i, row in enumerate(rows):
                    check_point(row, tol, anchor=i == 0)
                    require(row["b_mT"] == rows[0]["b_mT"] + sign*step*i, "field gap")
                    counts[f"GPU_{step}mT_including_anchors"] += 1
                counts["reused_anchors"] += 1
            br = s["hysteresis"]["refinement"][branch]["brackets"]
            idx = next(i for i, r in enumerate(rows) if sign*r["mean_mz"] >= 0)
            require(idx > 0 and sorted([rows[idx-1]["b_mT"], rows[idx]["b_mT"]])
                    == br["bulk_flip_bracket_mT"], "zero crossing")
            if root == GROUP_D_DIR:
                first = next(i for i, r in enumerate(rows) if r[rev_key] > 0)
                require(br["all_converged"] is True and first > 0 and first <= idx
                        and sorted([rows[first-1]["b_mT"], rows[first]["b_mT"]])
                        == br["first_reverse_bracket_mT"], f"{branch} first reverse")
                protocol["resolved_branches"] += 1
            if d.name.startswith("array_"):
                key = "reversed_frac" if branch == "down" else "positive_frac"
                require(rows[0][key] == 0 and rows[-1][key] == 1, "incomplete array")
                w5 = s["hysteresis"]["refinement"][branch]["window_5mT"]
                lo5, hi5 = min(w5), max(w5)
                extra_pts = sum(1 for r in rows if r["b_mT"] < lo5 or r["b_mT"] > hi5)
                if extra_pts:
                    ext_info = budgets["array_extension_bb_maxiter"]
                    ext_info["branches"] += 1
                    ext_info["appended_points"] += extra_pts
                    if branch == "down" or not any(
                        r["b_mT"] < min(s["hysteresis"]["refinement"]["down"]["window_5mT"])
                        or r["b_mT"] > max(s["hysteresis"]["refinement"]["down"]["window_5mT"])
                        for r in files["refine_down_1mT"]
                    ):
                        ext_info["cases"] += 1
                for event, cutoff in (("first_reverse", 0.), ("full_flip", .999)):
                    idx = next(i for i, r in enumerate(rows) if
                               (r[key] >= cutoff and sign*r["mean_mz"] >= cutoff if cutoff else r[key] > 0))
                    require(sorted([rows[idx-1]["b_mT"], rows[idx]["b_mT"]])
                            == br[event+"_bracket_mT"], event)
                require(br["plateau_width_mT"] == idx - br["first_reverse_post_idx"], "plateau")
        if root == GROUP_D_DIR:
            require(protocol["seed_drift"] == drift_before,
                    f"{protocol['seed_drift'] - drift_before} seed mismatches")
            protocol["cases"] += 1
        if root == RUNS_DIR or (root == GROUP_E_GPU_DIR and s["geometry"]["cell_nm"] == 1):
            if root == GROUP_E_GPU_DIR and s["geometry"]["name"] == "ref_square":
                check_trajectory(m20 / "1e-8.jsonl", None, "energy_J")
                square = square_replay(m20)
                require(square["converged_sustained"] and square["final_max_norm_err"] < 1e-6, "M2-0")
                log["replays_1nm"]["ref_square"] = square
                return
            nuc = s["nucleation"]
            require({k: v for k,v in nuc.items() if k != "retry_minus_1mT"} == files["nuc_summary"],
                    "nuc_summary mismatch")
            check_trajectory(d / "nuc_trajectory.jsonl", nuc)
            if "retry_minus_1mT" in nuc:
                log["retry_minus_1mT"].append(s["geometry"]["name"])
                nuc = nuc["retry_minus_1mT"]
                require(nuc == files["nuc_retry_summary"], "retry summary")
                check_trajectory(d / "nuc_retry_trajectory.jsonl", nuc)
            require("first_reverse" in nuc["snapshots"], "no reversal")
            if root == GROUP_E_GPU_DIR:
                require("bulk_flip" in nuc["snapshots"] and nuc["llg_flipped"], "incomplete replay")
                log["replays_1nm"][s["geometry"]["name"]] = {
                    k:nuc[k] for k in ("fft", "benchmark", "b_target_mT", "overdrive_mT",
                                       "elapsed_s", "final_max_norm_err", "max_step_dE_J")}
                first = nuc["snapshots"]["first_reverse"]
                m = np.load(d / first["file"])
                ix, iy, _ = np.where(m[..., 2] < 0)
                x, y = ix + .5 - m.shape[0]/2, iy + .5 - m.shape[1]/2
                require(ix.size == first["reversed_cells"], "first reversal count")
                for axis, v in (("x", x), ("y", y), ("r", np.hypot(x, y))):
                    for label, val in [("_min", v.min()), ("_max", v.max())]:
                        require(abs(first["spatial_nm"][axis+label]-val) < 1e-9, "coordinates")
                require(max(nuc["fft"]["max_xy_grid_error_nm"]) < 1e-12, "grid alignment")
                for e in nuc["fft"]["field_errors"].values():
                    require(e["max_abs_mu0H_T"] < 1e-12 and e["relative_inf"] < 1e-12, "FFT equivalence")

    for root, expected in ((RUNS_DIR, 22), (GROUP_D_DIR, 26), (GROUP_E_GPU_DIR, 16), (GROUP_E_OOMMF_DIR, 3)):
        cases = sorted(root.glob("*/summary.json"))
        if len(cases) != expected:
            log["failures"].append(f"{root.name}: {len(cases)} vs {expected}")
        for file in cases:
            try:
                check_case(file.parent, root)
                counts["passed"] += 1
            except Exception as exc:
                log["failures"].append(f"{file.parent.name}: {exc}")
    try:
        log["p_cutoff"] = audit_p_cutoff()
    except Exception as exc:
        log["p_cutoff"] = {"all_passed": False}
        log["failures"].append(f"m20_all_p_check.json: {exc}")
    if protocol["cases"] != 26 or protocol["resolved_branches"] != 52 or protocol["seed_drift"]:
        log["failures"].append("Group D protocol incomplete")
    for group, expected in zip("abcde", (7, 12, 3, 26, 4)):
        file = ANALYSIS_DIR / f"group_{group}_summary"
        table = json.loads(file.with_suffix(".json").read_text(encoding="utf-8"))
        with file.with_suffix(".csv").open(encoding="utf-8", newline="") as stream:
            csv_rows = list(csv.DictReader(stream))
        if len(table) != expected or not finite(table) or csv_rows != [
                {k: str(v) if v is not None else "" for k, v in row.items()} for row in table]:
            log["failures"].append(f"Table mismatch: {group}")
    counts["GPU_field_rows"] = sum(counts[k] for k in
        ("GPU_coarse", "GPU_5mT_including_anchors", "GPU_1mT_including_anchors"))
    counts["GPU_field_solves"] = counts["GPU_field_rows"] - counts["reused_anchors"]
    log["status"] = "FAIL" if log["failures"] else "PASS"
    (ANALYSIS_DIR / "integrity_audit.json").write_text(json.dumps(log, indent=2, allow_nan=False), encoding="utf-8")
    require(not log["failures"], log["failures"])
    print("Integrity audit", counts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--m20-fullflip-dir", type=Path,
                        help="M2-0 directory with 1e-8.jsonl and snapshots (default: archive, then runs/repro_full)")
    m20 = resolve_m20_dir(parser.parse_args().m20_fullflip_dir)
    rows_a = analyze_group_a()
    print(f"Group A rows analyzed: {len(rows_a)}")
    rows_b = analyze_group_b()
    print(f"Group B rows analyzed: {len(rows_b)}")
    rows_c = analyze_group_c()
    print(f"Group C rows analyzed: {len(rows_c)}")
    rows_d = analyze_group_d()
    print(f"Group D rows analyzed: {len(rows_d)}")
    rows_e = analyze_group_e(m20)
    print(f"\nGroup E rows analyzed: {len(rows_e)}")
    audit_cases(m20)
    for r in rows_e:
        print(
            f"  {r['shape']:22s} | dNz(2->1)={r['dNz_mesh']:.2e} dMr(2->1)={r['dMr_mesh']:.2e} | "
            f"2nm={r['Hc_2nm_std']} 1nm={r['Hc_1nm']} tol005={r['Hc_tol005']} "
            f"eps1e4={r['Hc_eps1e4']} eps1e2={r['Hc_eps1e2']} OOMMF={r['Hc_oommf_2nm_down']} "
            f"(dNz_oommf={r['dNz_oommf']})"
        )
