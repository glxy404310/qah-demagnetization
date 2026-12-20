"""Phase 2 GPU simulation runner (magnum.np float64) with independent OOMMF-equivalent verification."""
from __future__ import annotations

import argparse
import json
import logging
import math
import os
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any

# Windows has no Triton backend for torch.compile; disable inductor cleanly.
os.environ.setdefault("TORCH_COMPILE_DISABLE", "1")

import numpy as np
import torch
import magnumnp as mnp

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent.parent
sys.path.insert(0, str(SCRIPT_DIR))
sys.path.insert(0, str(REPO_ROOT / "理论学习资料" / "辅助文件" / "output" / "demag-learning"))

from geometries import (  # noqa: E402
    A_EX_DEFAULT,
    ALPHA_DEFAULT,
    GAMMA_DEFAULT,
    GEOMETRIES,
    KU_DEFAULT,
    L_EX_NM,
    MS_DEFAULT,
    MU0,
    build_state,
    default_demag_p,
    sampling_regions_2d,
)
from rectangular_demag import rectangular_factors  # noqa: E402


RATE_SCALE = GAMMA_DEFAULT * ALPHA_DEFAULT / (1.0 + ALPHA_DEFAULT ** 2) * (180.0 / math.pi) * 1e-9
LLG_ATOL = 1e-8
LLG_RTOL = 1e-8
LLG_DT_S = 1e-11  # 10 ps pseudo-time sampling
LLG_MAX_STEPS = 20000  # 200 ns cap
LLG_STREAK = 20  # 20 consecutive compliant 10 ps samples


def sync():
    if torch.cuda.is_available():
        torch.cuda.synchronize()


def independent_metrics(
    state: mnp.State,
    terms: list[Any],
    mask: torch.Tensor,
    vol_m3: float,
    ku: float,
) -> dict[str, Any]:
    """Compute independent OOMMF-equivalent max |dm/dt|, energy breakdown, norm error, and mean m."""
    h_tot = sum(term.h(state) for term in terms)
    m = state.m
    m_mag = m[mask]
    mxh = torch.linalg.cross(m_mag, h_tot[mask], dim=-1)
    mxh_max = float(torch.linalg.norm(mxh, dim=-1).max().item())
    rate_deg_ns = RATE_SCALE * mxh_max

    norms = torch.linalg.norm(m_mag, dim=-1)
    max_norm_err = float((norms - 1.0).abs().max().item())

    e_terms: dict[str, float] = {}
    for term in terms:
        cls = type(term).__name__
        val = float(term.E(state).item())
        if "Demag" in cls:
            e_terms["demag"] = val
        elif "Exchange" in cls:
            e_terms["exchange"] = val
        elif "Anisotropy" in cls:
            e_terms["anisotropy_mnp"] = val
            e_terms["anisotropy_oommf"] = val + ku * vol_m3
        elif "External" in cls:
            e_terms["zeeman"] = val
        else:
            e_terms[cls] = val

    energy_mnp_J = sum(
        v for k, v in e_terms.items() if k != "anisotropy_oommf"
    )
    energy_oommf_J = energy_mnp_J + ku * vol_m3

    mean_m_vec = m_mag.mean(dim=0).detach().cpu().numpy()
    mean_m = [float(x) for x in mean_m_vec]
    mean_m_norm = float(np.linalg.norm(mean_m_vec))
    mean_abs_mz = float(m_mag[:, 2].abs().mean().item())
    rev_cells = int((m_mag[:, 2] < 0.0).sum().item())
    pos_cells = int((m_mag[:, 2] > 0.0).sum().item())
    n_mag = int(m_mag.shape[0])

    return {
        "rate_deg_ns": rate_deg_ns,
        "max_mxh_A_m": mxh_max,
        "max_norm_err": max_norm_err,
        "energy_mnp_J": energy_mnp_J,
        "energy_oommf_J": energy_oommf_J,
        "energy_terms_J": e_terms,
        "mean_m": mean_m,
        "mean_mz": mean_m[2],
        "mean_m_norm": mean_m_norm,
        "mean_abs_mz": mean_abs_mz,
        "reversed_cells": rev_cells,
        "reversed_frac": rev_cells / n_mag,
        "positive_frac": pos_cells / n_mag,
    }


def compute_energy_limit(terms: list[Any], state: mnp.State) -> float:
    vals = [float(term.E(state).item()) for term in terms]
    return sum(vals) + 1e-10 * sum(abs(v) for v in vals)


def apply_seeded_perturbation(
    state: mnp.State,
    mask: torch.Tensor,
    b_mT: float,
    eps: float,
) -> bool:
    """Apply Phase 1/2 perturbation (eps, 0.37*eps, 0) when external field opposes current mean_mz."""
    mean_mz = float(state.m[mask, 2].mean().item())
    if eps > 0.0 and b_mT * mean_mz < 0.0:
        spins = state.m[mask].clone()
        spins[:, 0] += eps
        spins[:, 1] += 0.37 * eps
        spins = torch.nn.functional.normalize(spins, dim=-1)
        m_new = torch.zeros_like(state.m)
        m_new[mask] = spins
        state.m = m_new
        return True
    return False


