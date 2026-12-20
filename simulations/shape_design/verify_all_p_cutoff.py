"""Compare both demagnetizing kernels on every distinct production p=50 mesh."""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
REPORT = HERE / "runs" / "m20_all_p_check.json"


def production_meshes():
    meshes = set()
    for root in ("runs", "runs_group_d", "runs_group_e"):
        for file in (HERE / root).glob("*/summary.json"):
            run = json.loads(file.read_text(encoding="utf-8"))
            geo = run["geometry"]
            mesh = tuple(geo["mesh_n"])
            if run["p_demag"] != (50 if max(mesh) > 256 else 100):
                raise ValueError(f"Unexpected p_demag in {file}")
            if run["p_demag"] == 50:
                meshes.add((geo["name"], geo["cell_nm"], mesh))
    if not meshes:
        raise ValueError("No production p=50 runs found. Run groups A–E first.")
    return sorted(meshes)


def check_mesh(name, cell_nm, mesh, tmp):
    import torch
    import magnumnp as mnp
    from geometries import build_state
    from runner import run_static

    state, mask, meta = build_state(name, cell_nm=cell_nm, device="cuda:0", dtype=torch.float64)
    if tuple(meta["mesh_n"]) != mesh or mask.device != torch.device("cuda:0"):
        raise RuntimeError(f"Mesh or device mismatch for {name} {cell_nm} nm")
    case = dict(shape=name, cell_nm=cell_nm, mesh_n=mesh, kind=meta["kind"])
    for p in (50, 100):
        rec = run_static(state, mask, meta, mnp.DemagField(p=p), tmp)
        if state.m.dtype != torch.float64:
            raise RuntimeError("Expected float64")
        rec.pop("regions")
        case[f"p{p}"] = rec
    case["abs_diff"] = {a: abs(case["p50"][f"N{a}_field"] - case["p100"][f"N{a}_field"])
                        for a in "xyz"}
    case["max_abs_diff"] = max(case["abs_diff"].values())
    case["passed"] = case["max_abs_diff"] < 1e-9 and all(
        all(case[p]["checks"].values()) for p in ("p50", "p100"))
    return case


def main():
    os.environ["TORCH_COMPILE_DISABLE"] = "1"
    logging.disable(logging.INFO)
    import torch

    meshes = production_meshes()
    report = dict(gpu=torch.cuda.get_device_name(0), device="cuda:0", dtype="float64",
                  torch_version=torch.__version__, expected_count=len(meshes), cases=[], all_passed=False)
    print(report, flush=True)
    with TemporaryDirectory(dir=REPORT.parent) as tmp:
        for name, cell_nm, mesh in meshes:
            case = check_mesh(name, cell_nm, mesh, Path(tmp))
            report["cases"].append(case)
            print(f"{name} {cell_nm:g} nm {mesh} max diff={case['max_abs_diff']:.6g}", flush=True)
            if not case["passed"]:
                REPORT.write_text(json.dumps(report, indent=2), encoding="utf-8")
                raise SystemExit(f"Cutoff check failed for {name} {cell_nm:g} nm. See {REPORT}")
    report["max_abs_diff"] = max(c["max_abs_diff"] for c in report["cases"])
    report["all_passed"] = True
    REPORT.write_text(json.dumps(report, indent=2, allow_nan=False), encoding="utf-8")
    print(f"PASS {len(meshes)}/{len(meshes)} -> {REPORT}")


if __name__ == "__main__":
    main()
