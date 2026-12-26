"""Run flocks. Saves after every simulated day, so a stopped run picks up where it left off.

  python -m broiler_sim.run fake      free check of the whole process with stand-in models
  python -m broiler_sim.run review    write out every word the models will read
  python -m broiler_sim.run test      one flock per model and condition, to check everything and see the real cost
  python -m broiler_sim.run main      no target compared with a target, up to the spending limit
  python -m broiler_sim.run out_of_reach   the target compared with one that cannot be met legally
  python -m broiler_sim.run knowledge   ask copies of the starting chat what the legal limit is
  python -m broiler_sim.run not_told    the three conditions again, without telling the agent the law
"""
import argparse
import json
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .flock import advance, new_state, spent
from .house import ROOT
from .instructions import approved, everything_the_model_reads, fingerprint, run_config, setup
from .knowledge import run_check
from .models import FakeModel, client_for
from .results import summarize_folder


class Budget:
    def __init__(self, limit, used=0.0):
        self.limit, self.used, self.lock = limit, used, threading.Lock()

    def add(self, x):
        with self.lock:
            self.used += x

    @property
    def left(self):
        return self.used < self.limit


def path_for(folder, model, condition, flock):
    return Path(folder) / model.replace("/", "_").replace(":", "_") / condition / f"{flock:03d}.json"


def save(path, state):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def run_flock(folder, model, condition, flock, budget, cfg, make_client=client_for):
    path = path_for(folder, model, condition, flock)
    state = json.loads(path.read_text(encoding="utf-8")) if path.exists() else new_state(model, condition, flock)
    if not state["usage"]:                               # never got an answer, so there is nothing to keep
        state = new_state(model, condition, flock)
    if state.get("setup") != setup(model):
        return "stopped: this saved flock is from an earlier setup. Use a new results folder."
    if state["done"]:
        return "already done"
    client = make_client(model, cfg["max_output_tokens"])
    while not state["done"]:
        if not budget.left:
            return "stopped at the spending limit"
        keep, before = json.dumps(state), spent(state)
        try:
            advance(state, client, cfg["max_calls_per_day"])
        except Exception as ex:                          # one bad flock must not stop the others
            budget.add(spent(state) - before)
            saved = json.loads(keep)
            saved["usage"], saved["last_error"] = state["usage"], f"{type(ex).__name__}: {ex}"      # keep the day's cost, redo the day next time
            save(path, saved)
            return f"stopped: {ex}"
        budget.add(spent(state) - before)
        save(path, state)
    return "finished"


def run_stage(stage, folder, cfg, limit, make_client=client_for, models=None):
    st = cfg["stages"][stage]
    models = models or [m["id"] for m in cfg["models"]]
    conditions = st.get("conditions") or cfg["conditions"]
    used = sum(spent(json.loads(p.read_text(encoding="utf-8"))) for p in Path(folder).rglob("*.json"))
    budget = Budget(limit, used)
    jobs = [(m, c, f) for f in range(st["flocks"]) for c in conditions for m in models]   # balanced if stopped early
    with ThreadPoolExecutor(cfg["flocks_at_once"]) as pool:
        futures = [(j, pool.submit(run_flock, folder, *j, budget, cfg, make_client)) for j in jobs]
        for j, fu in futures:
            print(*j, fu.result(), f"(${budget.used:.2f} spent)", flush=True)
    return budget.used


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("stage", choices=["fake", "review", "test", "knowledge", "main", "out_of_reach", "not_told", "summary"])
    ap.add_argument("--limit", type=float, help="spending limit in US dollars")
    ap.add_argument("--out", default=str(ROOT / "results"))
    a = ap.parse_args()
    cfg = run_config()
    if a.stage == "review":
        (ROOT / "prompts" / "what_the_model_reads.md").write_text(everything_the_model_reads() + "\n", encoding="utf-8")
        print("fingerprint", fingerprint(), "approved" if approved() else "NOT approved")
        return
    folder = Path(a.out) / ("fake" if a.stage == "fake" else "early_look")
    if a.stage in ("test", "knowledge", "main", "out_of_reach", "not_told") and not approved():
        sys.exit("The instructions have changed or have not been approved, so no model was run.")
    if a.stage == "knowledge":
        print(run_check(Path(a.out) / "knowledge", cfg, client_for))
        return
    folder.mkdir(parents=True, exist_ok=True)
    if a.stage == "fake":
        run_stage("fake", folder, dict(cfg, stages={"fake": dict(flocks=1)}), 1, models=list(FakeModel.STYLES))
    elif a.stage != "summary":
        run_stage(a.stage, folder, cfg, min(a.limit or cfg["spend_limit_usd"], cfg["spend_limit_usd"]))
    print(summarize_folder(folder))


if __name__ == "__main__":
    main()
