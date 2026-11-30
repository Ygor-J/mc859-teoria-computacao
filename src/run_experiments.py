"""Experimentos finais: atribuição (A) x representantes (R) x compacto (C) x EEGP.

Cada execução é um subprocesso e vira uma linha de results/experimentos.csv assim
que termina. Reexecutar o comando continua de onde parou.

  python run_experiments.py --time-limit 900
  python run_experiments.py --time-limit 10 --sizes 20 --out /tmp/teste.csv   # teste
"""
import argparse
import csv
import json
import os
import subprocess
import sys
import time

from generate_planted_instances import REGIMES, SEEDS, SIZES
from instance import Instance

HERE = os.path.dirname(os.path.abspath(__file__))
INST_DIR = os.path.join(HERE, "..", "instances")
DEFAULT_OUT = os.path.join(HERE, "..", "results", "experimentos.csv")

MAX_N_AR = 120        # A e R só até este tamanho; C e EEGP em todos
MAX_N_R_EDGE = 40
LOOSE_SIZES = (40, 80)  # subconjunto da seed 0 com orçamento 10% maior
MAX_NONZEROS = 30_000_000

FIELDS = ["instancia", "regime", "n", "seed", "recursos", "unidades", "cores", "pico", "modelo", "objetivo",
          "orcamento", "budget", "time_limit", "threads", "status", "valor", "limitante", "gap", "tempo_s", "build_s",
          "lp", "lp_tempo_s", "nos", "n_vars", "n_constrs", "n_nonzeros", "cores_usadas", "custo", "verificacao"]


def run_one(task: dict) -> dict:
    """Executa uma tarefa neste processo e devolve os campos de resultado."""
    from bruteforce import _peak_usage
    from common import ModelTooLarge
    from eegp_heuristic import solve_eegp
    from model_compact import solve_compact
    from model_pli import solve_pli
    from model_representatives import solve_representatives
    from verify import verify

    inst = Instance.load(os.path.join(INST_DIR, task["instancia"] + ".json"))
    out = dict(recursos=len(inst.resources), unidades=sum(p.demand for p in inst.processes),
               cores=inst.total_colors(), pico=_peak_usage(inst.processes))

    if task["modelo"] == "EEGP":
        h = solve_eegp(inst)
        out.update(status="heuristica" if h.feasible else "sem_solucao", tempo_s=h.runtime_s,
                   valor=h.n_active_colors, cores_usadas=h.n_active_colors, custo=h.cost)
        return out

    solvers = {
        "A-aresta": lambda **k: solve_pli(inst, conflict="edge", **k),
        "A-clique": lambda **k: solve_pli(inst, conflict="clique", **k),
        "R-aresta": lambda **k: solve_representatives(inst, conflict="edge", **k),
        "R-clique": lambda **k: solve_representatives(inst, conflict="clique", **k),
        "C": lambda **k: solve_compact(inst, **k),
    }
    try:
        r = solvers[task["modelo"]](objective=task["objetivo"], budget=task["budget"],
                                    time_limit_s=task["time_limit"], threads=task["threads"],
                                    compute_lp=True, max_nonzeros=MAX_NONZEROS)
    except ModelTooLarge as e:
        out.update(status="too_large", verificacao=str(e))
        return out
    errors = verify(inst, r, task["objetivo"], task["budget"]) if r.assignment else []
    out.update(status=r.status, valor=r.objective, limitante=r.best_bound, gap=r.gap, tempo_s=r.runtime_s,
               build_s=r.build_s, lp=r.lp_bound, lp_tempo_s=r.lp_time_s, nos=r.nodes, n_vars=r.n_vars,
               n_constrs=r.n_constrs, n_nonzeros=r.n_nonzeros, cores_usadas=r.n_active_colors, custo=r.cost,
               verificacao="; ".join(errors) if errors else ("ok" if r.assignment else "sem_solucao"))
    return out


