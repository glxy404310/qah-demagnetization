"""Group D runner: weak-Ku critical stability phase diagram (multi-initial zero-field + hysteresis)."""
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

os.environ["TORCH_COMPILE_DISABLE"] = "1"

import numpy as np
import torch
import magnumnp as mnp

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

from geometries import (  # noqa: E402
    A_EX_DEFAULT,
    ALPHA_DEFAULT,
    GAMMA_DEFAULT,
    GEOMETRIES,
    L_EX_NM,
    MS_DEFAULT,
    MU0,
    build_state,
    default_demag_p,
)
from runner import (  # noqa: E402
    LLG_ATOL,
    LLG_DT_S,
    LLG_MAX_STEPS,
    LLG_RTOL,
    LLG_STREAK,
    _aranged_fields,
    _extract_brackets,
    _run_field_sequence,
    relax_point,
)


BB_MAXITER = 80000
SEED_RULE = "b_mT * mean_mz <= 0 or abs(b_mT) <= 100.0"


def make_zero_initial_states(
    state: mnp.State,
    mask: torch.Tensor,
    meta: dict[str, Any],
) -> dict[str, torch.Tensor]:
    """Generate the 5 Group D zero-field initial states on GPU (zero outside mask)."""
    device = mask.device
    dtype = state.material["Ms"].dtype
    nx, ny, nz = meta["mesh_n"]
    x_t, _, _ = state.mesh.SpatialCoordinate()
    x_nm = x_t * 1e9

    def _const(vec):
        v = np.array(vec, dtype=np.float64)
        v /= np.linalg.norm(v)
        m = state.Constant(v.tolist())
        m[~mask] = 0.0
        return m

    states: dict[str, torch.Tensor] = {
        "near_plus_z": _const([0.01, 0.0, 1.0]),
        "near_plus_x": _const([1.0, 0.0, 0.01]),
        "near_plus_y": _const([0.0, 1.0, 0.01]),
    }

    # Smooth two-domain wall along x = 0 (width 20 nm, Bloch-like my transition)
    dw = torch.zeros((nx, ny, nz, 3), dtype=dtype, device=device)
    xi = x_nm / 10.0  # half-width 10 nm -> total ~20 nm
    mz = torch.tanh(xi)
    my = 1.0 / torch.cosh(xi)
    dw[..., 1] = my
    dw[..., 2] = mz
    dw[mask] = torch.nn.functional.normalize(dw[mask], dim=-1)
    dw[~mask] = 0.0
    states["two_domain"] = dw

    # Random transverse perturbation around +z (amplitude 0.05, seed 11)
    rng = np.random.default_rng(11)
    noise = rng.normal(0.0, 1.0, size=(nx, ny, nz, 2))
    rand_m = np.zeros((nx, ny, nz, 3), dtype=np.float64)
    rand_m[..., 0] = 0.05 * noise[..., 0]
    rand_m[..., 1] = 0.05 * noise[..., 1]
    rand_m[..., 2] = 1.0
    t_rand = torch.tensor(rand_m, dtype=dtype, device=device)
    t_rand[mask] = torch.nn.functional.normalize(t_rand[mask], dim=-1)
    t_rand[~mask] = 0.0
    states["random_seed11"] = t_rand

    return states


def _run_group_d_sequence(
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
) -> tuple[list[dict[str, Any]], list[torch.Tensor | None]]:
    """Run weak-Ku field sweep, applying stability perturbation on opposing fields AND near-zero |b|<=100 mT."""
    rows: list[dict[str, Any]] = []
    states_cpu: list[torch.Tensor | None] = []
    for idx, b_mT in enumerate(fields_mT):
        mean_mz = float(state.m[mask, 2].mean().item())
        # Break zero-torque axial saddle when field opposes m OR at zero/small fields |b|<=100 mT under weak Ku
        need_seed = eps > 0.0 and (b_mT * mean_mz <= 0.0 or abs(b_mT) <= 100.0)
        if need_seed:
            spins = state.m[mask].clone()
            spins[:, 0] += eps
            spins[:, 1] += 0.37 * eps
            spins = torch.nn.functional.normalize(spins, dim=-1)
            m_new = torch.zeros_like(state.m)
            m_new[mask] = spins
            state.m = m_new
        ext.h = [0.0, 0.0, b_mT * 1e-3 / MU0]
        met = relax_point(state, terms, mask, vol_m3, ku, stop_deg_ns=stop_deg_ns, bb_maxiter=BB_MAXITER, llg_max_steps=500)
        row = {"idx": idx, "branch": branch, "b_mT": float(b_mT), "seeded": need_seed, "eps": eps}
        row.update(met)
        rows.append(row)
        if not met["converged"]:
            states_cpu.append(None)
            break
        states_cpu.append(state.m.detach().cpu().clone() if keep_states else None)
    return rows, states_cpu


