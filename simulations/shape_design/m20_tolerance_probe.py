import json
import logging
import math
import os
from pathlib import Path
import subprocess
import sys
import threading
import time


def worker(stage, output, preflip=None):
    def timeout():
        print(f"{stage}: time limit", flush=True)
        os._exit(124)

    timer = threading.Timer(12 * 3600 if preflip else 300, timeout)
    timer.daemon = True
    timer.start()
    import benchmark_magnumnp as bench
    from benchmark_magnumnp import mnp, torch

    logging.disable(logging.INFO)
    state, mask, _, _ = bench.make_state("square", 1)
    field = mnp.ExternalField([0., 0., 0.])
    terms = [mnp.DemagField(p=100), mnp.ExchangeField(), mnp.UniaxialAnisotropyField(), field]
    snapshot = preflip or output / "preflip_-180mT.pt"

    def set_field(value):
        field.h = [0., 0., value * .001 / bench.MU0]
        if value * state.m[mask, 2].mean().item() < 0:
            spins = state.m[mask]
            spins[:, 0] += .001
            spins[:, 1] += .00037
            state.m[mask] = torch.nn.functional.normalize(spins, dim=-1)
        energies = [term.E(state).item() for term in terms]
        return sum(energies) + 1e-10 * sum(map(abs, energies))

    def metrics():
        rate, _ = bench.max_dm_dt_deg_ns(state, terms, mask)
        energy = sum(term.E(state).item() for term in terms)
        return rate, energy, state.m[mask, 2].mean().item()

    if stage == "prepare":
        state.m = state.Constant([.01 / math.hypot(1, .01), 0., 1 / math.hypot(1, .01)])
        scale = bench.GAMMA * bench.ALPHA / (1 + bench.ALPHA**2) * 180 / math.pi * 1e-9
        for value in [600, 200, 0, -160, -175, -180]:
            limit = set_field(value)
            mnp.MinimizerBB(terms).minimize(state, maxiter=20000, dm_tol=.005 / scale)
            rate, energy, mean_mz = metrics()
            print(value, rate, energy, mean_mz, flush=True)
            if not (rate <= .01 and energy <= limit and mean_mz > 0):
                raise RuntimeError("pre-flip preparation failed")
        torch.save(state.m.detach().cpu(), snapshot)
    else:
        state.m = torch.load(snapshot, map_location="cuda")
        if preflip:
            field.h = [0., 0., -.180 / bench.MU0]
            rate, energy, mean_mz = metrics()
            if not (rate <= .01 and mean_mz > .99):
                raise RuntimeError("invalid pre-flip snapshot")
            print(f"preflip={snapshot} rate={rate} mean_mz={mean_mz}", flush=True)
        limit = set_field(-185)
        tolerance = float(stage)
        solver = mnp.LLGSolver(terms, no_precession=True, atol=tolerance, rtol=tolerance)
        start = time.monotonic()
        with (output / f"{stage}.jsonl").open("x", buffering=1) as stream:
            step = 0
            streak = 0
            saved = set()
            while True:
                rate, energy, mean_mz = metrics()
                accepted = rate <= .01 and energy <= limit and mean_mz < 0
                extra = {}
                if preflip:
                    reversed_cells = mask & (state.m[..., 2] < 0)
                    count = int(reversed_cells.sum().item())
                    streak = streak + 1 if accepted else 0
                    extra = dict(reversed_cells=count, streak=streak)
                    for name, reached in [("first_reverse", count > 0), ("bulk_flip", mean_mz < 0),
                                          ("converged", streak >= 20)]:
                        if reached and name not in saved:
                            torch.save(state.m.detach().cpu(), output / f"{name}_{step}.pt")
                            saved.add(name)
                            print(f"{name}: step={step} t_ps={step*10}", flush=True)
                print(json.dumps(dict(step=step, elapsed_s=time.monotonic()-start,
                                      time_ps=step*10, rate_deg_ns=rate, energy_J=energy,
                                      mean_mz=mean_mz, converged=accepted, **extra), allow_nan=False), file=stream)
                if (streak >= 20 if preflip else accepted):
                    break
                solver.step(state, 1e-11)
                step += 1
    timer.cancel()


if __name__ == "__main__":
    directory = Path(sys.argv[1])
    if sys.argv[2:3] == ["full"]:
        directory.mkdir(parents=True, exist_ok=False)
        worker("1e-8", directory, Path(sys.argv[3]))
    elif len(sys.argv) > 2:
        worker(sys.argv[2], directory)
    else:
        directory.mkdir(parents=True, exist_ok=False)
        statuses = {}
        for stage in ["prepare", "1e-5", "1e-8"]:
            print(f"starting {stage}", flush=True)
            code = subprocess.run([sys.executable, "-u", __file__, str(directory), stage]).returncode
            statuses[stage] = {0: "completed", 124: "timeout"}.get(code, f"error {code}")
            (directory / "status.json").write_text(json.dumps(statuses, indent=2))
            if stage == "prepare" and code:
                break