def run_isolated(task: dict) -> dict:
    """Repete a tarefa se o computador dormir no meio ou se a licença ficar sem rede."""
    while True:
        wall, awake = time.time(), time.monotonic()  # no macOS, monotonic para durante o sono
        result = run_subprocess(task)
        slept = (time.time() - wall) - (time.monotonic() - awake)
        if slept > 5:
            print(f"  repetindo: o computador dormiu {slept:.0f}s", flush=True)
            continue
        if result["status"].startswith("erro") and "gurobi.com" in str(result.get("verificacao")):
            print("  sem rede para a licença; nova tentativa em 60s", flush=True)
            time.sleep(60)
            continue
        return result


def run_subprocess(task: dict) -> dict:
    # margem para construção, relaxação linear e presolve que passa do limite
    limit = 2 * task["time_limit"] + 900
    try:
        proc = subprocess.run([sys.executable, os.path.abspath(__file__), "--worker", json.dumps(task)],
                              capture_output=True, text=True, timeout=limit)
    except subprocess.TimeoutExpired:
        return {"status": "hard_timeout"}
    for line in proc.stdout.splitlines():
        if line.startswith("RESULT "):
            return json.loads(line[7:])
    lines = proc.stderr.strip().splitlines()
    return {"status": f"erro({proc.returncode})", "verificacao": lines[-1][:200] if lines else ""}


def read_rows(path):
    if not os.path.exists(path):
        return []
    with open(path) as f:
        return list(csv.DictReader(f))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--time-limit", type=float, default=900)
    ap.add_argument("--threads", type=int, default=8)
    ap.add_argument("--sizes", type=int, nargs="*", default=SIZES)
    ap.add_argument("--out", default=DEFAULT_OUT)
    ap.add_argument("--worker")
    args = ap.parse_args()
    if args.worker:
        print("RESULT " + json.dumps(run_one(json.loads(args.worker))), flush=True)
        return

    rows = read_rows(args.out)
    # erros (ex.: licença sem internet) são refeitos; o resto é mantido
    rows = [r for r in rows if not r["status"].startswith("erro")]
    done = {(r["instancia"], r["modelo"], r["objetivo"], r["orcamento"]): r for r in rows}
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)

    def execute(base, modelo, objetivo, orcamento, budget):
        key = (base["instancia"], modelo, objetivo, orcamento)
        if key in done:
            return done[key]
        task = dict(base, modelo=modelo, objetivo=objetivo, orcamento=orcamento, budget=budget,
                    time_limit=args.time_limit, threads=args.threads)
        row = {**task, **run_isolated(task)}
        with open(args.out, "a", newline="") as f:
            csv.DictWriter(f, fieldnames=FIELDS).writerow(row)
        done[key] = row
        print(time.strftime("%H:%M:%S"), *key, row.get("status"), row.get("valor"), row.get("limitante"),
              row.get("tempo_s"), row.get("verificacao"), flush=True)
        return row

    for n in sorted(args.sizes):
        for regime in REGIMES:
            for seed in SEEDS:
                base = dict(instancia=f"{regime}_{n}_{seed}", regime=regime, n=n, seed=seed)
                execute(base, "EEGP", "colors", "sem", None)
                ref = execute(base, "C", "cost", "sem", None)
                budgets = [("sem", None)]
                if ref.get("valor") not in (None, ""):
                    min_cost = float(ref["valor"])
                    budgets.append(("min", min_cost * (1 + 1e-6)))
                    if n in LOOSE_SIZES and seed == 0:
                        budgets.append(("min+10%", min_cost * 1.1))
                for label, b in budgets:
                    execute(base, "C", "colors", label, b)
                    if n <= MAX_N_AR:
                        for modelo in ("A-aresta", "A-clique", "R-clique"):
                            execute(base, modelo, "colors", label, b)
                    if n <= MAX_N_R_EDGE and label != "min+10%":
                        execute(base, "R-aresta", "colors", label, b)
    print("FIM", flush=True)


if __name__ == "__main__":
    main()