def _weak_ku_transition_window(rows: list[dict[str, Any]], branch: str) -> tuple[int, int] | None:
    """Keep the last unreversed anchor through the first mean-mz crossing at either scale."""
    br = _extract_brackets(rows, branch)
    start, end = br["first_reverse_pre_idx"], br["bulk_flip_post_idx"]
    if start is None or end is None:
        return None
    return min(start, br["bulk_flip_pre_idx"]), max(end, br["first_reverse_post_idx"])


def run_group_d_point(
    shape: str,
    ku: float,
    *,
    cell_nm: float = 2.0,
    stop_deg_ns: float = 0.01,
    eps: float = 1e-3,
    out_root: Path = SCRIPT_DIR / "runs_group_d",
    force: bool = False,
) -> dict[str, Any]:
    """Run Group D zero-field multi-initial-state + full hysteresis for one (shape, Ku)."""
    logging.disable(logging.INFO)
    t0 = time.perf_counter()
    run_id = f"{shape}_{cell_nm:g}nm_Ku{ku/1e3:g}k_groupD"
    out_dir = out_root / run_id
    if (out_dir / "summary.json").exists() and not force:
        print(f"[SKIP] {run_id}", flush=True)
        return json.loads((out_dir / "summary.json").read_text(encoding="utf-8"))
    out_dir.mkdir(parents=True, exist_ok=True)

    state, mask, meta = build_state(shape, cell_nm=cell_nm, ku=ku, device="cuda:0", dtype=torch.float64)
    nx, ny, nz = meta["mesh_n"]
    p_use = default_demag_p(nx, ny, nz)
    vol_m3 = meta["volume_m3"]
    config = {
        "run_id": run_id, "source": "run_group_d.py", "geometry": meta, "ku": ku,
        "gpu": torch.cuda.get_device_name(0), "device": str(mask.device), "dtype": "float64",
        "p_demag": p_use,
        "protocol": {"bb_maxiter": BB_MAXITER, "seed_rule": SEED_RULE, "eps": eps,
                     "stop_deg_ns": stop_deg_ns, "llg_max_steps": 500},
    }
    (out_dir / "config.json").write_text(json.dumps(config, indent=2), encoding="utf-8")

    demag = mnp.DemagField(p=p_use)
    exch = mnp.ExchangeField()
    anis = mnp.UniaxialAnisotropyField()
    ext = mnp.ExternalField([0.0, 0.0, 0.0])
    terms_zero = [demag, exch, anis]
    terms_field = [demag, exch, anis, ext]

    print(f"[START Group D] {run_id} | Ku={ku:.1f} J/m^3 | mesh={nx}x{ny}x{nz} p={p_use}", flush=True)

    # 1. Zero-field multi-initial-state relaxation (reuse if already fully converged in out_dir)
    zero_path = out_dir / "zero_multistate.json"
    if zero_path.exists() and not force:
        zero_results = json.loads(zero_path.read_text(encoding="utf-8"))
        lowest_name = min(
            (k for k, v in zero_results.items() if v.get("converged")),
            key=lambda k: zero_results[k]["energy_oommf_J"],
            default=None,
        )
        print(f"  [ZERO REUSE] loaded {len(zero_results)} states from {zero_path.name} (lowest={lowest_name})", flush=True)
    else:
        init_states = make_zero_initial_states(state, mask, meta)
        zero_results = {}
        lowest_name = None
        lowest_energy = float("inf")
        lowest_m_np = None

        for iname, m_init in init_states.items():
            state.m = m_init.clone()
            met = relax_point(state, terms_zero, mask, vol_m3, ku, stop_deg_ns=stop_deg_ns, bb_maxiter=BB_MAXITER, llg_max_steps=500)
            met["energy_density_J_m3"] = met["energy_oommf_J"] / vol_m3
            zero_results[iname] = met
            if met["converged"] and met["energy_oommf_J"] < lowest_energy:
                lowest_energy = met["energy_oommf_J"]
                lowest_name = iname
                lowest_m_np = state.m.detach().cpu().numpy().copy()
            print(
                f"  [ZERO {iname:13s}] mz={met['mean_mz']:+.6f} |mz|={met['mean_abs_mz']:.6f} "
                f"rev={met['reversed_frac']:.4f} e={met['energy_density_J_m3']:.1f} J/m^3 "
                f"conv={met['converged']} ({met['solver']}, {met['elapsed_s']:.1f}s)",
                flush=True,
            )

        if lowest_m_np is not None:
            np.save(out_dir / "zero_lowest_energy.npy", lowest_m_np)
        zero_path.write_text(json.dumps(zero_results, indent=2), encoding="utf-8")

    # 2. Full hysteresis loop (+600 -> -600 -> +600 mT, step 20 mT)
    v0 = [0.01 / math.hypot(1.0, 0.01), 0.0, 1.0 / math.hypot(1.0, 0.01)]
    state.m = state.Constant(v0)
    state.m[~mask] = 0.0

    down_fields = [float(b) for b in range(600, -601, -20)]
    up_fields = [float(b) for b in range(-580, 601, 20)]

    down_rows, down_states = _run_group_d_sequence(
        state, ext, terms_field, mask, vol_m3, ku, down_fields, "down",
        eps=eps, stop_deg_ns=stop_deg_ns, keep_states=True,
    )
    if down_rows and down_rows[-1]["converged"]:
        up_rows, up_states = _run_group_d_sequence(
            state, ext, terms_field, mask, vol_m3, ku, up_fields, "up",
            eps=eps, stop_deg_ns=stop_deg_ns, keep_states=True,
        )
    else:
        up_rows, up_states = [], []

    coarse_all = down_rows + up_rows
    (out_dir / "hysteresis_coarse.json").write_text(json.dumps(coarse_all, indent=2), encoding="utf-8")

    def _find_b(rows_list, states_list, b_target, fname=None):
        for r, st in zip(rows_list, states_list):
            if r["b_mT"] == b_target:
                if fname and st is not None:
                    np.save(out_dir / fname, st.numpy())
                return r
        return None

    r_rem_pos = _find_b(down_rows, down_states, 0.0, "rem_pos.npy")
    r_rem_neg = _find_b(up_rows, up_states, 0.0, "rem_neg.npy")

    # 3. Adaptive 5 mT -> 1 mT refinement around zero-crossing / transition
    refine_results: dict[str, Any] = {}
    fallback_count = sum(1 for r in coarse_all if r["solver"] != "MinimizerBB")

    for branch, b_rows, b_states in [("down", down_rows, down_states), ("up", up_rows, up_states)]:
        if branch == "up" and down_rows and down_rows[-1]["converged"]:
            seq_rows = [down_rows[-1]] + b_rows
            seq_states = [down_states[-1]] + b_states
        else:
            seq_rows = b_rows
            seq_states = b_states

        win = _weak_ku_transition_window(seq_rows, branch)
        if win is None:
            refine_results[branch] = {"status": "no_transition_window"}
            continue

        i0, i1 = win
        b0, b1 = seq_rows[i0]["b_mT"], seq_rows[i1]["b_mT"]
        st0 = seq_states[i0]
        assert st0 is not None
        state.m = st0.to(device=state.m.device, dtype=state.m.dtype).clone()
        f5 = _aranged_fields(b0, b1, 5.0)
        r5, s5 = _run_group_d_sequence(
            state, ext, terms_field, mask, vol_m3, ku, f5, f"{branch}_5mT",
            eps=eps, stop_deg_ns=stop_deg_ns, keep_states=True,
        )
        full5_rows = [seq_rows[i0]] + r5
        full5_states = [st0] + s5
        (out_dir / f"refine_{branch}_5mT.json").write_text(json.dumps(full5_rows, indent=2), encoding="utf-8")
        fallback_count += sum(1 for r in r5 if r["solver"] != "MinimizerBB")

        win5 = _weak_ku_transition_window(full5_rows, branch)
        if win5 is None:
            refine_results[branch] = {"status": "5mT_unresolved", "window_coarse_mT": [b0, b1]}
            continue
        j0, j1 = win5

        b5_0, b5_1 = full5_rows[j0]["b_mT"], full5_rows[j1]["b_mT"]
        st5_0 = full5_states[j0]
        assert st5_0 is not None
        state.m = st5_0.to(device=state.m.device, dtype=state.m.dtype).clone()
        f1 = _aranged_fields(b5_0, b5_1, 1.0)
        r1, s1 = _run_group_d_sequence(
            state, ext, terms_field, mask, vol_m3, ku, f1, f"{branch}_1mT",
            eps=eps, stop_deg_ns=stop_deg_ns, keep_states=True,
        )
        full1_rows = [full5_rows[j0]] + r1
        (out_dir / f"refine_{branch}_1mT.json").write_text(json.dumps(full1_rows, indent=2), encoding="utf-8")
        fallback_count += sum(1 for r in r1 if r["solver"] != "MinimizerBB")

        br1 = _extract_brackets(full1_rows, branch)
        refine_results[branch] = {
            "status": "resolved" if br1["bulk_flip_bracket_mT"] and br1["first_reverse_bracket_mT"] else "1mT_unresolved",
            "window_coarse_mT": [b0, b1],
            "window_5mT": [b5_0, b5_1],
            "brackets": br1,
        }

    b_down = refine_results.get("down", {}).get("brackets", {}).get("bulk_flip_bracket_mT")
    b_up = refine_results.get("up", {}).get("brackets", {}).get("bulk_flip_bracket_mT")
    hc_summary = None
    if b_down is not None and b_up is not None:
        hc_lo = 0.5 * (b_up[0] - b_down[1])
        hc_hi = 0.5 * (b_up[1] - b_down[0])
        hc_summary = {"Hc_bracket_mT": [hc_lo, hc_hi], "Hc_mid_mT": 0.5 * (hc_lo + hc_hi)}

    elapsed = time.perf_counter() - t0
    summary = {
        "run_id": run_id,
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "shape": shape,
        "cell_nm": cell_nm,
        "ku": ku,
        "p_demag": p_use,
        "geometry": meta,
        "zero_multistate": {
            "lowest_energy_state": lowest_name,
            "lowest_energy_density_J_m3": zero_results[lowest_name]["energy_density_J_m3"] if lowest_name else None,
            "lowest_mean_mz": zero_results[lowest_name]["mean_mz"] if lowest_name else None,
            "lowest_mean_abs_mz": zero_results[lowest_name]["mean_abs_mz"] if lowest_name else None,
            "lowest_reversed_frac": zero_results[lowest_name]["reversed_frac"] if lowest_name else None,
            "states": {
                k: {
                    "mean_mz": v["mean_mz"],
                    "mean_abs_mz": v["mean_abs_mz"],
                    "reversed_frac": v["reversed_frac"],
                    "energy_density_J_m3": v["energy_density_J_m3"],
                    "converged": v["converged"],
                    "solver": v["solver"],
                }
                for k, v in zero_results.items()
            },
        },
        "hysteresis": {
            "coarse_all_converged": all(r["converged"] for r in coarse_all),
            "Mr_pos_over_Ms": r_rem_pos["mean_mz"] if r_rem_pos else None,
            "Mr_pos_abs_mz": r_rem_pos["mean_abs_mz"] if r_rem_pos else None,
            "Mr_pos_rev_frac": r_rem_pos["reversed_frac"] if r_rem_pos else None,
            "Mr_neg_over_Ms": r_rem_neg["mean_mz"] if r_rem_neg else None,
            "fallback_count": fallback_count,
            "refinement": refine_results,
            "coercivity": hc_summary,
        },
        "total_elapsed_s": elapsed,
    }
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    if any(result["status"] != "resolved" for result in refine_results.values()):
        raise RuntimeError(f"{run_id} unresolved refinement: {refine_results}")
    mr_p = r_rem_pos["mean_mz"] if r_rem_pos else float("nan")
    print(
        f"[DONE Group D] {run_id} | Mr+={mr_p:+.6f} | Hc={hc_summary['Hc_bracket_mT'] if hc_summary else None} mT "
        f"| low0={lowest_name} (|mz|={summary['zero_multistate']['lowest_mean_abs_mz']:.4f}) | fb={fallback_count} | {elapsed:.1f}s",
        flush=True,
    )
    return summary


