"""Verificador independente de soluções: não usa o Gurobi nem o código dos modelos."""
from __future__ import annotations

from instance import Instance

TOL = 1e-6


def verify(inst: Instance, result, objective="colors", budget=None, max_colors=None) -> list[str]:
    """Lista de violações (vazia = solução correta)."""
    errors = []
    a = result.assignment
    if a is None:
        return ["sem solução"]

    expected = {f"{p.id}_u{k}": p for p in inst.processes for k in range(p.demand)}
    if set(a) != set(expected):
        return ["conjunto de unidades diferente do esperado"]

    resources = {r.id: r for r in inst.resources}
    cluster_of, occupants = {}, {}
    for uid, (rid, k) in a.items():
        p = expected[uid]
        if rid not in resources or not 0 <= k < resources[rid].n_colors:
            errors.append(f"{uid}: cor inexistente ({rid},{k})")
            continue
        if cluster_of.setdefault(p.id, rid) != rid:
            errors.append(f"{p.id}: unidades em recursos diferentes")
        for q in occupants.setdefault((rid, k), []):
            if p.start <= q.end and q.start <= p.end:
                errors.append(f"conflito {p.id}/{q.id} na cor ({rid},{k})")
        occupants[rid, k].append(p)
    if errors:
        return errors

    n = len(occupants)
    cost = sum(resources[rid].color_weights[k] for rid, k in occupants)
    if budget is not None and cost > budget + TOL * max(1, budget):
        errors.append(f"custo {cost} > orçamento {budget}")
    if max_colors is not None and n > max_colors:
        errors.append(f"{n} cores > limite {max_colors}")
    value = n if objective == "colors" else cost
    # a solução extraída nunca pode ser pior que o valor do modelo; se o ótimo foi
    # provado, também não pode ser melhor (além do gap relativo do solver)
    slack = 1e-4 * max(1, abs(value)) + TOL
    if value > result.objective + slack:
        errors.append(f"valor {value} pior que o do modelo {result.objective}")
    if result.status == "optimal" and value < result.objective - slack:
        errors.append(f"valor {value} melhor que o ótimo declarado {result.objective}")
    return errors
