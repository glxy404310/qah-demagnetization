"""Group E CPU OOMMF 2.0b0 cross-validation (2 nm) for Phase 2 baseline & top recommended designs."""
from __future__ import annotations

import argparse
import json
import math
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent.parent
sys.path.insert(0, str(REPO_ROOT / "simulations" / "shape_comparison"))
sys.path.insert(0, str(REPO_ROOT / "simulations" / "baseline"))

from runtime import OOMMF, TCL, run as oommf_run  # noqa: E402
from simulate import write_ovf  # noqa: E402
from analyze import ovf, table  # noqa: E402

MU0 = 4.0 * math.pi * 1e-7
MS, A_EX, KU, ALPHA, GAMMA_G = 3e5, 5e-12, 8e4, 0.5, 2.21e5
OUT_ROOT = SCRIPT_DIR / "runs_group_e_oommf"
ITERATION_LIMIT = 150000


def oommf_geometry(shape: str, cell_nm: float = 2.0) -> tuple[dict[str, Any], np.ndarray, str]:
    """Build exact 2 nm mask matching geometries.py and corresponding OOMMF atlas Tcl block."""
    if shape == "ref_square":
        lx, ly = 200.0, 200.0
    elif shape == "strip_w20":
        lx, ly = 2000.0, 20.0
    elif shape == "ring_w40":
        lx, ly = 364.0, 364.0
    else:
        raise ValueError(f"Unsupported OOMMF cross-val shape: {shape}")

    nx, ny, nz = round(lx / cell_nm), round(ly / cell_nm), round(4.0 / cell_nm)
    x = (np.arange(nx) + 0.5) * cell_nm - lx / 2.0
    y = (np.arange(ny) + 0.5) * cell_nm - ly / 2.0
    z = (np.arange(nz) + 0.5) * cell_nm
    zz, yy, xx = np.meshgrid(z, y, x, indexing="ij")

    lx_m, ly_m = lx * 1e-9, ly * 1e-9
    extent = f"xrange {{{-lx_m/2:.17g} {lx_m/2:.17g}}}\n yrange {{{-ly_m/2:.17g} {ly_m/2:.17g}}}\n zrange {{0 4e-9}}"

    if shape in ("ref_square", "strip_w20"):
        mask = np.ones((nz, ny, nx), dtype=bool)
        atlas = f"Specify Oxs_BoxAtlas:atlas {{\n name film\n {extent}\n}}"
    elif shape == "ring_w40":
        r_in = 140.05
        r_out = math.sqrt(r_in ** 2 + 40000.0 / math.pi)
        r2 = xx ** 2 + yy ** 2
        mask = (r2 >= r_in ** 2) & (r2 < r_out ** 2)
        atlas = f"""proc Ring40 {{x y z}} {{
 set dx [expr {{($x-0.5)*{lx:.17g}}}]
 set dy [expr {{($y-0.5)*{ly:.17g}}}]
 set r2 [expr {{$dx*$dx+$dy*$dy}}]
 if {{$r2 >= {r_in**2:.17g} && $r2 < {r_out**2:.17g}}} {{return 1}}
 return 0
}}
Specify Oxs_ScriptAtlas:atlas {{
 {extent}
 regions {{film}}
 script Ring40
}}"""
    else:
        raise ValueError(shape)

    area = int(mask[0].sum()) * cell_nm ** 2
    g = {
        "shape": shape,
        "cell_nm": cell_nm,
        "lx_nm": lx,
        "ly_nm": ly,
        "nx": nx,
        "ny": ny,
        "nz": nz,
        "magnetic_cells": int(mask.sum()),
        "area_nm2": area,
        "volume_m3": int(mask.sum()) * (cell_nm * 1e-9) ** 3,
    }
    return g, mask, atlas