def relax_point(
    state: mnp.State,
    terms: list[Any],
    mask: torch.Tensor,
    vol_m3: float,
    ku: float,
    *,
    stop_deg_ns: float = 0.01,
    bb_maxiter: int = 100000,
    llg_max_steps: int = 2000,
    llg_dt_s: float = 1e-10,
    llg_streak: int = 5,
) -> dict[str, Any]:
    """Relax at fixed field using MinimizerBB with adaptive LLGSolver(atol=1e-8) fallback."""
    initial_m = state.m.clone()
    energy_limit = compute_energy_limit(terms, state)

    sync()
    t0 = time.perf_counter()
    bb_converged = mnp.MinimizerBB(terms).minimize(
        state, maxiter=bb_maxiter, dm_tol=0.5 * stop_deg_ns / RATE_SCALE)
    sync()
    bb_s = time.perf_counter() - t0

    met = independent_metrics(state, terms, mask, vol_m3, ku)
    finite_ok = math.isfinite(met["rate_deg_ns"]) and math.isfinite(met["energy_mnp_J"])
    energy_ok = met["energy_mnp_J"] <= energy_limit
    norm_ok = met["max_norm_err"] < 1e-6
    rate_ok = met["rate_deg_ns"] <= stop_deg_ns
    accepted = bool(finite_ok and energy_ok and norm_ok and rate_ok)

    solver_used = "MinimizerBB"
    fallback_steps = 0
    total_s = bb_s

    if not accepted:
        # Strict fallback: restore post-perturbation initial state and run gradient-flow LLG (atol=rtol=1e-8)
        state.m = initial_m.clone()
        solver_used = "LLGSolver_fallback"
        solver = mnp.LLGSolver(terms, no_precession=True, atol=LLG_ATOL, rtol=LLG_RTOL)
        streak = 0
        sync()
        t_fb = time.perf_counter()
        for step in range(1, llg_max_steps + 1):
            solver.step(state, llg_dt_s)
            fallback_steps = step
            met = independent_metrics(state, terms, mask, vol_m3, ku)
            finite_ok = math.isfinite(met["rate_deg_ns"]) and math.isfinite(met["energy_mnp_J"])
            if not finite_ok:
                accepted = False
                break
            energy_ok = met["energy_mnp_J"] <= energy_limit
            norm_ok = met["max_norm_err"] < 1e-6
            rate_ok = met["rate_deg_ns"] <= stop_deg_ns
            if energy_ok and norm_ok and rate_ok:
                streak += 1
            else:
                streak = 0
            if streak >= llg_streak:
                accepted = True
                break
        sync()
        total_s = bb_s + (time.perf_counter() - t_fb)

    met.update({
        "solver": solver_used,
        "converged": accepted,
        "energy_limit_mnp_J": energy_limit,
        "energy_ok": bool(met["energy_mnp_J"] <= energy_limit),
        "norm_ok": bool(met["max_norm_err"] < 1e-6),
        "rate_ok": bool(met["rate_deg_ns"] <= stop_deg_ns),
        "elapsed_s": total_s,
        "bb_elapsed_s": bb_s,
        "bb_converged": bb_converged,
        "fallback_steps": fallback_steps,
    })
    return met


