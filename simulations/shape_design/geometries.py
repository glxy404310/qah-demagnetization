"""Geometry and sampling-region definitions for Phase 2 shape design (magnum.np GPU)."""
from __future__ import annotations

from dataclasses import dataclass, field
import math
from typing import Any

import numpy as np
import torch
import magnumnp as mnp

MU0 = float(mnp.constants.mu_0)
MS_DEFAULT = 3e5
A_EX_DEFAULT = 5e-12
KU_DEFAULT = 8e4
ALPHA_DEFAULT = 0.5
GAMMA_DEFAULT = 2.21e5  # Match Phase 1 OOMMF gamma_G = 2.21e5 m/(A*s)
THICKNESS_NM = 4.0
TARGET_AREA_NM2 = 40000.0
L_EX_NM = math.sqrt(2.0 * A_EX_DEFAULT / (MU0 * MS_DEFAULT ** 2)) * 1e9  # ~9.40316 nm


@dataclass(frozen=True)
class GeometrySpec:
    name: str
    group: str
    kind: str  # "rect", "circle", "array", "ring"
    box_nm: tuple[float, float]  # (Lx_box, Ly_box)
    target_area_nm2: float
    min_width_nm: float
    params: dict[str, Any] = field(default_factory=dict)
    description: str = ""


def _ring_outer_radius(r_in_nm: float, area_nm2: float = TARGET_AREA_NM2) -> float:
    return math.sqrt(r_in_nm ** 2 + area_nm2 / math.pi)