def make_mif(
    g: dict[str, Any],
    atlas: str,
    b_T: float,
    *,
    static: bool,
    stop: float = 0.01,
    iteration_limit: int = ITERATION_LIMIT,
) -> str:
    c = g["cell_nm"] * 1e-9
    ms_block = (
        f"Ms {MS}"
        if g["shape"] in ("ref_square", "strip_w20")
        else f"Ms {{ Oxs_AtlasScalarField {{ atlas :atlas default_value 0 values {{ film {MS} }} }} }}"
    )
    fixed = "fixed_spins { :atlas film }" if static else ""
    energy = "" if static else f"""Specify Oxs_UniformExchange:exchange {{ A {A_EX} }}
Specify Oxs_UniaxialAnisotropy:anisotropy {{ K1 {KU} axis {{0 0 1}} }}
Specify Oxs_FixedZeeman:zeeman {{ field {{0 0 {b_T / MU0:.17g}}} }}"""

    return f"""# MIF 2.2
SetOptions {{
 basename run
 scalar_output_format %.17g
 vector_field_output_format {{binary 8}}
}}
{atlas}
Specify Oxs_RectangularMesh:mesh {{
 cellsize {{{c:.17g} {c:.17g} {c:.17g}}}
 atlas :atlas
}}
Specify Oxs_Demag:demag {{}}
{energy}
Specify Oxs_RungeKuttaEvolve:evolve {{
 alpha {ALPHA}
 gamma_G {GAMMA_G}
 do_precess 0
 method rkf54
 relative_step_error 1e-7
 {fixed}
}}
Specify Oxs_TimeDriver {{
 evolver :evolve
 mesh :mesh
 {ms_block}
 m0 {{ Oxs_FileVectorField {{ atlas :atlas norm 1 file initial.omf }} }}
 stopping_dm_dt {stop}
 stage_iteration_limit {iteration_limit}
 total_iteration_limit {iteration_limit}
 stage_count 1
 checkpoint_interval -1
 normalize_aveM_output 1
}}
Destination archive mmArchive
Schedule DataTable archive Step 100
Schedule DataTable archive Done
Schedule Oxs_TimeDriver::Spin archive Done
Schedule Oxs_Demag:demag:Field archive Done
Schedule {{Oxs_RungeKuttaEvolve:evolve:Total field}} archive Done
"""


def run_single_oommf(
    run_dir: Path,
    g: dict[str, Any],
    mask: np.ndarray,
    atlas: str,
    m_init: np.ndarray,
    b_T: float,
    *,
    static: bool,
    stop: float = 0.01,
    threads: int = 8,
) -> tuple[dict[str, Any], np.ndarray]:
    run_dir.mkdir(parents=True, exist_ok=True)
    m_in = np.where(mask[..., None], m_init, 0.0)
    write_ovf(run_dir / "initial.omf", m_in, g)
    mif_path = run_dir / "input.mif"
    mif_path.write_text(make_mif(g, atlas, b_T, static=static, stop=stop), encoding="utf-8")

    # Clean stale outputs if rerunning
    for ext_pat in ("*.odt", "*.omf", "*.ohf"):
        for f in run_dir.glob(ext_pat):
            if f.name != "initial.omf":
                f.unlink()

    res = oommf_run(
        [TCL, OOMMF, "boxsi", "-threads", str(threads), "-exitondone", "1", "-kill", "all", str(mif_path)],
        run_dir / "console.log",
        timeout=3600,
    )
    if res["returncode"] != 0:
        raise RuntimeError(f"OOMMF failed in {run_dir}: rc={res['returncode']}")

    odt = table(next(run_dir.glob("*.odt")))
    spin_files = [p for p in run_dir.glob("*.omf") if p.name != "initial.omf"]
    m_out = ovf(spin_files[0])[0]
    hd = ovf(next(run_dir.glob("*Demag*.ohf")))[0]
    heff = ovf(next(run_dir.glob("*Total_field*.ohf")))[0]

    m_mag = m_out[mask]
    heff_mag = heff[mask]
    rhs = -GAMMA_G * ALPHA / (1.0 + ALPHA ** 2) * np.cross(m_mag, np.cross(m_mag, heff_mag))
    rhs_rate = float(np.linalg.norm(rhs, axis=-1).max() * 180.0 / math.pi * 1e-9)
    norm_err = float(np.max(np.abs(np.linalg.norm(m_mag, axis=-1) - 1.0)))
    iters = int(odt["Oxs_TimeDriver::Iteration"][-1])
    e_demag = float(odt["Oxs_Demag:demag:Energy"][-1])
    e_tot = float(odt["Oxs_RungeKuttaEvolve:evolve:Total energy"][-1])

    out = {
        "b_mT": round(b_T * 1e3, 6),
        "wall_s": res["wall_seconds"],
        "iterations": iters,
        "independent_dm_dt_deg_ns": rhs_rate,
        "converged": bool(static or (rhs_rate <= stop * 1.00001 and iters < ITERATION_LIMIT)),
        "norm_err": norm_err,
        "mean_m": m_mag.mean(axis=0).tolist(),
        "mean_mz": float(m_mag[:, 2].mean()),
        "reversed_frac": float(np.mean(m_mag[:, 2] < 0.0)),
        "energy_demag_J": e_demag,
        "energy_total_J": e_tot,
        "mean_Hd_A_m": hd[mask].mean(axis=0).tolist(),
    }
    return out, m_out


