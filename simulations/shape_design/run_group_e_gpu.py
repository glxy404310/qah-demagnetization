"""Group E GPU verification suite: 1 nm mesh refinement, tighter stopping tol (0.005 deg/ns), and eps sensitivity."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

from runner import run_case  # noqa: E402

DEFAULT_SHAPES = ["ref_square", "strip_w20", "ring_w40", "hallbar_narrow_probe"]


def main():
    parser = argparse.ArgumentParser(description="Group E GPU reliability checks (1 nm, tight tol, eps sweep)")
    parser.add_argument("--shapes", nargs="+", default=DEFAULT_SHAPES)
    parser.add_argument("--only", choices=["all", "tol_eps", "mesh_1nm"], default="all")
    parser.add_argument("--out-root", type=Path, default=SCRIPT_DIR / "runs_group_e")
    parser.add_argument("--bb-maxiter", type=int, choices=(20000, 100000), default=100000)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    options = dict(ku=8e4, mode="hysteresis", out_root=args.out_root, force=args.force, bb_maxiter=args.bb_maxiter)
    if args.only in ("all", "tol_eps"):
        print("=== GROUP E.1: TIGHT STOPPING TOLERANCE (0.005 deg/ns, 2 nm) ===", flush=True)
        for s in args.shapes:
            run_case(s, cell_nm=2.0, stop_deg_ns=0.005, eps=1e-3, **options)

        print("\n=== GROUP E.2: PERTURBATION AMPLITUDE SENSITIVITY (eps=1e-4 & 1e-2, 2 nm) ===", flush=True)
        for eps in (1e-4, 1e-2):
            for s in args.shapes:
                run_case(s, cell_nm=2.0, stop_deg_ns=0.01, eps=eps, **options)

    if args.only in ("all", "mesh_1nm"):
        print("\n=== GROUP E.3: 1 nm MESH REFINEMENT (GPU float64, 1 mT refinement) ===", flush=True)
        for s in args.shapes:
            run_case(s, cell_nm=1.0, stop_deg_ns=0.01, eps=1e-3, **options)


if __name__ == "__main__":
    main()