# M2-0 frozen geometries: Group A (7 exact strips), Phase 1 circle ref,
# Group B arrays, isolated strip controls, and rings.
# Slotted frame (M2-2) and Hall bars (M2-3) will be frozen before their respective stages.
GEOMETRIES: dict[str, GeometrySpec] = {
    # --- Group A: Minimum feature width scan (exact 40,000 nm^2) ---
    "ref_square": GeometrySpec(
        name="ref_square", group="A", kind="rect",
        box_nm=(200.0, 200.0), target_area_nm2=40000.0, min_width_nm=200.0,
        params={"lx_nm": 200.0, "ly_nm": 200.0},
        description="Phase 1 square baseline (200x200x4 nm)",
    ),
    "ref_rect4": GeometrySpec(
        name="ref_rect4", group="A", kind="rect",
        box_nm=(400.0, 100.0), target_area_nm2=40000.0, min_width_nm=100.0,
        params={"lx_nm": 400.0, "ly_nm": 100.0},
        description="Phase 1 4:1 rectangle baseline (400x100x4 nm)",
    ),
    "strip_w80": GeometrySpec(
        name="strip_w80", group="A", kind="rect",
        box_nm=(500.0, 80.0), target_area_nm2=40000.0, min_width_nm=80.0,
        params={"lx_nm": 500.0, "ly_nm": 80.0},
        description="Equal-area strip 500x80x4 nm",
    ),
    "strip_w50": GeometrySpec(
        name="strip_w50", group="A", kind="rect",
        box_nm=(800.0, 50.0), target_area_nm2=40000.0, min_width_nm=50.0,
        params={"lx_nm": 800.0, "ly_nm": 50.0},
        description="Equal-area strip 800x50x4 nm",
    ),
    "strip_w40": GeometrySpec(
        name="strip_w40", group="A", kind="rect",
        box_nm=(1000.0, 40.0), target_area_nm2=40000.0, min_width_nm=40.0,
        params={"lx_nm": 1000.0, "ly_nm": 40.0},
        description="Equal-area strip 1000x40x4 nm",
    ),
    "strip_w32": GeometrySpec(
        name="strip_w32", group="A", kind="rect",
        box_nm=(1250.0, 32.0), target_area_nm2=40000.0, min_width_nm=32.0,
        params={"lx_nm": 1250.0, "ly_nm": 32.0},
        description="Equal-area strip 1250x32x4 nm",
    ),
    "strip_w20": GeometrySpec(
        name="strip_w20", group="A", kind="rect",
        box_nm=(2000.0, 20.0), target_area_nm2=40000.0, min_width_nm=20.0,
        params={"lx_nm": 2000.0, "ly_nm": 20.0},
        description="Equal-area narrowest strip 2000x20x4 nm",
    ),
    # --- Reference circle (Phase 1 / Group B solid disk baseline) ---
    "ref_circle": GeometrySpec(
        name="ref_circle", group="REF", kind="circle",
        box_nm=(228.0, 228.0), target_area_nm2=40000.0,
        min_width_nm=2.0 * math.sqrt(40000.0 / math.pi),
        params={"radius_nm": math.sqrt(40000.0 / math.pi)},
        description="Phase 1 solid circle baseline (R=112.838 nm)",
    ),
    # --- Group B: Parallel strip arrays & isolated controls ---
    "iso_400x20": GeometrySpec(
        name="iso_400x20", group="B_ctrl", kind="rect",
        box_nm=(400.0, 20.0), target_area_nm2=8000.0, min_width_nm=20.0,
        params={"lx_nm": 400.0, "ly_nm": 20.0},
        description="Isolated single strip control (400x20x4 nm)",
    ),
    "iso_200x50": GeometrySpec(
        name="iso_200x50", group="B_ctrl", kind="rect",
        box_nm=(200.0, 50.0), target_area_nm2=10000.0, min_width_nm=50.0,
        params={"lx_nm": 200.0, "ly_nm": 50.0},
        description="Isolated single strip control (200x50x4 nm)",
    ),
    # --- Group B: Rings (equal area ~40,000 nm^2) ---
    "ring_w58": GeometrySpec(
        name="ring_w58", group="B", kind="ring",
        box_nm=(280.0, 280.0), target_area_nm2=40000.0,
        min_width_nm=_ring_outer_radius(80.0) - 80.0,
        params={"r_in_nm": 80.0, "r_out_nm": _ring_outer_radius(80.0)},
        description="Equal-area ring (R_in=80 nm, R_out=138.32 nm, w~58.3 nm)",
    ),
    "ring_w40": GeometrySpec(
        name="ring_w40", group="B", kind="ring",
        box_nm=(364.0, 364.0), target_area_nm2=40000.0,
        min_width_nm=_ring_outer_radius(140.05) - 140.05,
        params={"r_in_nm": 140.05, "r_out_nm": _ring_outer_radius(140.05), "r_in_nominal_nm": 140.0},
        description="Equal-area ring (R_in=140.05 nm [+0.05 nm lattice-resonance offset], R_out=179.85 nm, w~39.8 nm)",
    ),
    # --- Group B: Electrically connected slotted film (frozen before M2-2) ---
    # 220x220 nm outer box: 4 strips (w=40 nm) + 3 slots (w=20 nm, L=140 nm) + 2 end bridges (w=40 nm).
    # Area = 220*220 - 3*140*20 = 48400 - 8400 = exact 40,000 nm^2 (0.000% error on 2 nm & 1 nm).
    "slotted_frame": GeometrySpec(
        name="slotted_frame", group="B", kind="slotted",
        box_nm=(220.0, 220.0), target_area_nm2=40000.0, min_width_nm=40.0,
        params={
            "lx_nm": 220.0,
            "ly_nm": 220.0,
            "n_strips": 4,
            "w_strip_nm": 40.0,
            "n_slots": 3,
            "w_slot_nm": 20.0,
            "l_slot_nm": 140.0,
            "w_bridge_nm": 40.0,
        },
        description="Connected slotted frame 220x220 nm (4x40nm strips, 3x20x140nm slots, 40nm bridges)",
    ),
    # --- Group C: 6-terminal QAH Hall bars (frozen before M2-3) ---
    # Fixed across all 3 variants: w_c=50 nm, x_p=+/-121 nm, L_p=60 nm (Ly=170 nm),
    # area compensated symmetrically at far ends of main channel (identical discrete area on 2 nm & 1 nm).
    "hallbar_sharp": GeometrySpec(
        name="hallbar_sharp", group="C", kind="hallbar",
        box_nm=(560.0, 170.0), target_area_nm2=40000.0, min_width_nm=50.0,
        params={"lc_nm": 560.0, "wc_nm": 50.0, "xp_nm": 121.0, "wp_nm": 50.0, "lp_nm": 60.0, "rf_nm": 0.0},
        description="6-terminal Hall bar (wc=50, wp=50, sharp 90-deg corners, Lc=560 nm)",
    ),
    "hallbar_fillet": GeometrySpec(
        name="hallbar_fillet", group="C", kind="hallbar",
        box_nm=(556.0, 170.0), target_area_nm2=40000.0, min_width_nm=50.0,
        params={"lc_nm": 556.0, "wc_nm": 50.0, "xp_nm": 121.0, "wp_nm": 50.0, "lp_nm": 60.0, "rf_nm": 12.0},
        description="6-terminal Hall bar (wc=50, wp=50, 8 inner concave fillets rf=12 nm, Lc=556 nm)",
    ),
    "hallbar_narrow_probe": GeometrySpec(
        name="hallbar_narrow_probe", group="C", kind="hallbar",
        box_nm=(698.0, 170.0), target_area_nm2=40000.0, min_width_nm=20.0,
        params={"lc_nm": 698.0, "wc_nm": 50.0, "xp_nm": 121.0, "wp_nm": 20.0, "lp_nm": 60.0, "rf_nm": 12.0},
        description="6-terminal Hall bar (wc=50, narrow probe wp=20, inner fillets rf=12 nm, Lc=698 nm)",
    ),
}

