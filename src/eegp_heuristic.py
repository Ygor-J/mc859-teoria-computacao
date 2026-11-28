"""
Adaptação da heurística EEGP (Energy Efficient Graph Pre-coloring) de
Ghribi & Zeghlache (2014), ao nível de processo em vez de RRU individual
(no artigo original a decisão é por VM — aqui "processo" é o equivalente).

Para cada processo (em ordem de chegada/início), o algoritmo:
  1. Pra cada recurso com vagas livres suficientes, calcula o CUSTO MARGINAL
     de usá-lo: reaproveita vagas já ativas primeiro (custo marginal zero —
     a cor já está "paga"), e só conta o custo das vagas novas que precisar
     abrir pra completar a demanda do processo.
  2. Escolhe o recurso de menor custo marginal entre os que servem.
  3. Aloca as `demand` unidades do processo nesse recurso.

Isso segue o objetivo B do PLI, que agora é weighted/minimum sum coloring
(soma dos pesos das CORES usadas, uma vez cada — não mais custo por recurso
inteiro). A heurística precisa perseguir o mesmo critério pra uma
comparação justa com o PLI.

Isso é fiel ao algoritmo 1 do artigo (Find-Color-Cluster + coloração), só
que a decisão de cluster é tomada uma vez por processo (porque a restrição
de agrupamento já impede dividir as unidades entre clusters) e o critério
de escolha agora é por custo marginal de cor, não por peso de recurso.
"""
from __future__ import annotations

import time
from dataclasses import dataclass

from instance import Instance


@dataclass
class EEGPResult:
    feasible: bool
    n_active_colors: int | None
    cost: float | None
    n_active_resources: int | None
    runtime_s: float
    assignment: dict[str, tuple[str, int]] | None  # unit_id -> (resource_id, color_index)


def solve_eegp(inst: Instance) -> EEGPResult:
    t0 = time.time()

    # unidade (recurso, índice de cor) -> processos que já a ocupam (pra checar sobreposição)
    color_bookings: dict[tuple[str, int], list] = {
        (r.id, k): [] for r in inst.resources for k in range(r.n_colors)
    }
    used_colors: set[tuple[str, int]] = set()  # cores já "pagas" (ativadas por alguém)

    order = sorted(inst.processes, key=lambda p: (p.start, p.end))
    used_resources: set[str] = set()
    assignment: dict[str, tuple[str, int]] = {}

    for p in order:
        best = None  # (marginal_cost, resource, chosen_colors)
        for r in inst.resources:
            free = [
                k
                for k in range(r.n_colors)
                if not any(other.overlaps(p) for other in color_bookings[(r.id, k)])
            ]
            if len(free) < p.demand:
                continue

            # reaproveita cores já ativas primeiro (custo marginal zero)
            free_active = [k for k in free if (r.id, k) in used_colors]
            free_new = sorted(
                (k for k in free if (r.id, k) not in used_colors),
                key=lambda k: r.color_weights[k],
            )
            chosen = free_active[: p.demand]
            if len(chosen) < p.demand:
                chosen += free_new[: p.demand - len(chosen)]

            marginal_cost = sum(r.color_weights[k] for k in chosen if (r.id, k) not in used_colors)

            if best is None or marginal_cost < best[0]:
                best = (marginal_cost, r, chosen)

        if best is None:
            return EEGPResult(False, None, None, None, time.time() - t0, None)

        _, chosen_resource, chosen_colors = best
        used_resources.add(chosen_resource.id)
        for idx, color_idx in enumerate(chosen_colors):
            color_bookings[(chosen_resource.id, color_idx)].append(p)
            used_colors.add((chosen_resource.id, color_idx))
            assignment[f"{p.id}_u{idx}"] = (chosen_resource.id, color_idx)

    n_active_colors = sum(1 for bookings in color_bookings.values() if bookings)
    n_active_resources = len(used_resources)
    weight_by_color = {(r.id, k): r.color_weights[k] for r in inst.resources for k in range(r.n_colors)}
    cost = sum(weight_by_color[c] for c in used_colors)

    return EEGPResult(
        feasible=True,
        n_active_colors=n_active_colors,
        cost=cost,
        n_active_resources=n_active_resources,
        runtime_s=time.time() - t0,
        assignment=assignment,
    )
