"""
PLI de representantes assimétricos (Campêlo et al.), adaptado a cores agrupadas
por recurso e com pesos.

Cada classe de cor é identificada pela sua unidade de início mais cedo (o
representante), em vez de por um rótulo de cor. Isso elimina a simetria entre
cores equivalentes do mesmo recurso.

Variáveis:
  r[u,v,j] = 1 se u representa v no recurso j  (v = u, ou v começa após u terminar)
  s[i,j]   = 1 se o processo i fica no recurso j
  z[j,k]   = 1 se a k-ésima cor (mais barata primeiro) do recurso j é aberta

Restrições:
  (R1) sum_u r[u,v,j] = s[p(v),j]              toda unidade v, recurso j
  (R2) sum_j s[i,j] = 1                        todo processo i
  (R3) sum_{v em K} r[u,v,j] <= r[u,u,j]       todo u, j, K clique dos sucessores de u
       (versão "edge": K são os pares em conflito e os vértices isolados)
  (R4) sum_u r[u,u,j] = sum_k z[j,k]           todo j: nº de classes = nº de cores abertas

(R4) dispensa associar cada classe a uma cor: classes do mesmo recurso são
intercambiáveis, então basta saber quantas cores abrir, e as mais baratas servem.
"""
from __future__ import annotations

import time

import gurobipy as gp
from gurobipy import GRB

from common import (SolveResult, check_size, expand_units, maximal_cliques, new_model, optimize,
                    set_objective_and_limits, sorted_color_indices)
from instance import Instance


def solve_representatives(
    inst: Instance,
    objective: str = "colors",
    time_limit_s: float = 900,
    mip_gap: float = 1e-4,
    verbose: bool = False,
    conflict: str = "clique",
    budget: float | None = None,
    max_colors: int | None = None,
    threads: int = 0,
    compute_lp: bool = False,
    max_nonzeros: int | None = None,
) -> SolveResult:
    assert conflict in ("edge", "clique")
    t0 = time.time()

    units = expand_units(inst)
    units_of = {p.id: [] for p in inst.processes}
    for uid, p in units:
        units_of[p.id].append(uid)
    res_ids = [r.id for r in inst.resources]

    # sucessores de cada processo (começam depois que ele termina) e seus conflitos
    followers = {p.id: [q for q in inst.processes if q.start > p.end] for p in inst.processes}
    groups = {}  # pid -> listas de unidades sucessoras mutuamente em conflito
    for p in inst.processes:
        fol = followers[p.id]
        if conflict == "clique":
            groups[p.id] = [[v for q in K for v in units_of[q.id]] for K in maximal_cliques(fol)]
        else:
            fu = [(v, q) for q in fol for v in units_of[q.id]]
            pairs = [[fu[a][0], fu[b][0]] for a in range(len(fu)) for b in range(a + 1, len(fu))
                     if fu[a][1].overlaps(fu[b][1])]
            paired = {v for pair in pairs for v in pair}
            groups[p.id] = pairs + [[v] for v, _ in fu if v not in paired]

    m_res = len(res_ids)
    nnz = sum(p.demand * (sum(len(g) + 1 for g in groups[p.id])
                          + sum(q.demand for q in followers[p.id]) + 2) for p in inst.processes) * m_res
    check_size(nnz, max_nonzeros)

    m = new_model(f"representantes_{conflict}", time_limit_s, mip_gap, verbose, threads)
    s = {(p.id, j): m.addVar(vtype=GRB.BINARY) for p in inst.processes for j in res_ids}
    weight = {(r.id, k): r.color_weights[k] for r in inst.resources for k in range(r.n_colors)}
    z = {c: m.addVar(vtype=GRB.BINARY) for c in weight}

    r = {}
    represented_by = {uid: [] for uid, _ in units}
    for uid, p in units:
        for v in [uid] + [v for q in followers[p.id] for v in units_of[q.id]]:
            represented_by[v].append(uid)
            for j in res_ids:
                r[uid, v, j] = m.addVar(vtype=GRB.BINARY)

    for v, p in units:  # (R1)
        for j in res_ids:
            m.addConstr(gp.quicksum(r[u, v, j] for u in represented_by[v]) == s[p.id, j])
    for p in inst.processes:  # (R2)
        m.addConstr(gp.quicksum(s[p.id, j] for j in res_ids) == 1)
    for uid, p in units:  # (R3)
        for group in groups[p.id]:
            for j in res_ids:
                m.addConstr(gp.quicksum(r[uid, v, j] for v in group) <= r[uid, uid, j])
    for res in inst.resources:  # (R4)
        m.addConstr(gp.quicksum(r[uid, uid, res.id] for uid, _ in units)
                    == gp.quicksum(z[res.id, k] for k in range(res.n_colors)))

    set_objective_and_limits(m, z, weight, objective, budget, max_colors)

    def extract():
        assignment = {}
        order = {res.id: sorted_color_indices(res) for res in inst.resources}
        rank = {}
        for uid, _ in units:
            for j in res_ids:
                if r[uid, uid, j].X > 0.5:
                    rank[uid] = (j, order[j][sum(1 for rj, _ in rank.values() if rj == j)])
        for v, _ in units:
            u, j = max(((u, j) for u in represented_by[v] for j in res_ids), key=lambda t: r[t[0], v, t[1]].X)
            assignment[v] = rank[u]
        return assignment

    return optimize(m, inst, extract, time.time() - t0, compute_lp)
