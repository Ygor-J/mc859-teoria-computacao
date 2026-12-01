"""Versão dinâmica simples: cada processo recebe um servidor quando é conhecido, sem mudar depois.

Ao chegar, o processo informa intervalo e demanda. Só o servidor é irrevogável: a vaga exata
é definida no fim, pois em um servidor o nº mínimo de vagas é o pico de demanda (grafo de
intervalos). Se nenhum servidor comporta o processo, ele é recusado.

Cenários (ordem de chegada):
  inicio        o processo é conhecido no instante em que começa
  antecedencia  é conhecido com antecedência sorteada em [0, MAX_LEAD] (várias amostras)

  python online.py    # grava results/online.csv
"""
import csv
import os
import random
import statistics
import time
from types import SimpleNamespace

from common import assignment_cost, color_clusters, sorted_color_indices
from instance import Instance
from verify import verify

HERE = os.path.dirname(os.path.abspath(__file__))
INST_DIR = os.path.join(HERE, "..", "instances")
EXPERIMENTS = os.path.join(HERE, "..", "results", "experimentos.csv")
OUT = os.path.join(HERE, "..", "results", "online.csv")

MAX_LEAD = 20.0  # horizonte das instâncias: 40
SAMPLES = 10


def peak_with(hosted, p):
    """Pico de demanda do servidor durante p, com p incluído."""
    touching = [q for q in hosted if q.overlaps(p)]
    times = [p.start] + [q.start for q in touching if q.start >= p.start]
    return p.demand + max(sum(q.demand for q in touching if q.start <= t <= q.end) for t in times)


# cada regra devolve uma chave; escolhe-se o menor valor (empate: primeiro servidor)
def first_fit(j, new, cost, free):
    return 0


def fewest_new(j, new, cost, free):
    return new


def cheapest(j, new, cost, free):
    return cost


def best_fit(j, new, cost, free):
    return free


RULES = {"primeiro": first_fit, "menos vagas": fewest_new, "menor custo": cheapest, "mais cheio": best_fit}


def run_online(inst, order, rule):
    """Devolve (servidor escolhido por processo aceito, processos recusados)."""
    weights = {r.id: [r.color_weights[k] for k in sorted_color_indices(r)] for r in inst.resources}
    hosted = {r.id: [] for r in inst.resources}
    opened = {r.id: 0 for r in inst.resources}  # vagas já abertas (pico até agora)
    chosen, rejected = {}, []
    for p in order:
        best = None
        for j, r in enumerate(inst.resources):
            peak = peak_with(hosted[r.id], p)
            if peak > r.n_colors:
                continue
            new = max(0, peak - opened[r.id])
            cost = sum(weights[r.id][opened[r.id]:opened[r.id] + new])
            key = rule(j, new, cost, r.n_colors - peak)
            if best is None or key < best[0]:
                best = (key, r.id, opened[r.id] + new)
        if best is None:
            rejected.append(p)
            continue
        _, rid, opened_now = best
        hosted[rid].append(p)
        opened[rid] = opened_now
        chosen[p.id] = rid
    return chosen, rejected


def evaluate(inst, chosen, rejected):
    out = {p.id for p in rejected}
    accepted = Instance(inst.name, [p for p in inst.processes if p.id not in out], inst.resources)
    assignment = color_clusters(accepted, chosen)
    n = len(set(assignment.values()))
    fake = SimpleNamespace(assignment=assignment, objective=n, status="heuristica")
    errors = verify(accepted, fake)
    assert not errors, (inst.name, errors)
    return n, assignment_cost(accepted, assignment)


def arrival_orders(inst):
    yield "inicio", 0, sorted(inst.processes, key=lambda p: (p.start, p.end))
    for k in range(SAMPLES):
        rng = random.Random(f"{inst.name}/{k}")
        known = {p.id: p.start - rng.uniform(0, MAX_LEAD) for p in inst.processes}
        yield "antecedencia", k, sorted(inst.processes, key=lambda p: known[p.id])


def main():
    with open(EXPERIMENTS) as f:
        exp = list(csv.DictReader(f))
    best = {r["instancia"]: r for r in exp if r["modelo"] == "C" and r["objetivo"] == "colors" and r["orcamento"] == "sem"}
    eegp = {r["instancia"]: r for r in exp if r["modelo"] == "EEGP"}
    rows = []
    for name in sorted(best):
        inst = Instance.load(os.path.join(INST_DIR, name + ".json"))
        units = sum(p.demand for p in inst.processes)
        opt = round(float(best[name]["valor"]))
        for scenario, sample, order in arrival_orders(inst):
            for rule_name, rule in RULES.items():
                t0 = time.perf_counter()
                chosen, rejected = run_online(inst, order, rule)
                elapsed = time.perf_counter() - t0
                n, cost = evaluate(inst, chosen, rejected)
                if not rejected:
                    assert n >= opt, (name, n, opt)
                if scenario == "inicio" and rule_name == "menor custo":  # é a EEGP, que desiste ao recusar
                    e = eegp[name]
                    assert bool(rejected) == (e["status"] == "sem_solucao"), name
                    assert rejected or (n == int(e["valor"]) and abs(cost - float(e["custo"])) < 1e-6), name
                rows.append(dict(instancia=name, regime=best[name]["regime"], n=len(inst.processes), cenario=scenario,
                                 amostra=sample, regra=rule_name, recusados=len(rejected),
                                 unidades_recusadas=sum(p.demand for p in rejected), unidades=units, cores=n,
                                 custo=round(cost, 4), otimo_offline=opt, tempo_s=round(elapsed, 5)))
    with open(OUT, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} execuções, todas verificadas; 'menor custo' na ordem de início = EEGP")
    for scenario in ("inicio", "antecedencia"):
        for regime in ("folgado", "apertado"):
            for rule_name in RULES:
                rs = [r for r in rows if (r["cenario"], r["regime"], r["regra"]) == (scenario, regime, rule_name)]
                full = [100 * (r["cores"] / r["otimo_offline"] - 1) for r in rs if not r["recusados"]]
                rej = 100 * sum(r["recusados"] for r in rs) / sum(r["n"] for r in rs)
                print(f"{scenario:13s}{regime:9s}{rule_name:12s} sem recusa {len(full):3d}/{len(rs)}  recusados {rej:5.2f}%"
                      f"  cores acima do ótimo: mediana {statistics.median(full) if full else float('nan'):5.1f}%")
    print("maior tempo:", max(r["tempo_s"] for r in rows))


if __name__ == "__main__":
    main()