for _gap in (10, 20, 40):
    _ly5 = 5 * 20.0 + 4 * _gap
    GEOMETRIES[f"array_5x400x20_g{_gap}"] = GeometrySpec(
        name=f"array_5x400x20_g{_gap}", group="B", kind="array",
        box_nm=(400.0, _ly5), target_area_nm2=40000.0, min_width_nm=20.0,
        params={"n_strips": 5, "lx_nm": 400.0, "w_nm": 20.0, "gap_nm": float(_gap)},
        description=f"5 parallel 400x20 nm strips, gap={_gap} nm",
    )
    _ly4 = 4 * 50.0 + 3 * _gap
    GEOMETRIES[f"array_4x200x50_g{_gap}"] = GeometrySpec(
        name=f"array_4x200x50_g{_gap}", group="B", kind="array",
        box_nm=(200.0, _ly4), target_area_nm2=40000.0, min_width_nm=50.0,
        params={"n_strips": 4, "lx_nm": 200.0, "w_nm": 50.0, "gap_nm": float(_gap)},
        description=f"4 parallel 200x50 nm strips, gap={_gap} nm",
    )


def list_geometries(group: str | None = None) -> list[str]:
    if group is None:
        return list(GEOMETRIES.keys())
    return [k for k, v in GEOMETRIES.items() if v.group == group]


def default_demag_p(nx: int, ny: int, nz: int) -> int:
    """Return M2-0 verified demag truncation p (100 for <=256, 50 for >256)."""
    return 100 if max(nx, ny, nz) <= 256 else 50


