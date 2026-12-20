"""Complete the 1 mT array branches from archived states without replacing prefix rows."""
import json
import logging
import os

os.environ["TORCH_COMPILE_DISABLE"] = "1"
import numpy as np
import torch

import runner as r

KU, EPS, STOP = 8e4, 1e-3, 0.01


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def validate(row):
    if not (row["converged"] and row["energy_ok"] and row["energy_mnp_J"] <= row["energy_limit_mnp_J"]
            and row["rate_deg_ns"] <= STOP and row["max_norm_err"] < 1e-6):
        raise RuntimeError(f"Invalid sweep point {row}")


def full(row, branch):
    if branch == "down":
        return row["reversed_frac"] >= .999 and row["mean_mz"] <= -.999
    return row["positive_frac"] >= .999 and row["mean_mz"] >= .999


def extend(path, summary, branch, rows):
    state, mask, meta = r.build_state(summary["geometry"]["name"], cell_nm=2., ku=KU,
                                      device="cuda:0", dtype=torch.float64)
    if meta != summary["geometry"] or (summary["ku"], summary["eps"], summary["stop_deg_ns"]) != (KU, EPS, STOP):
        raise ValueError(path)
    ext = r.mnp.ExternalField([0., 0., 0.])
    terms = [r.mnp.DemagField(p=summary["p_demag"]), r.mnp.ExchangeField(),
             r.mnp.UniaxialAnisotropyField(), ext]
    ref = summary["hysteresis"]["refinement"][branch]

    def sweep(fields, tag):
        if not fields:
            return []
        points, _ = r._run_field_sequence(state, ext, terms, mask, meta["volume_m3"], KU,
                                           fields, tag, eps=EPS, stop_deg_ns=STOP, keep_states=False)
        for point in points:
            validate(point)
        return points

    if branch == "down":
        state.m = torch.from_numpy(np.load(path / "down_preflip_1mT.npy")).to("cuda:0")
        start = ref["brackets"]["first_reverse_pre_idx"]
    else:
        state.m = torch.from_numpy(np.load(path / "sat_neg.npy")).to("cuda:0")
        b0 = ref["window_coarse_mT"][0]
        sweep(r._aranged_fields(-600, b0, 20.), "up")
        sweep(r._aranged_fields(b0, rows[0]["b_mT"], 5.), "up_5mT")
        start = 0
    tag = branch + "_1mT"
    ext.h = [0., 0., rows[start]["b_mT"] * 1e-3 / r.MU0]
    initial = r.independent_metrics(state, terms, mask, meta["volume_m3"], KU)
    prefix = [initial] + sweep([x["b_mT"] for x in rows[start + 1:]], tag)
    for old, new in zip(rows[start:], prefix, strict=True):
        if (old["reversed_cells"] != new["reversed_cells"] or abs(old["mean_mz"] - new["mean_mz"]) > 1e-8
                or abs(old["energy_mnp_J"] - new["energy_mnp_J"]) > 1e-25
                or old["seeded"] != new.get("seeded", old["seeded"])):
            raise RuntimeError(f"Prefix mismatch: {path} {old['b_mT']} {new['mean_mz']}")
    step = -1 if branch == "down" else 1
    while not full(rows[-1], branch):
        b = rows[-1]["b_mT"] + step
        if abs(b) > 600:
            raise RuntimeError(f"Unresolved {path} {branch}")
        point, = sweep([b], tag)
        point["idx"] = len(rows) - 1
        rows.append(point)
        if full(point, branch) or b % 20 == 0:
            print(path.name, branch, b, point["mean_mz"], flush=True)


def complete(path):
    summary = read(path / "summary.json")
    hy = summary["hysteresis"]
    updates = {}
    for branch, sign in (("down", -1), ("up", 1)):
        file = path / f"refine_{branch}_1mT.json"
        rows = read(file)
        original = len(rows)
        if not full(rows[-1], branch):
            extend(path, summary, branch, rows)
            updates[file] = rows
            hy["fallback_count"] += sum(p["solver"] != "MinimizerBB" for p in rows[original:])
        for i, row in enumerate(rows):
            validate(row)
            if row["b_mT"] != rows[0]["b_mT"] + sign * i:
                raise RuntimeError(f"Gap at {file} {i}")
        ref = hy["refinement"][branch]
        br = r._extract_brackets(rows, branch)
        if any(ref["brackets"][k] != v for k, v in br.items()) or not br["first_reverse_post_idx"]:
            raise RuntimeError(f"Bracket mismatch {file}")
        idx = next(i for i, row in enumerate(rows) if full(row, branch))
        bracket = sorted((rows[idx-1]["b_mT"], rows[idx]["b_mT"]))
        br.update(full_flip_bracket_mT=bracket, full_flip_pre_idx=idx-1, full_flip_post_idx=idx,
                  plateau_width_mT=abs(rows[idx]["b_mT"] - rows[br["first_reverse_post_idx"]]["b_mT"]))
        ref.update(brackets=br, n_1mT=len(rows)-1, window_1mT=[rows[0]["b_mT"], rows[-1]["b_mT"]])
        print(path.name, branch, bracket, br["plateau_width_mT"], flush=True)
    updates[path / "summary.json"] = summary
    for file, data in updates.items():
        tmp = file.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(data, indent=2, allow_nan=False), encoding="utf-8")
        tmp.replace(file)


if __name__ == "__main__":
    logging.disable(logging.INFO)
    for family in ("4x200x50", "5x400x20"):
        for gap in (10, 20, 40):
            complete(r.SCRIPT_DIR / "runs" / f"array_{family}_g{gap}_2nm_Ku80k_eps0.001_tol0.01")
