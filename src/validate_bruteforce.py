"""Confere atribuição (A), representantes (R) e compacto (C) contra força bruta.

Usa as tiny_* e instâncias aleatórias pequenas, para os dois objetivos, com e sem
orçamento. Toda solução também passa pelo verificador independente (verify.py).
"""
import glob
import os

from bruteforce import solve_bruteforce
from instance import Instance, generate_instance
from model_compact import solve_compact
from model_pli import solve_pli
from model_representatives import solve_representatives
from verify import verify

INST_DIR = os.path.join(os.path.dirname(__file__), "..", "instances")

MODELS = {
    "A-aresta": lambda i, **k: solve_pli(i, conflict="edge", **k),
    "A-clique": lambda i, **k: solve_pli(i, conflict="clique", **k),
    "R-aresta": lambda i, **k: solve_representatives(i, conflict="edge", **k),
    "R-clique": lambda i, **k: solve_representatives(i, conflict="clique", **k),
    "C": solve_compact,
}


def main(n_random: int = 25):
    insts = [Instance.load(p) for p in sorted(glob.glob(os.path.join(INST_DIR, "tiny_*.json")))]
    insts += [generate_instance(f"rand_{s}", 5, 3, horizon=9.0, demand_range=(1, 2), colors_range=(2, 3), seed=s)
              for s in range(n_random)]
    checks = failures = infeasible = 0
    for inst in insts:
        min_cost = solve_bruteforce(inst, "cost").objective
        cases = [("colors", None), ("cost", None)]
        if min_cost is not None:
            # orçamento no limite, folgado e impossível
            cases += [("colors", min_cost), ("colors", 1.1 * min_cost), ("colors", 0.95 * min_cost)]
        for objective, budget in cases:
            expected = solve_bruteforce(inst, objective, budget).objective
            infeasible += expected is None
            for name, solve in MODELS.items():
                # folga numérica no orçamento igual para todos (soma de floats)
                b = None if budget is None else budget + 1e-6
                res = solve(inst, objective=objective, budget=b, time_limit_s=60)
                checks += 1
                if expected is None:
                    ok = res.status == "infeasible"
                    why = res.status
                else:
                    errors = verify(inst, res, objective, b) if res.assignment else [res.status]
                    ok = not errors and abs(res.objective - expected) < 1e-3
                    why = errors or f"{res.objective} != {expected}"
                if not ok:
                    failures += 1
                    print(f"DIVERGIU {inst.name} {objective} budget={budget} {name}: {why}")
    print(f"{len(insts)} instâncias, {checks} verificações, {failures} divergências "
          f"({infeasible} casos inviáveis incluídos)")
    return failures


if __name__ == "__main__":
    raise SystemExit(1 if main() else 0)
