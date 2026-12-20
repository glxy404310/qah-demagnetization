"""M2-0 verification suite: mask areas, sampling regions, static field-energy consistency, and OOMMF zero-point match."""
from __future__ import annotations

import json
import logging
import os
import sys
from pathlib import Path

os.environ.setdefault("TORCH_COMPILE_DISABLE", "1")
logging.disable(logging.INFO)

import numpy as np
import torch
import magnumnp as mnp

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

from geometries import GEOMETRIES, KU_DEFAULT, build_state, default_demag_p, sampling_regions_2d  # noqa: E402
from runner import independent_metrics, relax_point, run_static  # noqa: E402


def main():
    report = {"masks": {}, "static": {}, "oommf_zero_point": {}, "all_passed": False}
    checks = {}

    print("=== 1. MASK AREA & SAMPLING REGION AUDIT (2 nm & 1 nm) ===")
    for name in GEOMETRIES:
        report["masks"][name] = {}
        for cell_nm in (2.0, 1.0):
            state, mask, meta = build_state(name, cell_nm=cell_nm)
            x_t, y_t, _ = state.mesh.SpatialCoordinate()
            x_nm_2d = (x_t[:, :, 0] * 1e9).detach().cpu().numpy()
            y_nm_2d = (y_t[:, :, 0] * 1e9).detach().cpu().numpy()
            mask_2d = mask[:, :, 0].detach().cpu().numpy()
            regs = sampling_regions_2d(name, x_nm_2d, y_nm_2d, mask_2d, cell_nm)

            area_ok = meta["area_rel_err"] <= 0.005
            reg_ok = all(
                int(r["mask"].sum()) > 0 and bool(np.all(mask_2d[r["mask"]]))
                for r in regs.values()
            )
            checks[f"mask_{name}_{int(cell_nm)}nm_area"] = area_ok
            checks[f"mask_{name}_{int(cell_nm)}nm_regions"] = reg_ok
            report["masks"][name][f"{int(cell_nm)}nm"] = {
                "mesh_n": meta["mesh_n"],
                "area_nm2": meta["area_nm2"],
                "target_area_nm2": meta["target_area_nm2"],
                "area_rel_err": meta["area_rel_err"],
                "recommended_p": meta["recommended_p"],
                "region_counts": {k: int(v["mask"].sum()) for k, v in regs.items()},
                "area_ok": area_ok,
                "regions_ok": reg_ok,
            }
            print(
                f"  {name:20s} {int(cell_nm)}nm | mesh={str(meta['mesh_n']):14s} p={meta['recommended_p']:3d} "
                f"| area={meta['area_nm2']:7.1f} (err={meta['area_rel_err']*100:.3f}%) | regs_ok={reg_ok}"
            )

    print("\n=== 2. REPRESENTATIVE STATIC FIELD-ENERGY & ANALYTIC AUDIT (2 nm) ===")
    tmp_dir = SCRIPT_DIR / "runs" / "m20_verify_tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    for name in ("ref_square", "ref_rect4", "strip_w20", "ref_circle", "array_5x400x20_g10", "ring_w40"):
        state, mask, meta = build_state(name, cell_nm=2.0)
        p_use = default_demag_p(*meta["mesh_n"])
        demag = mnp.DemagField(p=p_use)
        st = run_static(state, mask, meta, demag, tmp_dir)
        report["static"][name] = {
            "Nx": st["Nx_field"], "Ny": st["Ny_field"], "Nz": st["Nz_field"],
            "max_field_energy_diff": st["max_field_energy_diff"],
            "trace_err": st["trace_err"],
            "analytic": st.get("analytic"),
            "checks": st["checks"],
        }
        for ck, val in st["checks"].items():
            checks[f"static_{name}_{ck}"] = val
        print(
            f"  {name:20s} | Nz={st['Nz_field']:.9f} | FE={st['max_field_energy_diff']:.2e} "
            f"| tr={st['trace_err']:.2e} | checks={st['checks']}"
        )

    print("\n=== 3. ZERO-FIELD OOMMF ENERGY ZERO-POINT & INDEPENDENT RATE CHECK ===")
    state, mask, meta = build_state("ref_square", cell_nm=2.0, ku=KU_DEFAULT)
    v0 = [0.01 / (1.0 + 0.01 ** 2) ** 0.5, 0.0, 1.0 / (1.0 + 0.01 ** 2) ** 0.5]
    state.m = state.Constant(v0)
    terms = [mnp.DemagField(p=100), mnp.ExchangeField(), mnp.UniaxialAnisotropyField()]
    res = relax_point(state, terms, mask, meta["volume_m3"], KU_DEFAULT, stop_deg_ns=0.01)
    ref_e = 8.5125818092142e-18
    ref_mz = 0.9999998468174442
    rel_e_err = abs(res["energy_oommf_J"] - ref_e) / ref_e
    abs_mz_err = abs(res["mean_mz"] - ref_mz)
    checks["oommf_energy_match"] = rel_e_err < 1e-7
    checks["oommf_mz_match"] = abs_mz_err < 1e-9
    checks["oommf_converged"] = res["converged"]
    report["oommf_zero_point"] = {
        "energy_mnp_J": res["energy_mnp_J"],
        "energy_oommf_J": res["energy_oommf_J"],
        "ref_oommf_E_J": ref_e,
        "rel_E_err": rel_e_err,
        "mean_mz": res["mean_mz"],
        "ref_oommf_mz": ref_mz,
        "abs_mz_err": abs_mz_err,
        "rate_deg_ns": res["rate_deg_ns"],
        "converged": res["converged"],
    }
    print(
        f"  E_oommf={res['energy_oommf_J']:.12e} (ref {ref_e:.12e}, rel_err={rel_e_err:.2e}) "
        f"| mz={res['mean_mz']:.12f} (err={abs_mz_err:.2e}) | rate={res['rate_deg_ns']:.5f} deg/ns"
    )

    report["checks"] = checks
    report["all_passed"] = all(checks.values())
    out_path = SCRIPT_DIR / "runs" / "m20_verify_report.json"
    out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"\nALL PASSED: {report['all_passed']} ({sum(checks.values())}/{len(checks)}) -> {out_path}")
    if not report["all_passed"]:
        failed = [k for k, v in checks.items() if not v]
        raise SystemExit(f"FAILED CHECKS: {failed}")


if __name__ == "__main__":
    main()