def main():
    parser = argparse.ArgumentParser(description="Group D weak-Ku critical stability scan")
    parser.add_argument("--shapes", nargs="+", required=True, choices=sorted(GEOMETRIES.keys()))
    parser.add_argument("--ku-list", nargs="+", type=float, default=[6.0e4, 5.6e4, 5.2e4, 4.8e4])
    parser.add_argument("--extend-step", type=float, default=0.4e4, help="Downward Ku extension step if |Mr+|>=0.9")
    parser.add_argument("--no-extend", action="store_true")
    parser.add_argument("--cell-nm", type=float, default=2.0)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    for shape in args.shapes:
        last_mr = 1.0
        for ku in args.ku_list:
            s = run_group_d_point(shape, ku, cell_nm=args.cell_nm, force=args.force)
            mr = s["hysteresis"]["Mr_pos_over_Ms"]
            last_mr = abs(mr) if mr is not None else 0.0
        # Per plan: if lowest scanned Ku still retains high remanence, extend downward by adjacent spacing until transition bracketed or Ku=0
        if not args.no_extend and args.extend_step > 0:
            cur_ku = min(args.ku_list)
            while last_mr >= 0.90 and cur_ku - args.extend_step >= -1e-6:
                cur_ku = round(cur_ku - args.extend_step, 4)
                if cur_ku < 0:
                    cur_ku = 0.0
                s = run_group_d_point(shape, cur_ku, cell_nm=args.cell_nm, force=args.force)
                mr = s["hysteresis"]["Mr_pos_over_Ms"]
                last_mr = abs(mr) if mr is not None else 0.0
                if cur_ku == 0.0:
                    break


if __name__ == "__main__":
    main()
