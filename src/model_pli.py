"""
PLI de atribuição, reformulado no espírito de Ghribi & Zeghlache (IEEE
CLOUD, 2014): tempo contínuo (sem discretizar em ciclos), coloração de
grafo de conflito por sobreposição de intervalos, e a restrição de
agrupamento que faltava no modelo antigo (todas as unidades de um
processo caem no mesmo cluster/recurso).

Unidades (RRUs): cada processo i com demanda r_i vira r_i "unidades"
(u_i_0, u_i_1, ...), todas vivendo no mesmo intervalo [start_i, end_i].

Cores (VRUs): cada recurso j com capacidade n_colors oferece cores
(j_0, j_1, ..., j_{n_colors-1}).

Variáveis:
  x[u,c] = 1 se a unidade u usa a cor c
  z[c]   = 1 se a cor c está em uso
  s[i,j] = 1 se o processo i foi alocado ao recurso/cluster j

Restrições:
  (1) sum_c x[u,c] = 1                           para toda unidade u
  (2) x[u,c] + x[v,c] <= 1                        para (u,v) em conflito (intervalos sobrepõem), todo c
  (3) x[u,c] <= z[c]                              para toda u,c
  (4) sum_j s[i,j] = 1                            para todo processo i
  (5) x[u,c] <= s[i,j]                            para u do processo i, c do cluster j

  (2) tem duas versões: "edge" (por par, acima) e "clique" (soma no clique <= z[c]).
  Opcional: sum_c weight_c z[c] <= budget  e  sum_c z[c] <= max_colors.

Objetivos:
  (A) min sum_c z[c]                       -- nº total de unidades (cores) usadas
  (B) min sum_c weight_c * z[c]             -- weighted/minimum sum coloring:
      soma dos pesos das CORES (não dos recursos) efetivamente usadas. Essa é
      a reformulação que reconecta o Objetivo B com a literatura de coloração
      ponderada (Guan & Zhu, 1997) em vez de ser só um custo por recurso.
"""
from __future__ import annotations

import time

import gurobipy as gp
from gurobipy import GRB

from common import (SolveResult, check_size, expand_units, maximal_cliques, new_model, optimize,
                    set_objective_and_limits)
from instance import Instance


def solve_pli(
    inst: Instance,
    objective: str = "colors",  # "colors" (A) ou "cost" (B)
    time_limit_s: float = 900,
    mip_gap: float = 1e-4,
    verbose: bool = False,
    conflict: str = "edge",  # "edge" (modelo original) ou "clique"
    budget: float | None = None,
    max_colors: int | None = None,
    threads: int = 0,
    compute_lp: bool = False,
    max_nonzeros: int | None = None,
) -> SolveResult:
    assert objective in ("colors", "cost")
    assert conflict in ("edge", "clique")
    t0 = time.time()

    units = expand_units(inst)
    colors = [(f"{r.id}_c{k}", r, k) for r in inst.resources for k in range(r.n_colors)]
    units_of = {p.id: [uid for uid, q in units if q is p] for p in inst.processes}

    if conflict == "edge":
        pairs = [(units[a][0], units[b][0]) for a in range(len(units)) for b in range(a + 1, len(units))
                 if units[a][1].overlaps(units[b][1])]
        conflict_nnz = 2 * len(pairs)
    else:
        cliques = [[v for p in K for v in units_of[p.id]] for K in maximal_cliques(inst.processes)]
        conflict_nnz = sum(len(K) + 1 for K in cliques)
    check_size(len(colors) * (conflict_nnz + 5 * len(units)), max_nonzeros)

    m = new_model(f"atribuicao_{conflict}", time_limit_s, mip_gap, verbose, threads)
    x = {(uid, cid): m.addVar(vtype=GRB.BINARY) for uid, _ in units for cid, _, _ in colors}
    z = {cid: m.addVar(vtype=GRB.BINARY) for cid, _, _ in colors}
    s = {(p.id, r.id): m.addVar(vtype=GRB.BINARY) for p in inst.processes for r in inst.resources}

    # (1) cada unidade recebe exatamente uma cor
    for uid, _ in units:
        m.addConstr(gp.quicksum(x[uid, cid] for cid, _, _ in colors) == 1)

    # (2) unidades em conflito não compartilham cor
    if conflict == "edge":
        for uid, vid in pairs:
            for cid, _, _ in colors:
                m.addConstr(x[uid, cid] + x[vid, cid] <= 1)
    else:
        for K in cliques:
            for cid, _, _ in colors:
                m.addConstr(gp.quicksum(x[v, cid] for v in K) <= z[cid])

    # (3) ativação da cor
    for uid, _ in units:
        for cid, _, _ in colors:
            m.addConstr(x[uid, cid] <= z[cid])

    # (4) cada processo escolhe exatamente um recurso
    for p in inst.processes:
        m.addConstr(gp.quicksum(s[p.id, r.id] for r in inst.resources) == 1)

    # (5) agrupamento: unidade só usa cor do recurso escolhido pelo seu processo
    for uid, p in units:
        for cid, r, _ in colors:
            m.addConstr(x[uid, cid] <= s[p.id, r.id])

    weight = {cid: r.color_weights[k] for cid, r, k in colors}
    set_objective_and_limits(m, z, weight, objective, budget, max_colors)

    def extract():
        assignment = {}
        for uid, _ in units:
            cid, r, k = max(colors, key=lambda c: x[uid, c[0]].X)
            assignment[uid] = (r.id, k)
        return assignment

    return optimize(m, inst, extract, time.time() - t0, compute_lp)