def build_state(
    name: str,
    cell_nm: float = 2.0,
    *,
    ms: float = MS_DEFAULT,
    a_ex: float = A_EX_DEFAULT,
    ku: float = KU_DEFAULT,
    alpha: float = ALPHA_DEFAULT,
    device: str = "cuda",
    dtype: torch.dtype = torch.float64,
) -> tuple[mnp.State, torch.Tensor, dict[str, Any]]:
    """Build magnum.np State, boolean magnetic mask (nx, ny, nz), and metadata."""
    if name not in GEOMETRIES:
        raise KeyError(f"Unknown geometry: {name}")
    spec = GEOMETRIES[name]
    lx_box, ly_box = spec.box_nm
    nx_f, ny_f, nz_f = lx_box / cell_nm, ly_box / cell_nm, THICKNESS_NM / cell_nm
    nx, ny, nz = round(nx_f), round(ny_f), round(nz_f)
    if max(abs(nx - nx_f), abs(ny - ny_f), abs(nz - nz_f)) > 1e-9:
        raise ValueError(f"Box {spec.box_nm}x{THICKNESS_NM} not divisible by cell_nm={cell_nm}")

    torch.set_default_dtype(dtype)
    torch.set_default_device(device)

    dx = (cell_nm * 1e-9, cell_nm * 1e-9, cell_nm * 1e-9)
    origin = (-0.5 * lx_box * 1e-9, -0.5 * ly_box * 1e-9, 0.0)
    mesh = mnp.Mesh((nx, ny, nz), dx, origin=origin)
    state = mnp.State(mesh)

    x, y, z = mesh.SpatialCoordinate()
    x_nm = x * 1e9
    y_nm = y * 1e9

    if spec.kind == "rect":
        mask = torch.ones((nx, ny, nz), dtype=torch.bool, device=device)
    elif spec.kind == "circle":
        r2 = spec.params["radius_nm"] ** 2
        mask = (x_nm ** 2 + y_nm ** 2) < r2
    elif spec.kind == "ring":
        r2_in = spec.params["r_in_nm"] ** 2
        r2_out = spec.params["r_out_nm"] ** 2
        r2 = x_nm ** 2 + y_nm ** 2
        mask = (r2 >= r2_in) & (r2 < r2_out)
    elif spec.kind == "array":
        n_strips = spec.params["n_strips"]
        w = spec.params["w_nm"]
        g = spec.params["gap_nm"]
        pitch = w + g
        y0 = -0.5 * ly_box
        mask = torch.zeros((nx, ny, nz), dtype=torch.bool, device=device)
        for idx in range(n_strips):
            ylo = y0 + idx * pitch
            yhi = ylo + w
            mask |= (y_nm > ylo) & (y_nm < yhi)
    elif spec.kind == "slotted":
        n_slots = spec.params["n_slots"]
        w_strip = spec.params["w_strip_nm"]
        w_slot = spec.params["w_slot_nm"]
        l_slot = spec.params["l_slot_nm"]
        pitch = w_strip + w_slot
        y0 = -0.5 * ly_box
        mask = torch.ones((nx, ny, nz), dtype=torch.bool, device=device)
        in_slot_x = torch.abs(x_nm) < (0.5 * l_slot)
        for sidx in range(n_slots):
            sy_lo = y0 + (sidx + 1) * w_strip + sidx * w_slot
            sy_hi = sy_lo + w_slot
            in_slot_y = (y_nm > sy_lo) & (y_nm < sy_hi)
            mask &= ~(in_slot_x & in_slot_y)
    elif spec.kind == "hallbar":
        lc = spec.params["lc_nm"]
        wc = spec.params["wc_nm"]
        xp = spec.params["xp_nm"]
        wp = spec.params["wp_nm"]
        lp = spec.params["lp_nm"]
        rf = spec.params["rf_nm"]
        mask = (torch.abs(x_nm) < 0.5 * lc) & (torch.abs(y_nm) < 0.5 * wc)
        for sx in (-xp, xp):
            mask |= (torch.abs(x_nm - sx) < 0.5 * wp) & (torch.abs(y_nm) < 0.5 * wc + lp)
        if rf > 0.0:
            for sx in (-xp, xp):
                for dx_sign in (-1.0, 1.0):
                    for dy_sign in (-1.0, 1.0):
                        vx = sx + dx_sign * 0.5 * wp
                        vy = dy_sign * 0.5 * wc
                        cx = vx + dx_sign * rf
                        cy = vy + dy_sign * rf
                        in_sq = (
                            (x_nm >= min(vx, cx)) & (x_nm <= max(vx, cx))
                            & (y_nm >= min(vy, cy)) & (y_nm <= max(vy, cy))
                        )
                        outside_arc = ((x_nm - cx) ** 2 + (y_nm - cy) ** 2) >= (rf ** 2)
                        mask |= (in_sq & outside_arc)
    else:
        raise ValueError(f"Unsupported kind: {spec.kind}")

    ms_field = torch.zeros((nx, ny, nz, 1), dtype=dtype, device=device)
    ms_field[mask] = ms
    a_field = torch.zeros((nx, ny, nz, 1), dtype=dtype, device=device)
    a_field[mask] = a_ex
    ku_field = torch.zeros((nx, ny, nz, 1), dtype=dtype, device=device)
    ku_field[mask] = ku

    state.material = {
        "Ms": ms_field,
        "A": a_field,
        "Ku": ku_field,
        "Ku_axis": state.Constant([0.0, 0.0, 1.0]),
        "alpha": alpha,
    }

    n_cells_2d = int(mask[:, :, 0].sum().item())
    n_cells_3d = int(mask.sum().item())
    area_nm2 = n_cells_2d * (cell_nm ** 2)
    vol_m3 = n_cells_3d * ((cell_nm * 1e-9) ** 3)
    area_rel_err = abs(area_nm2 - spec.target_area_nm2) / spec.target_area_nm2

    meta = {
        "name": spec.name,
        "group": spec.group,
        "kind": spec.kind,
        "description": spec.description,
        "params": dict(spec.params),
        "box_nm": [lx_box, ly_box, THICKNESS_NM],
        "cell_nm": cell_nm,
        "mesh_n": [nx, ny, nz],
        "origin_nm": [-0.5 * lx_box, -0.5 * ly_box, 0.0],
        "mag_cells_2d": n_cells_2d,
        "mag_cells_3d": n_cells_3d,
        "area_nm2": area_nm2,
        "target_area_nm2": spec.target_area_nm2,
        "area_rel_err": area_rel_err,
        "volume_m3": vol_m3,
        "min_width_nm": spec.min_width_nm,
        "width_over_thickness": spec.min_width_nm / THICKNESS_NM,
        "width_over_lex": spec.min_width_nm / L_EX_NM,
        "aspect_ratio": (spec.params["lx_nm"] / spec.params["ly_nm"]) if spec.kind == "rect" else None,
        "recommended_p": default_demag_p(nx, ny, nz),
    }
    return state, mask, meta


