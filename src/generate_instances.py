"""Gera o conjunto de instâncias usado nos experimentos do checkpoint.

Tamanhos calibrados pra caber na licença size-limited do Gurobi
(~2000 variáveis/restrições): o PLI novo tem variáveis x[u,c] (unidades x
cores), que cresce rápido -- por isso as instâncias "grandes" aqui são bem
menores que no modelo antigo discretizado em ciclos.

- tiny_*: pra validar o PLI contra força bruta.
- small_*/medium_*: pra comparar PLI exato vs EEGP.
- dyn_*: com release times espalhados, pra uma eventual variante dinâmica.
"""
import os

from instance import generate_instance
from model_pli import solve_pli

OUT_DIR = os.path.join(os.path.dirname(__file__), "..", "instances")


def _is_feasible(inst) -> bool:
    result = solve_pli(inst, objective="colors", time_limit_s=30)
    return result.assignment is not None


def generate_feasible(spec: dict, max_tries: int = 20):
    base_seed = spec["seed"]
    for attempt in range(max_tries):
        trial = dict(spec)
        trial["seed"] = base_seed + attempt * 997
        inst = generate_instance(**trial)
        if _is_feasible(inst):
            inst.name = spec["name"]
            return inst
    raise RuntimeError(f"não consegui gerar instância viável para {spec['name']}")


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    specs = []

    # --- validação por força bruta (tiny): poucos processos, poucos clusters ---
    for seed in range(3):
        specs.append(
            dict(
                name=f"tiny_{seed}",
                n_processes=4,
                n_resources=2,
                horizon=10.0,
                duration_range=(2.0, 4.0),
                demand_range=(1, 2),
                colors_range=(2, 3),
                weight_range=(1.0, 4.0),
                seed=seed,
            )
        )

    # --- small: comparação PLI vs EEGP ---
    for seed in range(3):
        specs.append(
            dict(
                name=f"small_{seed}",
                n_processes=10,
                n_resources=3,
                horizon=15.0,
                duration_range=(2.0, 5.0),
                demand_range=(1, 2),
                colors_range=(2, 4),
                weight_range=(1.0, 5.0),
                seed=seed,
            )
        )

    # --- medium: um pouco maior, pra ver tempo/gap crescer ---
    for seed in range(2):
        specs.append(
            dict(
                name=f"medium_{seed}",
                n_processes=13,
                n_resources=3,
                horizon=18.0,
                duration_range=(2.0, 5.0),
                demand_range=(1, 2),
                colors_range=(3, 4),
                weight_range=(1.0, 5.0),
                seed=seed,
            )
        )

    # --- large: no limite do que a licença size-limited do Gurobi aguenta ---
    for seed in range(2):
        specs.append(
            dict(
                name=f"large_{seed}",
                n_processes=14,
                n_resources=3,
                horizon=20.0,
                duration_range=(2.0, 4.0),
                demand_range=(1, 2),
                colors_range=(2, 4),
                weight_range=(1.0, 5.0),
                seed=seed,
            )
        )

    # --- dinâmicas: mesmas instâncias small, mas com release_i (pra uso futuro) ---
    for seed in range(2):
        specs.append(
            dict(
                name=f"dyn_small_{seed}",
                n_processes=10,
                n_resources=3,
                horizon=15.0,
                duration_range=(2.0, 5.0),
                demand_range=(1, 2),
                colors_range=(2, 4),
                weight_range=(1.0, 5.0),
                dynamic_releases=True,
                seed=seed,
            )
        )

    for spec in specs:
        inst = generate_feasible(spec)
        path = os.path.join(OUT_DIR, f"{spec['name']}.json")
        inst.save(path)
        n_units = sum(p.demand for p in inst.processes)
        n_colors = inst.total_colors()
        print(f"gerada: {path}  (unidades={n_units}, cores={n_colors}, x-vars~{n_units*n_colors})")


if __name__ == "__main__":
    main()
