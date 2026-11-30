"""Gera as instâncias dos experimentos finais (viáveis por construção).

Regimes: "folgado" (5 processos por recurso) e "apertado" (8 por recurso).
"""
import os

from instance import generate_planted

OUT_DIR = os.path.join(os.path.dirname(__file__), "..", "instances")
SIZES = [20, 30, 40, 60, 80, 120, 200, 400]
REGIMES = {"folgado": 5, "apertado": 8}
SEEDS = [0, 1]


def main():
    for n in SIZES:
        for regime, per in REGIMES.items():
            for seed in SEEDS:
                name = f"{regime}_{n}_{seed}"
                for attempt in range(50):  # seed seguinte se o sorteio não couber
                    try:
                        inst = generate_planted(name, n, per, demand_range=(3, 5), colors_range=(5, 9),
                                                weights_by_resource=True, seed=seed + 1000 * attempt)
                        break
                    except RuntimeError:
                        continue
                else:
                    raise RuntimeError(name)
                inst.save(os.path.join(OUT_DIR, f"{name}.json"))
                print(f"{name}: tentativa={attempt} recursos={len(inst.resources)} "
                      f"unidades={sum(p.demand for p in inst.processes)} cores={inst.total_colors()}")


if __name__ == "__main__":
    main()