def run_static(
    state: mnp.State,
    mask: torch.Tensor,
    meta: dict[str, Any],
    demag: mnp.DemagField,
    out_dir: Path,
    ms: float = MS_DEFAULT,
) -> dict[str, Any]:
    """Run fixed uniform x/y/z static demag verification and regional Hd,z extraction."""
    sync()
    t0 = time.perf_counter()
    vol_m3 = meta["volume_m3"]
    rec: dict[str, Any] = {
        "shape": meta["name"],
        "cell_nm": meta["cell_nm"],
        "area_nm2": meta["area_nm2"],
        "volume_m3": vol_m3,
    }

    hd_z_3d = None
    for i, ax in enumerate("xyz"):
        vec = [0.0, 0.0, 0.0]
        vec[i] = 1.0
        state.m = state.Constant(vec)
        state.m[~mask] = 0.0
        hd = demag.h(state)
        sync()
        ed = float(demag.E(state).item())
        mean_hd_i = float(hd[mask, i].mean().item())
        n_field = -mean_hd_i / ms
        n_energy = 2.0 * ed / (MU0 * ms ** 2 * vol_m3)
        rec[f"N{ax}_field"] = n_field
        rec[f"N{ax}_energy"] = n_energy
        rec[f"Ed_{ax}_J"] = ed
        if ax == "z":
            hd_z_3d = hd[..., 2].detach().cpu().numpy()

    sync()
    rec["elapsed_s"] = time.perf_counter() - t0
    rec["trace_field"] = rec["Nx_field"] + rec["Ny_field"] + rec["Nz_field"]
    rec["trace_err"] = abs(rec["trace_field"] - 1.0)
    rec["max_field_energy_diff"] = max(
        abs(rec[f"N{a}_field"] - rec[f"N{a}_energy"]) for a in "xyz"
    )
    rec["checks"] = {
        "field_energy_lt_1e-8": rec["max_field_energy_diff"] < 1e-8,
        "trace_lt_1e-6": rec["trace_err"] < 1e-6,
    }

    # Analytic comparison for rectangular geometries
    if meta["kind"] == "rect":
        lx = meta["params"]["lx_nm"]
        ly = meta["params"]["ly_nm"]
        t = meta["box_nm"][2]
        n_ana = rectangular_factors(lx, ly, t)
        rec["analytic"] = {
            "Nx": float(n_ana[0]),
            "Ny": float(n_ana[1]),
            "Nz": float(n_ana[2]),
            "max_abs_err": max(
                abs(rec[f"N{a}_field"] - float(n_ana[idx]))
                for idx, a in enumerate("xyz")
            ),
        }
        rec["checks"]["analytic_lt_1e-4"] = rec["analytic"]["max_abs_err"] < 1e-4

    # Regional Hd,z analysis (thickness-averaged 2D map)
    x_t, y_t, _ = state.mesh.SpatialCoordinate()
    x_nm_2d = (x_t[:, :, 0] * 1e9).detach().cpu().numpy()
    y_nm_2d = (y_t[:, :, 0] * 1e9).detach().cpu().numpy()
    mask_2d = mask[:, :, 0].detach().cpu().numpy()
    assert hd_z_3d is not None
    hd_z_2d_avg = hd_z_3d.mean(axis=2)  # thickness-averaged Hd,z (A/m)
    b_dz_2d_mT = MU0 * hd_z_2d_avg * 1e3
    b_dz_save = np.where(mask_2d, b_dz_2d_mT, np.nan)
    np.save(out_dir / "static_hd_z_mT_2d.npy", b_dz_save)

    regions = sampling_regions_2d(meta["name"], x_nm_2d, y_nm_2d, mask_2d, meta["cell_nm"])
    n_tot_2d = int(mask_2d.sum())
    reg_stats: dict[str, Any] = {}
    for rname, rinfo in regions.items():
        rmask = rinfo["mask"]
        cnt = int(rmask.sum())
        if cnt == 0:
            reg_stats[rname] = {"cell_count": 0, "note": rinfo["note"]}
            continue
        vals_hd = hd_z_2d_avg[rmask]
        vals_mT = b_dz_2d_mT[rmask]
        reg_stats[rname] = {
            "cell_count": cnt,
            "volume_fraction": cnt / n_tot_2d,
            "mean_Hd_z_mT": float(vals_mT.mean()),
            "local_Nz": float(-vals_hd.mean() / ms),
            "p05_mT": float(np.percentile(vals_mT, 5)),
            "p50_mT": float(np.percentile(vals_mT, 50)),
            "p95_mT": float(np.percentile(vals_mT, 95)),
            "min_mT": float(vals_mT.min()),
            "max_mT": float(vals_mT.max()),
            "note": rinfo["note"],
        }
    rec["regions"] = reg_stats
    (out_dir / "static.json").write_text(json.dumps(rec, indent=2), encoding="utf-8")
    return rec


def _run_field_sequence(
    state: mnp.State,
    ext: mnp.ExternalField,
    terms: list[Any],
    mask: torch.Tensor,
    vol_m3: float,
    ku: float,
    fields_mT: list[float],
    branch: str,
    *,
    eps: float,
    stop_deg_ns: float,
    keep_states: bool = True,
    bb_maxiter: int = 100000,
) -> tuple[list[dict[str, Any]], list[torch.Tensor | None]]:
    """Run sequential field sweep, stopping immediately if a field point fails convergence."""
    rows: list[dict[str, Any]] = []
    states_cpu: list[torch.Tensor | None] = []
    for idx, b_mT in enumerate(fields_mT):
        seeded = apply_seeded_perturbation(state, mask, b_mT, eps)
        ext.h = [0.0, 0.0, b_mT * 1e-3 / MU0]
        met = relax_point(state, terms, mask, vol_m3, ku, stop_deg_ns=stop_deg_ns, bb_maxiter=bb_maxiter)
        row = {"idx": idx, "branch": branch, "b_mT": float(b_mT), "seeded": seeded, "eps": eps}
        row.update(met)
        rows.append(row)
        if not met["converged"]:
            states_cpu.append(None)
            break
        states_cpu.append(state.m.detach().cpu().clone() if keep_states else None)
    return rows, states_cpu


def _find_transition_window(rows: list[dict[str, Any]], branch: str) -> tuple[int, int] | None:
    """Find [i_start, i_end] spanning all reversal/switching activity on a branch."""
    if not rows or not all(r["converged"] for r in rows):
        return None
    if branch == "down":
        # Starts near +1, transitions toward -1
        first_change = None
        for i, r in enumerate(rows):
            if r["reversed_frac"] > 1e-4 or r["mean_mz"] < 0.99:
                first_change = i
                break
        if first_change is None or first_change == 0:
            return None
        i_start = first_change - 1
        i_end = len(rows) - 1
        for i in range(first_change, len(rows)):
            if rows[i]["mean_mz"] <= -0.999 and rows[i]["positive_frac"] == 0.0:
                i_end = i
                break
        return i_start, i_end
    else:
        # Ascending: starts near -1, transitions toward +1
        first_change = None
        for i, r in enumerate(rows):
            if r["positive_frac"] > 1e-4 or r["mean_mz"] > -0.99:
                first_change = i
                break
        if first_change is None or first_change == 0:
            return None
        i_start = first_change - 1
        i_end = len(rows) - 1
        for i in range(first_change, len(rows)):
            if rows[i]["mean_mz"] >= 0.999 and rows[i]["reversed_frac"] == 0.0:
                i_end = i
                break
        return i_start, i_end


