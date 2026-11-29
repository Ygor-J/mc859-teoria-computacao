"""
Busca exaustiva pra validar o PLI em instâncias bem pequenas.

Em vez de enumerar diretamente qual cor cada unidade usa (explode rápido
demais), exploramos o espaço menor de "qual cluster cada processo
escolhe" (|R|^|P| combinações) e, pra cada combinação, checamos se existe
uma atribuição de cores viável dentro de cada cluster com uma varredura
de linha do tempo (sweep line) -- que é exata para esse subproblema
(dentro de 1 cluster já fixado, é equivalente a escalonamento de
intervalos em `k` máquinas idênticas, resolvido de forma gulosa/ótima por
EDF). Isso mantém a validação corretíssima sem precisar enumerar
atribuição de cor unidade a unidade.
"""
from __future__ import annotations

import itertools
import time
from dataclasses import dataclass

from instance import Instance


@dataclass
class BruteForceResult:
    objective: float | None
    runtime_s: float
    n_combinations_checked: int


def _cluster_feasible(resource, processes) -> bool:
    """Processos (com suas demandas) cabem nas `n_colors` unidades do
    recurso, respeitando sobreposição de intervalo? Checado por sweep line
    sobre os eventos de início/fim, somando demanda."""
    if not processes:
        return True
    events = []
    for p in processes:
        events.append((p.start, 0, p.demand))  # início: prioridade 0 (processa antes)
        events.append((p.end, 1, -p.demand))  # fim: prioridade 1 (processa depois)
    events.sort(key=lambda e: (e[0], e[1]))
    load = 0
    for _, _, delta in events:
        load += delta
        if load > resource.n_colors:
            return False
    return True


def solve_bruteforce(inst: Instance, objective: str = "colors", budget: float | None = None) -> BruteForceResult:
    assert objective in ("colors", "cost")
    t0 = time.time()

    resources = inst.resources
    processes = inst.processes
    best = None
    checked = 0
    cost_cache: dict[tuple, float | None] = {}

    def cluster_cost(r_idx, procs):
        key = (r_idx, tuple(p.id for p in procs))
        if key not in cost_cache:
            cost_cache[key] = _min_weighted_coloring_cost(resources[r_idx], procs)
        return cost_cache[key]

    for combo in itertools.product(range(len(resources)), repeat=len(processes)):
        checked += 1
        by_cluster: dict[int, list] = {}
        for p, r_idx in zip(processes, combo):
            by_cluster.setdefault(r_idx, []).append(p)

        feasible = all(
            _cluster_feasible(resources[r_idx], procs) for r_idx, procs in by_cluster.items()
        )
        if not feasible:
            continue

        # orçamento: pesos são positivos, então para uma alocação fixa a
        # coloração mais barata também usa o mínimo de cores (o pico)
        if budget is not None and sum(cluster_cost(j, ps) for j, ps in by_cluster.items()) > budget + 1e-6:
            continue

        if objective == "colors":
            # soma, por cluster usado, do nº de unidades simultaneamente
            # ocupadas no pico (equivalente ao nº de cores realmente usadas
            # num empacotamento ótimo tipo EDF dentro do cluster)
            value = 0
            for r_idx, procs in by_cluster.items():
                value += _peak_usage(procs)
        else:
            # weighted coloring: dentro de cada cluster já fixado, busca a
            # atribuição de cores (unidade a unidade) de menor custo total
            # (soma dos pesos das cores distintas usadas). Instâncias tiny
            # são pequenas o bastante pra fazer essa busca por força bruta
            # também, sem precisar de atalho combinatório.
            value = 0
            for r_idx, procs in by_cluster.items():
                sub_cost = cluster_cost(r_idx, procs)
                if sub_cost is None:
                    value = None
                    break
                value += sub_cost
            if value is None:
                continue

        if best is None or value < best:
            best = value

    return BruteForceResult(objective=best, runtime_s=time.time() - t0, n_combinations_checked=checked)


def _min_weighted_coloring_cost(resource, processes) -> float | None:
    """Custo mínimo (soma dos pesos das cores distintas usadas) pra colorir
    as unidades desses processos com as cores desse recurso, respeitando
    conflito de sobreposição -- por força bruta, unidade a unidade. Só é
    usado nas instâncias tiny, onde o nº de unidades por cluster é pequeno
    o bastante pra isso ser rápido."""
    units = []
    for p in processes:
        for _ in range(p.demand):
            units.append(p)
    if not units:
        return 0.0

    n_colors = resource.n_colors
    best = None
    for combo in itertools.product(range(n_colors), repeat=len(units)):
        ok = True
        for i in range(len(units)):
            for j in range(i + 1, len(units)):
                if combo[i] == combo[j] and units[i].overlaps(units[j]):
                    ok = False
                    break
            if not ok:
                break
        if not ok:
            continue
        cost = sum(resource.color_weights[c] for c in set(combo))
        if best is None or cost < best:
            best = cost
    return best


def _peak_usage(processes) -> int:
    events = []
    for p in processes:
        events.append((p.start, 0, p.demand))
        events.append((p.end, 1, -p.demand))
    events.sort(key=lambda e: (e[0], e[1]))
    load = 0
    peak = 0
    for _, _, delta in events:
        load += delta
        peak = max(peak, load)
    return peak
