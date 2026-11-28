"""Confere que o PLI acerta o ótimo nas instâncias tiny_*, comparando com
busca exaustiva (sobre atribuição de cluster por processo). Roda pros dois
objetivos (colors e cost).
"""
import glob
import os

from instance import Instance
from model_pli import solve_pli
from bruteforce import solve_bruteforce

INST_DIR = os.path.join(os.path.dirname(__file__), "..", "instances")


def main():
    paths = sorted(glob.glob(os.path.join(INST_DIR, "tiny_*.json")))
    all_ok = True

    for path in paths:
        inst = Instance.load(path)
        for objective in ("colors", "cost"):
            bf = solve_bruteforce(inst, objective=objective)
            pli = solve_pli(inst, objective=objective, time_limit_s=60)

            if bf.objective is None or pli.objective is None:
                ok = bf.objective is None and pli.objective is None
                status = "ambos inviáveis (OK)" if ok else "DIVERGIU (um viável, outro não)"
                all_ok = all_ok and ok
                print(f"{inst.name:12s} obj={objective:7s} -> {status}")
                continue

            ok = abs(bf.objective - pli.objective) < 1e-6
            all_ok = all_ok and ok
            status = "OK" if ok else "DIVERGIU"
            print(
                f"{inst.name:12s} obj={objective:7s} "
                f"bruteforce={bf.objective:>6} ({bf.n_combinations_checked} combinações, {bf.runtime_s:.3f}s)  "
                f"PLI={pli.objective:>6} ({pli.runtime_s:.3f}s)  -> {status}"
            )

    print()
    print("TODAS AS INSTÂNCIAS tiny_* BATERAM COM O PLI" if all_ok else "DIVERGÊNCIA ENCONTRADA -- revisar modelo")


if __name__ == "__main__":
    main()