def _extract_brackets(rows: list[dict[str, Any]], branch: str) -> dict[str, Any]:
    """Extract zero-crossing (bulk flip) and first-reversal brackets from a converged sequence."""
    out: dict[str, Any] = {
        "all_converged": all(r["converged"] for r in rows) if rows else False,
        "bulk_flip_bracket_mT": None,
        "first_reverse_bracket_mT": None,
        "bulk_flip_pre_idx": None,
        "bulk_flip_post_idx": None,
        "first_reverse_pre_idx": None,
        "first_reverse_post_idx": None,
    }
    if not out["all_converged"] or len(rows) < 2:
        return out

    for i in range(1, len(rows)):
        prev, curr = rows[i - 1], rows[i]
        if branch == "down":
            if out["first_reverse_bracket_mT"] is None and prev["reversed_cells"] == 0 and curr["reversed_cells"] > 0:
                out["first_reverse_bracket_mT"] = [curr["b_mT"], prev["b_mT"]]
                out["first_reverse_pre_idx"] = i - 1
                out["first_reverse_post_idx"] = i
            if out["bulk_flip_bracket_mT"] is None and prev["mean_mz"] > 0.0 and curr["mean_mz"] <= 0.0:
                out["bulk_flip_bracket_mT"] = [curr["b_mT"], prev["b_mT"]]
                out["bulk_flip_pre_idx"] = i - 1
                out["bulk_flip_post_idx"] = i
        else:
            if out["first_reverse_bracket_mT"] is None and prev["positive_frac"] == 0.0 and curr["positive_frac"] > 0.0:
                out["first_reverse_bracket_mT"] = [prev["b_mT"], curr["b_mT"]]
                out["first_reverse_pre_idx"] = i - 1
                out["first_reverse_post_idx"] = i
            if out["bulk_flip_bracket_mT"] is None and prev["mean_mz"] < 0.0 and curr["mean_mz"] >= 0.0:
                out["bulk_flip_bracket_mT"] = [prev["b_mT"], curr["b_mT"]]
                out["bulk_flip_pre_idx"] = i - 1
                out["bulk_flip_post_idx"] = i
    return out


def _aranged_fields(b_start: float, b_end: float, step_mT: float) -> list[float]:
    """Generate field list strictly after b_start up to and including b_end."""
    direction = -1.0 if b_end < b_start else 1.0
    n_steps = round(abs(b_end - b_start) / step_mT)
    return [round(b_start + direction * step_mT * k, 6) for k in range(1, n_steps + 1)]