def verify_shape_oommf(shape: str, b_bracket_center_mT: float, eps: float = 1e-3) -> dict[str, Any]:
    out_dir = OUT_ROOT / f"{shape}_2nm_oommf"
    summary_path = out_dir / "summary.json"
    if summary_path.exists():
        print(f"[SKIP OOMMF] {shape}", flush=True)
        return json.loads(summary_path.read_text(encoding="utf-8"))

    g, mask, atlas = oommf_geometry(shape, cell_nm=2.0)
    print(f"[START OOMMF] {shape} | area={g['area_nm2']} nm^2 | mesh={g['nx']}x{g['ny']}x{g['nz']}", flush=True)

    # 1. Static 3-axis
    static_res = {}
    for i, ax in enumerate("xyz"):
        m0 = np.zeros((g["nz"], g["ny"], g["nx"], 3), dtype=np.float64)
        m0[..., i] = 1.0
        rec, _ = run_single_oommf(out_dir / f"static_{ax}", g, mask, atlas, m0, 0.0, static=True)
        n_field = -rec["mean_Hd_A_m"][i] / MS
        n_energy = 2.0 * rec["energy_demag_J"] / (MU0 * MS ** 2 * g["volume_m3"])
        static_res[f"N{ax}_field"] = n_field
        static_res[f"N{ax}_energy"] = n_energy
        static_res[f"FE_diff_{ax}"] = abs(n_field - n_energy)
    static_res["trace_err"] = abs(static_res["Nx_field"] + static_res["Ny_field"] + static_res["Nz_field"] - 1.0)
    static_res["max_fe_diff"] = max(static_res[f"FE_diff_{a}"] for a in "xyz")
    print(f"  [OOMMF STATIC] Nz={static_res['Nz_field']:.9f} FE={static_res['max_fe_diff']:.2e} tr={static_res['trace_err']:.2e}", flush=True)

    # 2. Saturated demagnetization + descending 1 mT bracket around GPU flip field
    b_c = round(b_bracket_center_mT)  # e.g., -232 for strip_w20, -208 for ring_w40, -181 for ref_square
    fields_mT = [600.0, 200.0, 0.0, b_c + 20.0, b_c + 5.0, b_c + 2.0, b_c + 1.0, float(b_c), b_c - 1.0, b_c - 2.0]

    m_cur = np.zeros((g["nz"], g["ny"], g["nx"], 3), dtype=np.float64)
    m_cur[..., 0] = 0.01 / math.hypot(1.0, 0.01)
    m_cur[..., 2] = 1.0 / math.hypot(1.0, 0.01)

    steps = []
    for k, b_mT in enumerate(fields_mT):
        mean_mz = float(m_cur[mask, 2].mean())
        m_in = m_cur.copy()
        seeded = False
        if b_mT * mean_mz < 0.0:
            seeded = True
            m_in[mask, 0] += eps
            m_in[mask, 1] += 0.37 * eps
            norms = np.linalg.norm(m_in[mask], axis=-1, keepdims=True)
            m_in[mask] /= norms
        rec, m_cur = run_single_oommf(out_dir / f"s{k:02d}_{int(b_mT):+d}mT", g, mask, atlas, m_in, b_mT * 1e-3, static=False)
        rec["seeded"] = seeded
        steps.append(rec)
        print(f"  [OOMMF s{k:02d}] b={b_mT:+6.1f} mT | mz={rec['mean_mz']:+.8f} | rate={rec['independent_dm_dt_deg_ns']:.5f} | conv={rec['converged']} | {rec['wall_s']:.1f}s", flush=True)
        if not rec["converged"]:
            break

    bracket = None
    for i in range(1, len(steps)):
        if steps[i - 1]["converged"] and steps[i]["converged"] and steps[i - 1]["mean_mz"] > 0.0 and steps[i]["mean_mz"] <= 0.0:
            bracket = [steps[i]["b_mT"], steps[i - 1]["b_mT"]]
            break

    rem_row = next((s for s in steps if s["b_mT"] == 0.0), None)
    summary = {
        "shape": shape,
        "solver": "OOMMF 2.0b0",
        "geometry": g,
        "static": static_res,
        "Mr_pos_over_Ms": rem_row["mean_mz"] if rem_row else None,
        "down_flip_bracket_mT": bracket,
        "steps": steps,
    }
    config = {"shape": shape, "solver": summary["solver"], "source": "run_group_e_oommf.py",
              "protocol": {"iteration_limit": ITERATION_LIMIT}}
    (out_dir / "config.json").write_text(json.dumps(config, indent=2), encoding="utf-8")
    summary_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"[DONE OOMMF] {shape} | Nz={static_res['Nz_field']:.9f} | Mr+={summary['Mr_pos_over_Ms']} | down_bracket={bracket}", flush=True)
    return summary


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--shapes", nargs="+", default=["ref_square", "strip_w20", "ring_w40"])
    args = parser.parse_args()
    centers = {"ref_square": -181.0, "strip_w20": -232.0, "ring_w40": -208.0}
    for s in args.shapes:
        verify_shape_oommf(s, centers[s])


if __name__ == "__main__":
    main()
