"""
Reformulação do problema, agora espelhando a estrutura de Ghribi & Zeghlache
(IEEE CLOUD, 2014) em vez de só generalizar De (2022):

- Tempo é CONTÍNUO: cada processo tem um intervalo [start, end] (não um
  conjunto de ciclos discretos). Conflito = dois processos com intervalos
  que se sobrepõem.
- Cada processo pede `demand` unidades de recurso (RRUs no artigo) — isso
  é a "capacidade múltipla" via o lado da demanda, não da oferta.
- Cada recurso (cluster/servidor) oferece um conjunto de cores (`color_weights`,
  uma por vaga individual), cada uma com seu próprio custo -- não é mais um
  custo único por recurso inteiro. Isso reconecta o Objetivo B com
  "weighted/minimum sum coloring" (coloração ponderada): minimizar a soma
  dos pesos das cores efetivamente usadas, uma generalização conhecida da
  coloração clássica (ver Guan & Zhu, 1997, NP-difícil até em árvores).
  Quanto menor o peso de uma cor, mais barato é usá-la.
- A peça que faltava no modelo antigo: todas as unidades de um mesmo
  processo têm que cair no MESMO recurso/cluster — é essa restrição que
  distingue o problema de uma simples coloração de grafo de intervalo
  (que é polinomial) e o deixa genuinamente difícil.
"""
from __future__ import annotations

import json
import random
from dataclasses import dataclass, asdict, field


@dataclass
class Process:
    id: str
    start: float
    end: float
    demand: int = 1  # nº de unidades de recurso que o processo precisa (todas no mesmo cluster)
    release: float = 0.0  # instante em que o processo passa a ser conhecido (variante dinâmica)

    def overlaps(self, other: "Process") -> bool:
        return self.start <= other.end and other.start <= self.end


@dataclass
class Resource:
    id: str
    color_weights: list[float] = field(default_factory=lambda: [1.0])  # custo de cada vaga individual

    @property
    def n_colors(self) -> int:
        return len(self.color_weights)


@dataclass
class Instance:
    name: str
    processes: list[Process]
    resources: list[Resource]

    def to_json(self) -> dict:
        return {
            "name": self.name,
            "processes": [asdict(p) for p in self.processes],
            "resources": [asdict(r) for r in self.resources],
        }

    def save(self, path: str):
        with open(path, "w") as f:
            json.dump(self.to_json(), f, indent=2)

    @staticmethod
    def load(path: str) -> "Instance":
        with open(path) as f:
            data = json.load(f)
        return Instance(
            name=data["name"],
            processes=[Process(**p) for p in data["processes"]],
            resources=[Resource(**r) for r in data["resources"]],
        )

    def total_colors(self) -> int:
        return sum(r.n_colors for r in self.resources)


def generate_instance(
    name: str,
    n_processes: int,
    n_resources: int,
    horizon: float = 20.0,
    duration_range: tuple[float, float] = (2.0, 5.0),
    demand_range: tuple[int, int] = (1, 2),
    colors_range: tuple[int, int] = (2, 4),
    weight_range: tuple[float, float] = (1.0, 5.0),
    dynamic_releases: bool = False,
    seed: int = 0,
) -> Instance:
    """Gera uma instância aleatória, reprodutível (seed).

    horizon: tamanho do intervalo de tempo onde os processos são sorteados
        (em unidades contínuas, não ciclos).
    duration_range: faixa de duração de cada processo.
    demand_range: faixa de unidades de recurso que cada processo pede.
    colors_range: faixa de capacidade (nº de unidades/cores) de cada recurso.
    weight_range: faixa de custo de CADA COR individual (quanto maior, mais cara).
    dynamic_releases: se True, sorteia um release_i <= start aleatório por
        processo, pra simular chegada incremental de informação.
    """
    rng = random.Random(seed)

    resources = []
    for j in range(n_resources):
        n_colors = rng.randint(*colors_range)
        color_weights = [round(rng.uniform(*weight_range), 2) for _ in range(n_colors)]
        resources.append(Resource(id=f"r{j}", color_weights=color_weights))

    processes = []
    for i in range(n_processes):
        duration = rng.uniform(*duration_range)
        start = rng.uniform(0, max(0.01, horizon - duration))
        end = start + duration
        demand = rng.randint(*demand_range)
        release = rng.uniform(0, start) if dynamic_releases else 0.0
        processes.append(
            Process(id=f"p{i}", start=round(start, 2), end=round(end, 2), demand=demand, release=round(release, 2))
        )

    return Instance(name=name, processes=processes, resources=resources)


def generate_planted(
    name: str,
    n_processes: int,
    per_resource: float,
    horizon: float = 40.0,
    duration_range: tuple[float, float] = (2.0, 8.0),
    demand_range: tuple[int, int] = (1, 5),
    colors_range: tuple[int, int] = (5, 8),
    weight_range: tuple[float, float] = (1.0, 5.0),
    seed: int = 0,
    max_tries: int = 2000,
    weights_by_resource: bool = False,
) -> Instance:
    """Instância viável por construção: cada processo é sorteado dentro de um
    recurso onde cabe, então existe ao menos uma solução (não guardada).

    per_resource: processos por recurso; quanto maior, menos folga.
    weights_by_resource: sorteia um peso por recurso (como o PPW por servidor de
        Ghribi & Zeghlache) e varia cada cor em até 10%; senão, cores independentes.
    """
    rng = random.Random(seed)
    n_resources = max(2, round(n_processes / per_resource))
    resources = []
    for j in range(n_resources):
        n_colors = rng.randint(*colors_range)
        if weights_by_resource:
            base = rng.uniform(*weight_range)
            weights = [round(base * rng.uniform(0.9, 1.1), 2) for _ in range(n_colors)]
        else:
            weights = [round(rng.uniform(*weight_range), 2) for _ in range(n_colors)]
        resources.append(Resource(f"r{j}", weights))
    hosted: list[list[Process]] = [[] for _ in resources]
    processes: list[Process] = []
    for i in range(n_processes):
        for _ in range(max_tries):
            j = rng.randrange(n_resources)
            duration = rng.uniform(*duration_range)
            start = rng.uniform(0, horizon - duration)
            p = Process(f"p{i}", round(start, 2), round(start + duration, 2), rng.randint(*demand_range))
            # o pico entre os que tocam p ocorre no início de p ou de um deles
            touching = [q for q in hosted[j] if q.overlaps(p)]
            times = [p.start] + [q.start for q in touching if q.start >= p.start]
            peak = max(p.demand + sum(q.demand for q in touching if q.start <= t <= q.end) for t in times)
            if peak <= resources[j].n_colors:
                hosted[j].append(p)
                processes.append(p)
                break
        else:
            raise RuntimeError(f"{name}: não coube o processo {i}; reduza per_resource")
    rng.shuffle(processes)
    return Instance(name=name, processes=processes, resources=resources)
