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
  (6) y[j] >= s[i,j]                              para todo i,j  (cluster j ativo se algum processo o usa)

Objetivos:
  (A) min sum_c z[c]                       -- nº total de unidades (cores) usadas
  (B) min sum_c weight_c * z[c]             -- weighted/minimum sum coloring:
      soma dos pesos das CORES (não dos recursos) efetivamente usadas. Essa é
      a reformulação que reconecta o Objetivo B com a literatura de coloração
      ponderada (Guan & Zhu, 1997) em vez de ser só um custo por recurso.
"""
from __future__ import annotations

import time
from dataclasses import dataclass

import gurobipy as gp
from gurobipy import GRB

from instance import Instance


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


def _units(inst: Instance):
    """Expande cada processo em suas unidades (RRUs). Retorna lista de
    (unit_id, process)."""
    units = []
    for p in inst.processes:
        for k in range(p.demand):
            units.append((f"{p.id}_u{k}", p))
    return units


def _colors(inst: Instance):
    """Expande cada recurso em suas cores (VRUs). Retorna lista de
    (color_id, resource, color_index)."""
    colors = []
    for r in inst.resources:
        for k in range(r.n_colors):
            colors.append((f"{r.id}_c{k}", r, k))
    return colors


def solve_pli(
    inst: Instance,
    objective: str = "colors",  # "colors" (A) ou "cost" (B)
    time_limit_s: float = 900,
    mip_gap: float = 1e-4,
    verbose: bool = False,
    fixed_assignment: dict[str, tuple[str, int]] | None = None,
    frozen_processes: set[str] | None = None,
) -> SolveResult:
    assert objective in ("colors", "cost")
    frozen_processes = frozen_processes or set()
    fixed_assignment = fixed_assignment or {}

    units = _units(inst)  # (unit_id, process)
    colors = _colors(inst)  # (color_id, resource, color_index)

    m = gp.Model(f"pli_{objective}")
    m.Params.OutputFlag = 1 if verbose else 0
    m.Params.TimeLimit = time_limit_s
    m.Params.MIPGap = mip_gap

    x = {
        (uid, cid): m.addVar(vtype=GRB.BINARY, name=f"x_{uid}_{cid}")
        for uid, _ in units
        for cid, _, _ in colors
    }
    z = {cid: m.addVar(vtype=GRB.BINARY, name=f"z_{cid}") for cid, _, _ in colors}
    s = {
        (p.id, r.id): m.addVar(vtype=GRB.BINARY, name=f"s_{p.id}_{r.id}")
        for p in inst.processes
        for r in inst.resources
    }
    y = {r.id: m.addVar(vtype=GRB.BINARY, name=f"y_{r.id}") for r in inst.resources}

    # (1) cada unidade recebe exatamente uma cor
    for uid, _ in units:
        m.addConstr(gp.quicksum(x[uid, cid] for cid, _, _ in colors) == 1, name=f"assign_{uid}")

    # (2) unidades de processos com intervalo sobreposto não compartilham cor
    for i, (uid, pu) in enumerate(units):
        for vid, pv in units[i + 1 :]:
            if pu.overlaps(pv):
                for cid, _, _ in colors:
                    m.addConstr(x[uid, cid] + x[vid, cid] <= 1, name=f"conflict_{uid}_{vid}_{cid}")

    # (3) ativação da cor
    for uid, _ in units:
        for cid, _, _ in colors:
            m.addConstr(x[uid, cid] <= z[cid], name=f"act_{uid}_{cid}")

    # (4) cada processo escolhe exatamente um cluster/recurso
    for p in inst.processes:
        m.addConstr(gp.quicksum(s[p.id, r.id] for r in inst.resources) == 1, name=f"cluster_{p.id}")

    # (5) agrupamento: unidade só usa cor do cluster escolhido pelo seu processo
    for uid, p in units:
        for cid, r, _ in colors:
            m.addConstr(x[uid, cid] <= s[p.id, r.id], name=f"group_{uid}_{cid}")

    # (6) ativação do recurso/cluster
    for p in inst.processes:
        for r in inst.resources:
            m.addConstr(y[r.id] >= s[p.id, r.id], name=f"res_active_{p.id}_{r.id}")

    # processos congelados (variante dinâmica): força o cluster já decidido
    for pid, (rid, _) in fixed_assignment.items():
        if pid in frozen_processes:
            m.addConstr(s[pid, rid] == 1, name=f"frozen_{pid}")

    if objective == "colors":
        m.setObjective(gp.quicksum(z.values()), GRB.MINIMIZE)
    else:
        # weighted/minimum sum coloring: soma dos pesos das cores usadas,
        # cada cor contando uma vez (via z[c]), não por recurso inteiro.
        m.setObjective(
            gp.quicksum(r.color_weights[k] * z[cid] for cid, r, k in colors), GRB.MINIMIZE
        )

    t0 = time.time()
    m.optimize()
    runtime = time.time() - t0

    status_map = {
        GRB.OPTIMAL: "optimal",
        GRB.TIME_LIMIT: "time_limit",
        GRB.INFEASIBLE: "infeasible",
    }
    status = status_map.get(m.status, f"status_{m.status}")

    if m.SolCount == 0:
        return SolveResult(status, None, None, None, runtime, None, None, None)

    assignment = {}
    for uid, _ in units:
        for cid, r, k in colors:
            if x[uid, cid].X > 0.5:
                assignment[uid] = (r.id, k)
                break

    n_active_colors = sum(1 for cid in z if z[cid].X > 0.5)
    n_active_resources = sum(1 for rid in y if y[rid].X > 0.5)

    return SolveResult(
        status=status,
        objective=m.ObjVal,
        best_bound=m.ObjBound,
        gap=m.MIPGap if m.SolCount > 0 else None,
        runtime_s=runtime,
        assignment=assignment,
        n_active_colors=n_active_colors,
        n_active_resources=n_active_resources,
    )