def run_nucleation_replay(
    state: mnp.State,
    ext: mnp.ExternalField,
    terms: list[Any],
    mask: torch.Tensor,
    meta: dict[str, Any],
    ku: float,
    preflip_m_cpu: torch.Tensor,
    b_target_mT: float,
    *,
    eps: float,
    stop_deg_ns: float,
    out_dir: Path,
    tag: str = "nucleation",
) -> dict[str, Any]:
    """Replay a single critical reversal field with no-precession LLG (atol=rtol=1e-8) every 10 ps."""
    vol_m3 = meta["volume_m3"]
    state.m = preflip_m_cpu.to(device=state.m.device, dtype=state.m.dtype).clone()
    seeded = apply_seeded_perturbation(state, mask, b_target_mT, eps)
    ext.h = [0.0, 0.0, b_target_mT * 1e-3 / MU0]
    energy_limit = compute_energy_limit(terms, state)

    solver = mnp.LLGSolver(terms, no_precession=True, atol=LLG_ATOL, rtol=LLG_RTOL)
    traj_path = out_dir / f"{tag}_trajectory.jsonl"

    x_t, y_t, z_t = state.mesh.SpatialCoordinate()
    x_nm = (x_t * 1e9).detach().cpu().numpy()
    y_nm = (y_t * 1e9).detach().cpu().numpy()
    z_nm = (z_t * 1e9).detach().cpu().numpy()
    mask_np = mask.detach().cpu().numpy()

    sync()
    start = time.monotonic()
    streak = 0
    saved: dict[str, dict[str, Any]] = {}
    min_mnorm = 2.0
    min_mnorm_step = 0
    min_mnorm_m: np.ndarray | None = None
    prev_energy = None
    max_step_dE = 0.0
    final_met: dict[str, Any] = {}
    converged_sustained = False

    with traj_path.open("w", encoding="utf-8", buffering=1) as stream:
        for step in range(0, LLG_MAX_STEPS + 1):
            if step > 0:
                solver.step(state, LLG_DT_S)
            met = independent_metrics(state, terms, mask, vol_m3, ku)
            finite_ok = math.isfinite(met["rate_deg_ns"]) and math.isfinite(met["energy_mnp_J"])
            if not finite_ok:
                final_met = met
                break
            if prev_energy is not None:
                dE = met["energy_mnp_J"] - prev_energy
                if dE > max_step_dE:
                    max_step_dE = dE
            prev_energy = met["energy_mnp_J"]

            accepted = (
                met["rate_deg_ns"] <= stop_deg_ns
                and met["energy_mnp_J"] <= energy_limit
                and met["max_norm_err"] < 1e-6
            )
            streak = streak + 1 if accepted else 0
            elapsed_s = time.monotonic() - start

            if met["mean_m_norm"] < min_mnorm:
                min_mnorm = met["mean_m_norm"]
                min_mnorm_step = step
                min_mnorm_m = state.m.detach().cpu().numpy().copy()

            for key, cond in [
                ("first_reverse", met["reversed_cells"] > 0),
                ("bulk_flip", met["mean_mz"] < 0.0),
                ("converged", streak >= LLG_STREAK),
            ]:
                if cond and key not in saved:
                    m_np = state.m.detach().cpu().numpy()
                    snap_file = f"{tag}_{key}.npy"
                    np.save(out_dir / snap_file, m_np)
                    info: dict[str, Any] = {
                        "file": snap_file,
                        "step": step,
                        "time_ps": step * 10,
                        "mean_mz": met["mean_mz"],
                        "mean_m_norm": met["mean_m_norm"],
                        "reversed_cells": met["reversed_cells"],
                        "rate_deg_ns": met["rate_deg_ns"],
                        "max_norm_err": met["max_norm_err"],
                    }
                    if key == "first_reverse":
                        rev = mask_np & (m_np[..., 2] < 0.0)
                        rx, ry, rz = x_nm[rev], y_nm[rev], z_nm[rev]
                        rr = np.hypot(rx, ry)
                        info["spatial_nm"] = {
                            "x_min": float(rx.min()), "x_max": float(rx.max()), "x_mean": float(rx.mean()),
                            "y_min": float(ry.min()), "y_max": float(ry.max()), "y_mean": float(ry.mean()),
                            "z_min": float(rz.min()), "z_max": float(rz.max()),
                            "r_min": float(rr.min()), "r_mean": float(rr.mean()), "r_max": float(rr.max()),
                        }
                    saved[key] = info

            row = {
                "step": step,
                "elapsed_s": elapsed_s,
                "time_ps": step * 10,
                "rate_deg_ns": met["rate_deg_ns"],
                "energy_mnp_J": met["energy_mnp_J"],
                "energy_oommf_J": met["energy_oommf_J"],
                "mean_mz": met["mean_mz"],
                "mean_m_norm": met["mean_m_norm"],
                "reversed_cells": met["reversed_cells"],
                "streak": streak,
                "converged": accepted,
            }
            stream.write(json.dumps(row, allow_nan=False) + "\n")
            final_met = met
            if streak >= LLG_STREAK:
                converged_sustained = True
                break

    if min_mnorm_m is not None:
        np.save(out_dir / f"{tag}_min_mnorm.npy", min_mnorm_m)

    summary = {
        "b_target_mT": b_target_mT,
        "seeded": seeded,
        "eps": eps,
        "atol": LLG_ATOL,
        "rtol": LLG_RTOL,
        "dt_ps": LLG_DT_S * 1e12,
        "converged_sustained": converged_sustained,
        "llg_flipped": bool(final_met.get("mean_mz", 1.0) < 0.0),
        "llg_any_reversed": bool(final_met.get("reversed_cells", 0) > 0),
        "total_steps": step,
        "total_time_ps": step * 10,
        "elapsed_s": time.monotonic() - start,
        "max_step_dE_J": max_step_dE,
        "min_mean_m_norm": min_mnorm,
        "min_mean_m_norm_step": min_mnorm_step,
        "final_mean_mz": final_met.get("mean_mz"),
        "final_rate_deg_ns": final_met.get("rate_deg_ns"),
        "final_energy_oommf_J": final_met.get("energy_oommf_J"),
        "final_max_norm_err": final_met.get("max_norm_err"),
        "snapshots": saved,
    }
    (out_dir / f"{tag}_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


def run_case(
    shape: str,
    cell_nm: float = 2.0,
    ku: float = KU_DEFAULT,
    stop_deg_ns: float = 0.01,
    eps: float = 1e-3,
    mode: str = "full",
    p_demag: int | None = None,
    out_root: Path = SCRIPT_DIR / "runs",
    run_id: str | None = None,
    force: bool = False,
    bb_maxiter: int = 100000,
) -> dict[str, Any]:
    """Execute a complete Phase 2 case and write auditable artifacts."""
    logging.disable(logging.INFO)
    t_case0 = time.perf_counter()

    if run_id is None:
        ku_str = f"{ku / 1e3:g}k"
        cell_str = f"{cell_nm:g}nm"
        tol_str = f"tol{stop_deg_ns:g}"
        eps_str = f"eps{eps:g}"
        run_id = f"{shape}_{cell_str}_Ku{ku_str}_{eps_str}_{tol_str}"

    out_dir = out_root / run_id
    if (out_dir / "summary.json").exists() and not force:
        print(f"[SKIP] {run_id} already has summary.json (use --force to rerun)", flush=True)
        return json.loads((out_dir / "summary.json").read_text(encoding="utf-8"))
    out_dir.mkdir(parents=True, exist_ok=True)

    state, mask, meta = build_state(shape, cell_nm=cell_nm, ku=ku)
    nx, ny, nz = meta["mesh_n"]
    p_use = p_demag if p_demag is not None else default_demag_p(nx, ny, nz)

    config = {
        "run_id": run_id,
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "gpu": torch.cuda.get_device_name(0),
        "torch_version": torch.__version__,
        "magnumnp_version": mnp.__version__,
        "dtype": "float64",
        "mode": mode,
        "p_demag": p_use,
        "material": {
            "Ms": MS_DEFAULT,
            "A": A_EX_DEFAULT,
            "Ku": ku,
            "alpha": ALPHA_DEFAULT,
            "gamma_G": GAMMA_DEFAULT,
            "l_ex_nm": L_EX_NM,
        },
        "protocol": {
            "stop_deg_ns": stop_deg_ns,
            "eps": eps,
            "bb_maxiter": bb_maxiter,
            "llg_atol": LLG_ATOL,
            "llg_rtol": LLG_RTOL,
            "llg_dt_s": LLG_DT_S,
            "llg_max_steps": LLG_MAX_STEPS,
            "llg_streak": LLG_STREAK,
        },
        "geometry": meta,
    }
    (out_dir / "config.json").write_text(json.dumps(config, indent=2), encoding="utf-8")

    demag = mnp.DemagField(p=p_use)
    exch = mnp.ExchangeField()
    anis = mnp.UniaxialAnisotropyField()
    ext = mnp.ExternalField([0.0, 0.0, 0.0])
    terms = [demag, exch, anis, ext]

    print(
        f"[START] {run_id} | mesh={nx}x{ny}x{nz} p={p_use} area={meta['area_nm2']:.1f} nm^2 "
        f"(err={meta['area_rel_err']:.3e}) w/t={meta['width_over_thickness']:.2f} w/lex={meta['width_over_lex']:.2f}",
        flush=True,
    )

    static_res = run_static(state, mask, meta, demag, out_dir)
    print(
        f"  [STATIC] Nx={static_res['Nx_field']:.6f} Ny={static_res['Ny_field']:.6f} Nz={static_res['Nz_field']:.6f} "
        f"| FE={static_res['max_field_energy_diff']:.2e} tr={static_res['trace_err']:.2e} ({static_res['elapsed_s']:.2f}s)",
        flush=True,
    )

    summary: dict[str, Any] = {
        "run_id": run_id,
        "geometry": meta,
        "p_demag": p_use,
        "ku": ku,
        "stop_deg_ns": stop_deg_ns,
        "eps": eps,
        "static": {
            "Nx": static_res["Nx_field"],
            "Ny": static_res["Ny_field"],
            "Nz": static_res["Nz_field"],
            "max_field_energy_diff": static_res["max_field_energy_diff"],
            "trace_err": static_res["trace_err"],
            "core_Hd_z_mT": static_res["regions"].get("core", {}).get("mean_Hd_z_mT"),
            "core_local_Nz": static_res["regions"].get("core", {}).get("local_Nz"),
            "center_Hd_z_mT": static_res["regions"].get("center_point", {}).get("mean_Hd_z_mT"),
            "edge_Hd_z_mT": static_res["regions"].get("edge", {}).get("mean_Hd_z_mT"),
            "checks": static_res["checks"],
            "elapsed_s": static_res["elapsed_s"],
        },
    }

    if mode == "static":
        summary["total_elapsed_s"] = time.perf_counter() - t_case0
        (out_dir / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
        return summary

    # --- Full coarse hysteresis loop (+600 -> -600 -> +600 mT, step 20 mT) ---
    v0 = [0.01 / math.hypot(1.0, 0.01), 0.0, 1.0 / math.hypot(1.0, 0.01)]
    state.m = state.Constant(v0)
    state.m[~mask] = 0.0

    down_fields = [float(b) for b in range(600, -601, -20)]  # 61 pts
    up_fields = [float(b) for b in range(-580, 601, 20)]     # 60 pts

    down_rows, down_states = _run_field_sequence(
        state, ext, terms, mask, meta["volume_m3"], ku, down_fields, "down",
        eps=eps, stop_deg_ns=stop_deg_ns, keep_states=True, bb_maxiter=bb_maxiter,
    )
    if down_rows and down_rows[-1]["converged"]:
        up_rows, up_states = _run_field_sequence(
            state, ext, terms, mask, meta["volume_m3"], ku, up_fields, "up",
            eps=eps, stop_deg_ns=stop_deg_ns, keep_states=True, bb_maxiter=bb_maxiter,
        )
    else:
        up_rows, up_states = [], []

    coarse_all = down_rows + up_rows
    (out_dir / "hysteresis_coarse.json").write_text(json.dumps(coarse_all, indent=2), encoding="utf-8")

    # Save key permanent states from coarse loop
    def _save_idx(states_list, rows_list, b_target, fname):
        for r, st in zip(rows_list, states_list):
            if r["b_mT"] == b_target and st is not None:
                np.save(out_dir / fname, st.numpy())
                return r
        return None

    r_sat_pos = _save_idx(down_states, down_rows, 600.0, "sat_pos.npy")
    r_rem_pos = _save_idx(down_states, down_rows, 0.0, "rem_pos.npy")
    r_sat_neg = _save_idx(down_states, down_rows, -600.0, "sat_neg.npy")
    r_rem_neg = _save_idx(up_states, up_rows, 0.0, "rem_neg.npy")

    fallback_count = sum(1 for r in coarse_all if r["solver"] != "MinimizerBB")
    print(
        f"  [COARSE] {len(coarse_all)}/121 pts | all_conv={all(r['converged'] for r in coarse_all)} "
        f"| Mr+={r_rem_pos['mean_mz'] if r_rem_pos else None:.9f} "
        f"| Mr-={r_rem_neg['mean_mz'] if r_rem_neg else None:.9f} | fallbacks={fallback_count}",
        flush=True,
    )

    # --- Adaptive 5 mT -> 1 mT refinement on both branches ---
    refine_results: dict[str, Any] = {}
    down_preflip_1mT_state: torch.Tensor | None = None
    down_flip_1mT_field: float | None = None

    for branch, b_rows, b_states in [
        ("down", down_rows, down_states),
        ("up", up_rows, up_states),
    ]:
        # Prepend the -600 mT endpoint to ascending branch so index 0 is -600 mT
        if branch == "up" and down_rows and down_rows[-1]["converged"]:
            seq_rows = [down_rows[-1]] + b_rows
            seq_states = [down_states[-1]] + b_states
        else:
            seq_rows = b_rows
            seq_states = b_states

        win = _find_transition_window(seq_rows, branch)
        if win is None:
            refine_results[branch] = {"status": "no_transition_window"}
            continue

        i0, i1 = win
        b0, b1 = seq_rows[i0]["b_mT"], seq_rows[i1]["b_mT"]
        st0 = seq_states[i0]
        assert st0 is not None
        state.m = st0.to(device=state.m.device, dtype=state.m.dtype).clone()
        f5 = _aranged_fields(b0, b1, 5.0)
        r5, s5 = _run_field_sequence(
            state, ext, terms, mask, meta["volume_m3"], ku, f5, f"{branch}_5mT",
            eps=eps, stop_deg_ns=stop_deg_ns, keep_states=True, bb_maxiter=bb_maxiter,
        )
        full5_rows = [seq_rows[i0]] + r5
        full5_states = [st0] + s5
        (out_dir / f"refine_{branch}_5mT.json").write_text(json.dumps(full5_rows, indent=2), encoding="utf-8")
        fallback_count += sum(1 for r in r5 if r["solver"] != "MinimizerBB")

        win5 = _find_transition_window(full5_rows, branch)
        if win5 is None:
            refine_results[branch] = {
                "status": "5mT_unresolved",
                "window_coarse_mT": [b0, b1],
                "n_5mT": len(r5),
            }
            continue

        j0, j1 = win5
        b5_0, b5_1 = full5_rows[j0]["b_mT"], full5_rows[j1]["b_mT"]
        st5_0 = full5_states[j0]
        assert st5_0 is not None
        state.m = st5_0.to(device=state.m.device, dtype=state.m.dtype).clone()
        f1 = _aranged_fields(b5_0, b5_1, 1.0)
        r1, s1 = _run_field_sequence(
            state, ext, terms, mask, meta["volume_m3"], ku, f1, f"{branch}_1mT",
            eps=eps, stop_deg_ns=stop_deg_ns, keep_states=True, bb_maxiter=bb_maxiter,
        )
        full1_rows = [full5_rows[j0]] + r1
        full1_states = [st5_0] + s1
        (out_dir / f"refine_{branch}_1mT.json").write_text(json.dumps(full1_rows, indent=2), encoding="utf-8")
        fallback_count += sum(1 for r in r1 if r["solver"] != "MinimizerBB")

        brackets = _extract_brackets(full1_rows, branch)
        refine_results[branch] = {
            "status": "resolved" if brackets["bulk_flip_bracket_mT"] is not None else "1mT_unresolved",
            "window_coarse_mT": [b0, b1],
            "window_5mT": [b5_0, b5_1],
            "n_5mT": len(r5),
            "n_1mT": len(r1),
            "brackets": brackets,
        }
        print(
            f"  [REFINE {branch:4s}] 5mT:{len(r5)} pts, 1mT:{len(r1)} pts | "
            f"bulk={brackets['bulk_flip_bracket_mT']} first_rev={brackets['first_reverse_bracket_mT']}",
            flush=True,
        )

        if branch == "down" and brackets["first_reverse_pre_idx"] is not None:
            pre_idx = brackets["first_reverse_pre_idx"]
            post_idx = brackets["first_reverse_post_idx"]
            down_preflip_1mT_state = full1_states[pre_idx]
            down_flip_1mT_field = full1_rows[post_idx]["b_mT"]
            if down_preflip_1mT_state is not None:
                np.save(out_dir / "down_preflip_1mT.npy", down_preflip_1mT_state.numpy())
            if full1_states[post_idx] is not None:
                np.save(out_dir / "down_postflip_1mT.npy", full1_states[post_idx].numpy())

    # --- Critical-field LLG nucleation replay (descending branch, atol=rtol=1e-8) ---
    nuc_res: dict[str, Any] | None = None
    if mode == "full" and down_preflip_1mT_state is not None and down_flip_1mT_field is not None:
        print(
            f"  [NUCLEATION] Replaying descending b={down_flip_1mT_field:+.1f} mT via LLGSolver(atol=1e-8)...",
            flush=True,
        )
        nuc_res = run_nucleation_replay(
            state, ext, terms, mask, meta, ku,
            down_preflip_1mT_state, down_flip_1mT_field,
            eps=eps, stop_deg_ns=stop_deg_ns, out_dir=out_dir, tag="nuc",
        )
        print(
            f"  [NUCLEATION] flipped={nuc_res['llg_flipped']} conv={nuc_res['converged_sustained']} "
            f"steps={nuc_res['total_steps']} |<m>|_min={nuc_res['min_mean_m_norm']:.4f} "
            f"({nuc_res['elapsed_s']:.1f}s)",
            flush=True,
        )
        if not nuc_res["llg_any_reversed"]:
            # BB reversed at b_flip_1mT but gradient-flow LLG stayed completely unreversed -> also check b - 1 mT
            b_retry = round(down_flip_1mT_field - 1.0, 6)
            print(
                f"  [NUCLEATION RETRY] LLG stayed unflipped at {down_flip_1mT_field} mT; replaying {b_retry} mT...",
                flush=True,
            )
            nuc_retry = run_nucleation_replay(
                state, ext, terms, mask, meta, ku,
                down_preflip_1mT_state, b_retry,
                eps=eps, stop_deg_ns=stop_deg_ns, out_dir=out_dir, tag="nuc_retry",
            )
            nuc_res["retry_minus_1mT"] = nuc_retry

    # Coercivity summary
    b_down = refine_results.get("down", {}).get("brackets", {}).get("bulk_flip_bracket_mT")
    b_up = refine_results.get("up", {}).get("brackets", {}).get("bulk_flip_bracket_mT")
    if b_down is not None and b_up is not None:
        # b_down = [b_neg_post, b_neg_pre] (e.g., [-181, -180]), b_up = [b_pos_pre, b_pos_post] (e.g., [180, 181])
        hc_lo = 0.5 * (b_up[0] - b_down[1])
        hc_hi = 0.5 * (b_up[1] - b_down[0])
        hc_mid = 0.5 * (hc_lo + hc_hi)
        hc_summary = {"Hc_bracket_mT": [hc_lo, hc_hi], "Hc_mid_mT": hc_mid, "half_width_mT": 0.5 * (hc_hi - hc_lo)}
    else:
        hc_summary = None

    total_elapsed = time.perf_counter() - t_case0
    disk_bytes = sum(f.stat().st_size for f in out_dir.rglob("*") if f.is_file())
    summary.update({
        "hysteresis": {
            "coarse_points": len(coarse_all),
            "coarse_all_converged": all(r["converged"] for r in coarse_all),
            "sat_pos_mz": r_sat_pos["mean_mz"] if r_sat_pos else None,
            "sat_neg_mz": r_sat_neg["mean_mz"] if r_sat_neg else None,
            "Mr_pos_over_Ms": r_rem_pos["mean_mz"] if r_rem_pos else None,
            "Mr_neg_over_Ms": r_rem_neg["mean_mz"] if r_rem_neg else None,
            "fallback_count": fallback_count,
            "refinement": refine_results,
            "coercivity": hc_summary,
        },
        "nucleation": nuc_res,
        "total_elapsed_s": total_elapsed,
        "disk_bytes": disk_bytes,
    })
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(
        f"[DONE] {run_id} | Hc={hc_summary['Hc_bracket_mT'] if hc_summary else None} mT | "
        f"total={total_elapsed:.1f}s | disk={disk_bytes / 1e6:.2f} MB",
        flush=True,
    )
    return summary


def main():
    parser = argparse.ArgumentParser(description="Phase 2 GPU micromagnetic simulation runner")
    parser.add_argument("--shapes", nargs="+", required=True, choices=sorted(GEOMETRIES.keys()))
    parser.add_argument("--cell-nm", type=float, default=2.0)
    parser.add_argument("--ku", type=float, default=KU_DEFAULT)
    parser.add_argument("--stop-deg-ns", type=float, default=0.01)
    parser.add_argument("--eps", type=float, default=1e-3)
    parser.add_argument("--mode", choices=["static", "hysteresis", "full"], default="full")
    parser.add_argument("--bb-maxiter", type=int, choices=(20000, 100000), default=100000)
    parser.add_argument("--p-demag", type=int, default=None)
    parser.add_argument("--out-root", type=Path, default=SCRIPT_DIR / "runs")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    for shape in args.shapes:
        run_case(
            shape=shape,
            cell_nm=args.cell_nm,
            ku=args.ku,
            stop_deg_ns=args.stop_deg_ns,
            eps=args.eps,
            mode=args.mode,
            p_demag=args.p_demag,
            out_root=args.out_root,
            force=args.force,
            bb_maxiter=args.bb_maxiter,
        )


if __name__ == "__main__":
    main()