def sampling_regions_2d(
    spec_name: str,
    x_nm_2d: np.ndarray,
    y_nm_2d: np.ndarray,
    mask_2d: np.ndarray,
    cell_nm: float,
) -> dict[str, dict[str, Any]]:
    """Return named 2D boolean sampling masks (inside magnetic mask) for static field analysis."""
    spec = GEOMETRIES[spec_name]
    regions: dict[str, dict[str, Any]] = {
        "full_film": {"mask": mask_2d.copy(), "note": "all magnetic cells"},
    }

    if spec.kind == "rect":
        lx, ly = spec.params["lx_nm"], spec.params["ly_nm"]
        hx, hy = 0.5 * lx, 0.5 * ly
        r = np.hypot(x_nm_2d, y_nm_2d)
        center_pt = mask_2d & (np.abs(x_nm_2d) <= cell_nm) & (np.abs(y_nm_2d) <= cell_nm)
        core = mask_2d & (r <= L_EX_NM)
        dist_edge = np.minimum(hx - np.abs(x_nm_2d), hy - np.abs(y_nm_2d))
        edge = mask_2d & (dist_edge <= L_EX_NM)
        regions["center_point"] = {"mask": center_pt, "note": "central cells |x|,|y|<=cell_nm"}
        regions["core"] = {"mask": core, "note": f"center disk r <= l_ex ({L_EX_NM:.3f} nm)"}
        regions["edge"] = {"mask": edge, "note": f"within l_ex ({L_EX_NM:.3f} nm) of boundary"}
    elif spec.kind == "circle":
        rad = spec.params["radius_nm"]
        r = np.hypot(x_nm_2d, y_nm_2d)
        center_pt = mask_2d & (np.abs(x_nm_2d) <= cell_nm) & (np.abs(y_nm_2d) <= cell_nm)
        core = mask_2d & (r <= L_EX_NM)
        edge = mask_2d & ((rad - r) <= L_EX_NM)
        regions["center_point"] = {"mask": center_pt, "note": "central cells |x|,|y|<=cell_nm"}
        regions["core"] = {"mask": core, "note": f"center disk r <= l_ex ({L_EX_NM:.3f} nm)"}
        regions["edge"] = {"mask": edge, "note": f"within l_ex ({L_EX_NM:.3f} nm) of boundary"}
    elif spec.kind == "ring":
        r_in = spec.params["r_in_nm"]
        r_out = spec.params["r_out_nm"]
        r_mid = 0.5 * (r_in + r_out)
        width = r_out - r_in
        half_band = min(0.5 * L_EX_NM, 0.25 * width)
        r = np.hypot(x_nm_2d, y_nm_2d)
        midline = mask_2d & (np.abs(r - r_mid) <= half_band)
        dist_edge = np.minimum(r - r_in, r_out - r)
        edge = mask_2d & (dist_edge <= L_EX_NM)
        regions["midline_band"] = {
            "mask": midline,
            "note": f"ring midline r_mid={r_mid:.2f} nm, band_width={2*half_band:.2f} nm",
        }
        regions["edge"] = {"mask": edge, "note": f"within l_ex ({L_EX_NM:.3f} nm) of inner/outer rim"}
    elif spec.kind == "array":
        n_strips = spec.params["n_strips"]
        w = spec.params["w_nm"]
        g = spec.params["gap_nm"]
        pitch = w + g
        y0 = -0.5 * spec.box_nm[1]
        for idx in range(n_strips):
            ylo = y0 + idx * pitch
            yhi = ylo + w
            yc = 0.5 * (ylo + yhi)
            smask = mask_2d & (y_nm_2d > ylo) & (y_nm_2d < yhi)
            score = smask & (np.hypot(x_nm_2d, y_nm_2d - yc) <= L_EX_NM)
            regions[f"strip_{idx}"] = {"mask": smask, "note": f"strip {idx} centered at y={yc:.1f} nm"}
            regions[f"strip_{idx}_core"] = {"mask": score, "note": f"strip {idx} center r<=l_ex"}
        mid_idx = n_strips // 2
        regions["core"] = regions[f"strip_{mid_idx}_core"]
        regions["outer_core"] = {
            "mask": regions["strip_0_core"]["mask"] | regions[f"strip_{n_strips - 1}_core"]["mask"],
            "note": "outermost strips center r<=l_ex",
        }
    elif spec.kind == "slotted":
        w_strip = spec.params["w_strip_nm"]
        w_slot = spec.params["w_slot_nm"]
        l_slot = spec.params["l_slot_nm"]
        w_bridge = spec.params["w_bridge_nm"]
        lx = spec.params["lx_nm"]
        ly = spec.params["ly_nm"]
        n_strips = spec.params["n_strips"]
        pitch = w_strip + w_slot
        y0 = -0.5 * ly
        # Strip midsections (|x| <= l_ex) across all strips, plus inner strips separately
        strip_mid = np.zeros_like(mask_2d, dtype=bool)
        inner_strip_mid = np.zeros_like(mask_2d, dtype=bool)
        for idx in range(n_strips):
            ylo = y0 + idx * pitch
            yhi = ylo + w_strip
            yc = 0.5 * (ylo + yhi)
            sm = mask_2d & (np.abs(x_nm_2d) <= L_EX_NM) & (y_nm_2d > ylo) & (y_nm_2d < yhi)
            strip_mid |= sm
            if 0 < idx < n_strips - 1:
                inner_strip_mid |= sm & (np.hypot(x_nm_2d, y_nm_2d - yc) <= L_EX_NM)
        # End bridges (|x| >= l_slot/2) center band (| |x| - (l_slot/2 + w_bridge/2) | <= l_ex/2)
        bx_mid = 0.5 * l_slot + 0.5 * w_bridge
        bridge_all = mask_2d & (np.abs(x_nm_2d) >= 0.5 * l_slot)
        bridge_mid = bridge_all & (np.abs(np.abs(x_nm_2d) - bx_mid) <= 0.5 * L_EX_NM) & (np.abs(y_nm_2d) <= 0.5 * ly - w_strip)
        regions["strip_mid"] = {"mask": strip_mid, "note": "all strip midsections |x|<=l_ex"}
        regions["core"] = {"mask": inner_strip_mid, "note": "inner strip cores r<=l_ex"}
        regions["bridge_all"] = {"mask": bridge_all, "note": "both end connecting bridges |x|>=L_slot/2"}
        regions["bridge_mid"] = {"mask": bridge_mid, "note": "central band of end connecting bridges"}
    elif spec.kind == "hallbar":
        wc = spec.params["wc_nm"]
        xp = spec.params["xp_nm"]
        wp = spec.params["wp_nm"]
        lp = spec.params["lp_nm"]
        cross_center = mask_2d & (
            (np.hypot(x_nm_2d - xp, y_nm_2d) <= L_EX_NM)
            | (np.hypot(x_nm_2d + xp, y_nm_2d) <= L_EX_NM)
        )
        channel_mid = mask_2d & (np.hypot(x_nm_2d, y_nm_2d) <= L_EX_NM)
        py_mid = 0.5 * wc + 0.5 * lp
        probe_mid = mask_2d & (
            (np.hypot(np.abs(x_nm_2d) - xp, np.abs(y_nm_2d) - py_mid) <= min(L_EX_NM, 0.5 * wp))
        )
        corner_zone = np.zeros_like(mask_2d, dtype=bool)
        for sx in (-xp, xp):
            for dx_s in (-1.0, 1.0):
                for dy_s in (-1.0, 1.0):
                    vx = sx + dx_s * 0.5 * wp
                    vy = dy_s * 0.5 * wc
                    corner_zone |= mask_2d & (np.hypot(x_nm_2d - vx, y_nm_2d - vy) <= L_EX_NM)
        regions["cross_center"] = {"mask": cross_center, "note": f"Hall cross centers (+/-{xp},0), r<=l_ex"}
        regions["core"] = {"mask": cross_center, "note": "alias for Hall cross centers"}
        regions["channel_mid"] = {"mask": channel_mid, "note": "main channel midpoint (0,0), r<=l_ex"}
        regions["probe_mid"] = {"mask": probe_mid, "note": "side voltage probe midsections"}
        regions["corner_zone"] = {"mask": corner_zone, "note": "inner corner zones within l_ex of cross vertices"}

    return regions
