"""M2-0 local GPU verification of seeded reversal and critical-point LLG replay."""
import json
import math
from pathlib import Path

import benchmark_magnumnp as b
from benchmark_magnumnp import mnp, torch

ROOT = Path(__file__).parent / "runs" / "m20_reversal"
ROOT.mkdir(parents=True, exist_ok=True)


def run(shape, cell):
    state, mask, _, area = b.make_state(shape, cell)
    state.m = state.Constant([0.01 / math.hypot(1, .01), 0, 1 / math.hypot(1, .01)])
    state.m[~mask] = 0
    ext = mnp.ExternalField([0., 0., 0.])
    terms = [mnp.DemagField(p=100), mnp.ExchangeField(), mnp.UniaxialAnisotropyField(), ext]
    scale = b.GAMMA * b.ALPHA / (1 + b.ALPHA**2) * 180 / math.pi * 1e-9
    records = []
    for field in [600, 200, 0, -160, -175, -180, -181, -182, -183, -184, -185]:
        ext.h = [0., 0., field * .001 / b.MU0]
        if field * state.m[mask, 2].mean().item() < 0:
            m = state.m[mask]
            m[:, 0] += .001
            m[:, 1] += .00037
            state.m[mask] = torch.nn.functional.normalize(m, dim=-1)
        initial = state.m.clone()
        energies = [term.E(state).item() for term in terms]
        limit = sum(energies) + 1e-10 * sum(map(abs, energies))

        def check():
            rate, _ = b.max_dm_dt_deg_ns(state, terms, mask)
            energy = sum(term.E(state).item() for term in terms)
            return rate, energy, math.isfinite(energy) and rate <= .01 and energy <= limit

        mnp.MinimizerBB(terms).minimize(state, maxiter=20000, dm_tol=.005 / scale)
        rate, energy, accepted = check()
        replay = not accepted or (cell == 1 and field == -185)
        samples = []
        if replay:
            state.m = initial
            solver = mnp.LLGSolver(terms, no_precession=True)
            for step in range(1, 20001):
                solver.step(state, 1e-11)
                rate, energy, accepted = check()
                reverse = mask & (state.m[..., 2] < 0)
                n = int(reverse.sum().item())
                if not samples or (n and not samples[-1][2]) or accepted:
                    torch.save(state.m.detach().cpu(), ROOT / f"{shape}_{cell}_{field}_{step}.pt")
                samples.append([step, rate, n])
                if accepted or not math.isfinite(rate) or not math.isfinite(energy):
                    break
        row = dict(field_mT=field, rate_deg_ns=rate, energy_J=energy, converged=accepted,
                   mean_mz=state.m[mask, 2].mean().item(), llg_replay=replay, samples=samples)
        records.append(row)
        path = ROOT / f"{shape}_{cell}nm.json"
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(dict(area_nm2=area, cell_nm=cell, p=100, steps=records)))
        tmp.replace(path)
        print(shape, cell, field, rate, accepted, flush=True)
        if not accepted:
            break


if __name__ == "__main__":
    print(torch.cuda.get_device_name(0), flush=True)
    for shape, cell in [("square", 1), ("square", 2), ("circle", 2)]:
        run(shape, cell)
