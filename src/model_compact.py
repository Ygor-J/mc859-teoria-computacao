"""
PLI compacto, sem variáveis por unidade.

Fixado o recurso de cada processo, cada recurso vira um grafo de intervalos, que
é perfeito: o nº mínimo de cores é o pico de demanda simultânea. Basta então

  s[i,j] = 1 se o processo i fica no recurso j
  z[j,k] = 1 se a cor k do recurso j é aberta

  (C1) sum_j s[i,j] = 1                               todo processo i
  (C2) sum_{i em K} d_i s[i,j] <= sum_k z[j,k]        todo clique maximal K, recurso j
"""
from __future__ import annotations

import time

import gurobipy as gp
from gurobipy import GRB

from common import (SolveResult, check_size, color_clusters, maximal_cliques, new_model, optimize,
                    set_objective_and_limits)
from instance import Instance


def solve_compact(
    inst: Instance,
    objective: str = "colors",
    time_limit_s: float = 900,
    mip_gap: float = 1e-4,
    verbose: bool = False,
    budget: float | None = None,
    max_colors: int | None = None,
    threads: int = 0,
    compute_lp: bool = False,
    max_nonzeros: int | None = None,
) -> SolveResult:
    t0 = time.time()
    cliques = maximal_cliques(inst.processes)
    check_size(len(inst.resources) * (sum(len(K) for K in cliques) + len(cliques) * 8), max_nonzeros)

    m = new_model("compacto", time_limit_s, mip_gap, verbose, threads)
    s = {(p.id, r.id): m.addVar(vtype=GRB.BINARY) for p in inst.processes for r in inst.resources}
    weight = {(r.id, k): r.color_weights[k] for r in inst.resources for k in range(r.n_colors)}
    z = {c: m.addVar(vtype=GRB.BINARY) for c in weight}

    for p in inst.processes:  # (C1)
        m.addConstr(gp.quicksum(s[p.id, r.id] for r in inst.resources) == 1)
    for K in cliques:  # (C2)
        for r in inst.resources:
            m.addConstr(gp.quicksum(p.demand * s[p.id, r.id] for p in K)
                        <= gp.quicksum(z[r.id, k] for k in range(r.n_colors)))

    set_objective_and_limits(m, z, weight, objective, budget, max_colors)

    def extract():
        chosen = {p.id: max((r.id for r in inst.resources), key=lambda j: s[p.id, j].X)
                  for p in inst.processes}
        return color_clusters(inst, chosen)

    return optimize(m, inst, extract, time.time() - t0, compute_lp)
