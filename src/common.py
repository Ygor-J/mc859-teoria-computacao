"""Partes compartilhadas pelas formulações (atribuição, representantes, compacta)."""
from __future__ import annotations

import time
from dataclasses import dataclass

import gurobipy as gp
from gurobipy import GRB

from instance import Instance, Process, Resource


class ModelTooLarge(Exception):
    """O modelo passaria do limite de não-zeros; nem tentamos construir."""


@dataclass
class SolveResult:
    status: str
    objective: float | None
    best_bound: float | None
    gap: float | None
    runtime_s: float
    # unit_id -> (resource_id, color_index)
    assignment: dict[str, tuple[str, int]] | None
    n_active_colors: int | None
    n_active_resources: int | None
    cost: float | None = None
    lp_bound: float | None = None
    lp_time_s: float | None = None
    build_s: float | None = None
    nodes: float | None = None
    n_vars: int | None = None
    n_constrs: int | None = None
    n_nonzeros: int | None = None


def expand_units(inst: Instance) -> list[tuple[str, Process]]:
    return [(f"{p.id}_u{k}", p) for p in inst.processes for k in range(p.demand)]


def maximal_cliques(processes: list[Process]) -> list[list[Process]]:
    """Cliques maximais do grafo de intervalos (fechados) dos processos.

    Todo clique maximal é o conjunto de ativos no início de algum processo; um
    candidato só é maximal se algum ativo termina antes do próximo início.
    """
    procs = sorted(processes, key=lambda p: p.start)
    starts = sorted({p.start for p in procs})
    cliques = []
    for idx, t in enumerate(starts):
        active = [p for p in procs if p.start <= t <= p.end]
        last = idx + 1 == len(starts)
        if last or any(p.end < starts[idx + 1] for p in active):
            cliques.append(active)
    return cliques


def sorted_color_indices(r: Resource) -> list[int]:
    """Índices das cores do recurso, da mais barata para a mais cara."""
    return sorted(range(r.n_colors), key=lambda k: (r.color_weights[k], k))


def color_clusters(inst: Instance, chosen: dict[str, str]) -> dict[str, tuple[str, int]]:
    """Dado o recurso de cada processo, colore cada recurso com o mínimo de cores.

    Varredura por início reutilizando cores livres: ótima em grafos de intervalo
    (usa exatamente o pico de demanda). As cores abertas são as mais baratas.
    """
    assignment = {}
    for r in inst.resources:
        procs = sorted((p for p in inst.processes if chosen[p.id] == r.id), key=lambda p: (p.start, p.end))
        free_at: list[float] = []  # posição -> fim da última ocupação
        order = sorted_color_indices(r)
        for p in procs:
            available = [c for c, end in enumerate(free_at) if end < p.start]
            while len(available) < p.demand:
                available.append(len(free_at))
                free_at.append(float("-inf"))
            for k, c in enumerate(available[: p.demand]):
                free_at[c] = p.end
                assignment[f"{p.id}_u{k}"] = (r.id, order[c])
    return assignment


def assignment_cost(inst: Instance, assignment) -> float:
    weights = {r.id: r.color_weights for r in inst.resources}
    return sum(weights[rid][k] for rid, k in set(assignment.values()))


def check_size(nonzeros: int, max_nonzeros: int | None):
    if max_nonzeros is not None and nonzeros > max_nonzeros:
        raise ModelTooLarge(f"~{nonzeros} não-zeros > limite {max_nonzeros}")


def set_objective_and_limits(m, z, weight, objective, budget, max_colors):
    """Objetivo e restrições sobre as cores abertas, iguais em todas as formulações.

    z, weight: dicionários com as mesmas chaves (uma por cor).
    """
    n_colors = gp.quicksum(z.values())
    cost = gp.quicksum(weight[c] * z[c] for c in z)
    if objective == "colors":
        m.setObjective(n_colors, GRB.MINIMIZE)
    elif objective == "cost":
        m.setObjective(cost, GRB.MINIMIZE)
    else:
        raise ValueError(objective)
    if budget is not None:
        m.addConstr(cost <= budget, name="budget")
    if max_colors is not None:
        m.addConstr(n_colors <= max_colors, name="max_colors")


def new_model(name, time_limit_s, mip_gap, verbose, threads, seed=1):
    m = gp.Model(name)
    m.Params.OutputFlag = 1 if verbose else 0
    m.Params.TimeLimit = time_limit_s
    m.Params.MIPGap = mip_gap
    m.Params.Threads = threads
    m.Params.Seed = seed
    m.Params.SoftMemLimit = 14  # GB
    return m


STATUS = {GRB.OPTIMAL: "optimal", GRB.TIME_LIMIT: "time_limit", GRB.INFEASIBLE: "infeasible",
          GRB.INF_OR_UNBD: "infeasible", GRB.MEM_LIMIT: "mem_limit"}


def optimize(m, inst, extract, build_s, compute_lp=False, lp_time_limit_s=300.0) -> SolveResult:
    m.update()
    size = dict(n_vars=m.NumVars, n_constrs=m.NumConstrs, n_nonzeros=m.NumNZs)

    lp_bound = lp_time = None
    if compute_lp:
        lp = m.relax()
        lp.Params.TimeLimit = lp_time_limit_s
        lp.optimize()
        lp_time = lp.Runtime
        lp_bound = lp.ObjVal if lp.Status == GRB.OPTIMAL else None
        lp.dispose()

    t0 = time.time()
    m.optimize()
    runtime = time.time() - t0
    status = STATUS.get(m.Status, f"status_{m.Status}")
    extra = dict(lp_bound=lp_bound, lp_time_s=lp_time, build_s=build_s, nodes=m.NodeCount, **size)

    if m.SolCount == 0:
        bound = m.ObjBound if status == "time_limit" and abs(m.ObjBound) < 1e50 else None
        return SolveResult(status, None, bound, None, runtime, None, None, None, **extra)

    assignment = extract()
    return SolveResult(
        status=status,
        objective=m.ObjVal,
        best_bound=m.ObjBound,
        gap=m.MIPGap,
        runtime_s=runtime,
        assignment=assignment,
        n_active_colors=len(set(assignment.values())),
        n_active_resources=len({rid for rid, _ in assignment.values()}),
        cost=assignment_cost(inst, assignment),
        **extra,
    )
