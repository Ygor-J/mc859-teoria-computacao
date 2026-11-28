"""Roda os experimentos computacionais do checkpoint:
  - PLI exato (objetivo A = cores, objetivo B = custo) em small/medium
  - EEGP (heurística adaptada do artigo) nas mesmas instâncias, pra comparar

Salva um CSV consolidado em ../results/resultados.csv.

Uso:
  python3 run_experiments.py --time-limit 900   # 15 min, "oficial"
  python3 run_experiments.py --time-limit 60     # rodada rápida de teste
"""
import argparse
import csv
import glob
import os

from instance import Instance
from model_pli import solve_pli
from eegp_heuristic import solve_eegp

INST_DIR = os.path.join(os.path.dirname(__file__), "..", "instances")
RESULTS_DIR = os.path.join(os.path.dirname(__file__), "..", "results")


def run_static_experiments(time_limit: float, rows: list):
    paths = sorted(
        glob.glob(os.path.join(INST_DIR, "small_*.json"))
        + glob.glob(os.path.join(INST_DIR, "medium_*.json"))
        + glob.glob(os.path.join(INST_DIR, "large_*.json"))
    )
    for path in paths:
        inst = Instance.load(path)
        eegp = solve_eegp(inst)

        for objective in ("colors", "cost"):
            pli = solve_pli(inst, objective=objective, time_limit_s=time_limit)

            eegp_value = (
                eegp.n_active_colors if objective == "colors" else eegp.cost
            ) if eegp.feasible else None

            rows.append(
                {
                    "instancia": inst.name,
                    "n_processos": len(inst.processes),
                    "n_unidades": sum(p.demand for p in inst.processes),
                    "n_cores": inst.total_colors(),
                    "objetivo": objective,
                    "pli_status": pli.status,
                    "pli_valor": pli.objective,
                    "pli_bound": pli.best_bound,
                    "pli_gap": pli.gap,
                    "pli_tempo_s": round(pli.runtime_s, 3),
                    "eegp_viavel": eegp.feasible,
                    "eegp_valor": eegp_value,
                    "eegp_tempo_s": round(eegp.runtime_s, 5),
                }
            )
            print(
                f"[{objective}] {inst.name}: PLI={pli.objective} "
                f"(gap={pli.gap}, {pli.runtime_s:.1f}s)  EEGP={eegp_value} ({eegp.runtime_s*1000:.2f}ms)"
            )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--time-limit", type=float, default=900, help="time limit (s) por resolve do PLI")
    args = parser.parse_args()

    os.makedirs(RESULTS_DIR, exist_ok=True)
    rows: list[dict] = []

    run_static_experiments(args.time_limit, rows)

    out_path = os.path.join(RESULTS_DIR, "resultados.csv")
    fieldnames = sorted({k for row in rows for k in row.keys()})
    with open(out_path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    print(f"\nresultados salvos em {out_path}")


if __name__ == "__main__":
    main()
