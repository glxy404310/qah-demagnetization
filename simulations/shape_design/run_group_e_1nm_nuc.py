"""Time ten 10 ps steps per geometry, then replay from archived 1 nm preflip states."""
import _thread
import argparse
import threading
import json
import logging
import os
import sys
import time

os.environ["TORCH_COMPILE_DISABLE"] = "1"
import numpy as np
import torch

import runner as r

SHAPES = ("strip_w20", "ring_w40", "hallbar_narrow_probe")
TARGET = dict(strip_w20=-250, ring_w40=-225, hallbar_narrow_probe=-212)
FFT_SHAPE = dict(ring_w40=(750, 750, 8), hallbar_narrow_probe=(1440, 360, 8))
KU, EPS, STOP = 8e4, 1e-3, 0.01


class PaddedDemag(r.mnp.DemagField):
    """Same free-space Newell/dipole kernel. Only FFT work arrays are padded."""
    def __init__(self, p, shape):
        super().__init__(p=p)
        self.shape = shape

    def _shape(self, state):
        if any(a < 2 * n for a, n in zip(self.shape, state.mesh.n)) or any(state.mesh.pbc):
            raise ValueError("Expected open boundaries and padding >= twice each dimension")
        return self.shape

    def h(self, state):
        nx, ny, nz = state.mesh.n
        sx, sy, _ = self._shape(state)
        # Four physical layers: use planar FFTs and perform the finite z
        # convolution as a 12x12 matrix per (kx, ky). Matrix entry (i,z1;j,z2)
        # is the planar transform of the original kernel at displacement z1-z2.
        # Negative indices select the wrapped negative displacements in 2*nz.
        if not hasattr(self, "A"):
            ker = self._init_N(state)
            self.A = torch.empty((sy, sx//2+1, 3*nz, 3*nz), dtype=torch.complex128)
            for i in range(3):
                for j in range(i, 3):
                    real = torch.fft.irfftn(ker[i][j]).permute(2, 1, 0).contiguous()
                    spec = torch.fft.rfft2(real)
                    for z1 in range(nz):
                        for z2 in range(nz):
                            self.A[..., i*nz+z1, j*nz+z2] = spec[z1-z2]
                            self.A[..., j*nz+z1, i*nz+z2] = spec[z1-z2]
            self.A = self.A.view(-1, 3*nz, 3*nz)
        m = (state.material["Ms"] * state.m).permute(3, 2, 1, 0)
        spectrum = torch.fft.rfft2(m, s=(sy, sx)).reshape(3*nz, -1).T.contiguous()
        out = torch.bmm(self.A, spectrum.unsqueeze(-1))
        h = torch.fft.irfft2(out.squeeze(-1).T.contiguous().view(3, nz, sy, sx//2+1))
        return h[:, :, :ny, :nx].permute(3, 2, 1, 0).contiguous()


def compare_fields(state, mask, terms, padded):
    base = sum(t.h(state) for t in terms)[mask]
    test = sum(t.h(state) for t in [padded, *terms[1:]])[mask]
    diff = torch.linalg.vector_norm(test - base, dim=1)
    absolute = diff.max().item()
    magnitude = torch.linalg.vector_norm(base, dim=1)
    relative_inf = absolute / magnitude.max().item()
    pointwise = diff / magnitude
    metrics = dict(max_abs_H_A_m=absolute, max_abs_mu0H_T=absolute*r.MU0,
                   relative_inf=relative_inf, max_pointwise_relative=pointwise.max().item(),
                   min_H_A_m=magnitude.min().item(),
                   H_at_max_pointwise_relative_A_m=magnitude[pointwise.argmax()].item(),
                   cells_relative_ge_1e_12=(pointwise >= 1e-12).sum().item())
    if not (absolute*r.MU0 < 1e-12 and relative_inf < 1e-12):
        raise ValueError(metrics)
    return metrics


def setup(shape):
    path = r.SCRIPT_DIR / "runs_group_e" / f"{shape}_1nm_Ku80k_eps0.001_tol0.01"
    summary = json.loads((path / "summary.json").read_text())
    state, mask, meta = r.build_state(shape, cell_nm=1., ku=KU, device="cuda:0", dtype=torch.float64)
    if meta != summary["geometry"] or (summary["ku"], summary["eps"], summary["stop_deg_ns"]) != (KU, EPS, STOP):
        raise ValueError(shape)
    ext = r.mnp.ExternalField([0., 0., 0.])
    terms = [r.mnp.DemagField(p=summary["p_demag"]), r.mnp.ExchangeField(),
             r.mnp.UniaxialAnisotropyField(), ext]
    pre = torch.from_numpy(np.load(path / "down_preflip_1mT.npy"))
    state.m = pre.to("cuda:0").clone()
    flip, before = summary["hysteresis"]["refinement"]["down"]["brackets"]["first_reverse_bracket_mT"]
    ext.h = [0., 0., before * 1e-3 / r.MU0]
    m = r.independent_metrics(state, terms, mask, meta["volume_m3"], KU)
    if pre.dtype != torch.float64 or m["reversed_cells"] or m["rate_deg_ns"] > STOP or m["max_norm_err"] >= 1e-6:
        raise ValueError(f"Invalid preflip: {shape}")
    return path, summary, state, ext, terms, mask, meta, pre, flip


def benchmark(shape, padded=False):
    path, summary, state, ext, terms, mask, meta, pre, flip = setup(shape)
    b = flip - 5
    if not r.apply_seeded_perturbation(state, mask, b, EPS):
        raise ValueError("Expected opposing field")
    ext.h = [0., 0., b * 1e-3 / r.MU0]
    native_terms = terms
    if padded:
        demag = PaddedDemag(summary["p_demag"], FFT_SHAPE[shape])
        errors = compare_fields(state, mask, terms, demag)
        terms = [demag, *terms[1:]]
    solver = r.mnp.LLGSolver(terms, no_precession=True, atol=r.LLG_ATOL, rtol=r.LLG_RTOL)
    r.sync()
    start = time.perf_counter()
    for _ in range(10):
        solver.step(state, r.LLG_DT_S)
        m = r.independent_metrics(state, terms, mask, meta["volume_m3"], KU)
        if not np.isfinite(m["rate_deg_ns"]) or m["max_norm_err"] >= 1e-6:
            raise ValueError(shape)
    r.sync()
    sec = (time.perf_counter() - start) / 10
    # Order-of-magnitude budget from M2-0 (3.5 mT above bracket midpoint).
    est = sec * 1422 * 3.5 / 5.5
    result = dict(steps=10, b_mT=b, seconds_per_step=sec, estimated_first_reverse_s=est)
    print(shape, result, flush=True)
    file = path / "nuc_benchmark.json"
    if padded:
        record = json.loads(file.read_text())
        record["padded"] = dict(**result, fft_shape_xyz=FFT_SHAPE[shape],
                                speedup=record["seconds_per_step"]/sec,
                                seeded_field_error=errors,
                                step10_field_error=compare_fields(state, mask, native_terms, demag))
        result = record
    file.write_text(json.dumps(result, indent=2, allow_nan=False))


def replay(shape):
    path, summary, state, ext, terms, mask, meta, pre, flip = setup(shape)
    timing = json.loads((path / "nuc_benchmark.json").read_text())
    target = TARGET[shape]
    drive = flip - target
    native = terms
    fft = {"physical_mesh_xyz": meta["mesh_n"], "native_fft_xyz": [2*n for n in meta["mesh_n"]],
           "origin_nm": meta["origin_nm"], "field_errors": {}}
    # No physical cells are added. Check every x,y coordinate against its cell center.
    x, y, _ = state.mesh.SpatialCoordinate()
    diffs = []
    for axis, coord in enumerate((x[:, 0, 0], y[0, :, 0])):
        expected = torch.arange(meta["mesh_n"][axis]) + .5 + meta["origin_nm"][axis]
        diffs.append(float((coord * 1e9 - expected).abs().max().item()))
    if max(diffs) > 1e-12:
        raise ValueError(diffs)
    fft["max_xy_grid_error_nm"] = diffs
    if shape in FFT_SHAPE:
        if "padded" not in timing:
            benchmark(shape, padded=True)
            timing = json.loads((path / "nuc_benchmark.json").read_text())
        demag = PaddedDemag(summary["p_demag"], FFT_SHAPE[shape])
        fft.update(padded_fft_xyz=FFT_SHAPE[shape], speedup=timing["padded"]["speedup"],
                   method="open-boundary xy FFT + exact z convolution using magnum.np kernel",
                   tolerance="max(mu0*norm(dH)) < 1e-12 T and max(norm(dH))/max(norm(H)) < 1e-12",
                   note="Local relative differences can exceed 1e-12 where the four field terms nearly cancel. "
                        "FFT padding does not change the physical mesh, origin, mask or exchange boundaries.")
        ext.h = [0., 0., target * 1e-3 / r.MU0]
        fft["field_errors"]["preflip"] = compare_fields(state, mask, native, demag)
        r.apply_seeded_perturbation(state, mask, target, EPS)
        fft["field_errors"]["seeded"] = compare_fields(state, mask, native, demag)
        terms = [demag, *native[1:]]

    print(f"{shape}: replay {target} mT, delta_b={drive} mT, FFT {fft}", flush=True)
    start = time.monotonic()
    timed_out = threading.Event()

    def on_deadline():
        snap = path / "nuc_first_reverse.npy"
        if not snap.exists() or snap.stat().st_mtime < started_at:
            timed_out.set()
            _thread.interrupt_main()

    started_at = time.time()
    timer = threading.Timer(45 * 60, on_deadline)
    timer.start()
    try:
        nuc = r.run_nucleation_replay(state, ext, terms, mask, meta, KU, pre, target,
                                      eps=EPS, stop_deg_ns=STOP, out_dir=path, tag="nuc")
    except KeyboardInterrupt:
        if not timed_out.is_set():
            raise
        timeout = dict(status="first_reverse_timeout", elapsed_s=time.monotonic()-start,
                       b_target_mT=target, overdrive_mT=drive, benchmark=timing, fft=fft)
        (path / "nuc_timeout.json").write_text(json.dumps(timeout, indent=2, allow_nan=False))
        print(shape, timeout, flush=True)
        return timeout["status"]
    finally:
        timer.cancel()
    if shape in FFT_SHAPE:
        for key, snap in nuc["snapshots"].items():
            state.m = torch.from_numpy(np.load(path / snap["file"])).to("cuda:0")
            fft["field_errors"][key] = compare_fields(state, mask, native, demag)
    nuc["fft"] = fft
    tr = [json.loads(line) for line in (path / "nuc_trajectory.jsonl").read_text().splitlines()]
    for snap in nuc["snapshots"].values():
        snap["elapsed_s"] = tr[snap["step"]]["elapsed_s"]
    if not (nuc["seeded"] and nuc["converged_sustained"] and nuc["llg_flipped"]
            and nuc["final_max_norm_err"] < 1e-6):
        raise RuntimeError(shape)
    first = nuc["snapshots"]["first_reverse"]
    first["spatial_nm"]["reversed_cells"] = first["reversed_cells"]
    nuc.update(benchmark=timing, b_flip_1mT=flip, overdrive_mT=drive, no_precession=True)
    summary["nucleation"] = nuc
    for file, data in [("nuc_summary.json", nuc), ("summary.json", summary)]:
        (path / file).write_text(json.dumps(data, indent=2, allow_nan=False))
    print(shape, first, nuc["elapsed_s"], flush=True)
    return "completed"


def main():
    logging.disable(logging.INFO)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--only", choices=["benchmark", "replay", "both"], default="both")
    parser.add_argument("--shapes", choices=SHAPES, nargs="+", default=SHAPES)
    args = parser.parse_args()
    print(torch.cuda.get_device_name(0), flush=True)
    exit_code = 0
    if args.only != "replay":
        for shape in args.shapes:
            benchmark(shape)
    if args.only != "benchmark":
        for shape in args.shapes:
            if replay(shape) == "first_reverse_timeout":
                exit_code = 124
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
