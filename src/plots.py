"""Gráficos do relatório e dos slides a partir de results/experimentos.csv."""
import csv
import math
import os
import statistics
from collections import defaultdict

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = os.path.dirname(os.path.abspath(__file__))
CSV_PATH = os.path.join(HERE, "..", "results", "experimentos.csv")
FIG_DIR = os.path.join(HERE, "..", "figuras")

# cor fixa por modelo; marcador e traço são a codificação redundante (impressão/daltonismo)
STYLE = {
    "A-aresta": ("#257de0", "o", "-"),
    "A-clique": ("#f47230", "s", "-"),
    "R-clique": ("#00b894", "^", "-"),
    "C": ("#f2a600", "D", "-"),
    "R-aresta": ("#ee7fac", "v", "--"),
}
MODELS = list(STYLE)
SEM, MIN = "sem", "min"
TITLES = {SEM: "sem orçamento", MIN: "custo ≤ custo mínimo"}

plt.rcParams.update({
    "font.size": 9, "axes.spines.top": False, "axes.spines.right": False, "axes.edgecolor": "#999999",
    "axes.labelcolor": "#191919", "xtick.color": "#666666", "ytick.color": "#666666", "axes.grid": True,
    "grid.color": "#e6e6e6", "grid.linewidth": 0.6, "axes.axisbelow": True, "legend.frameon": False,
    "axes.titlesize": 9, "pdf.fonttype": 42,
})


def num(row, key):
    return float(row[key]) if row.get(key) not in (None, "", "None") else None


def load():
    with open(CSV_PATH) as f:
        return list(csv.DictReader(f))


def solved(row):
    return row["status"] == "optimal" and row["verificacao"] == "ok"


def save(fig, name):
    os.makedirs(FIG_DIR, exist_ok=True)
    fig.savefig(os.path.join(FIG_DIR, name + ".pdf"), bbox_inches="tight")
    fig.savefig(os.path.join(FIG_DIR, name + ".png"), bbox_inches="tight", dpi=150)
    plt.close(fig)


def plot_line(ax, model, xs, ys):
    color, marker, ls = STYLE[model]
    ax.plot(xs, ys, ls=ls, marker=marker, color=color, lw=1.8, ms=5.5, mec="white", mew=0.6, label=model)


def by_model_n(rows, value):
    data = defaultdict(lambda: defaultdict(list))
    for r in rows:
        v = value(r)
        if v is not None:
            data[r["modelo"]][int(r["n"])].append(v)
    return data


def size_axis(ax, rows, log=True):
    ns = sorted({int(r["n"]) for r in rows})
    if log:
        ax.set_xscale("log")
    ax.set_xticks(ns, [str(n) for n in ns])
    ax.minorticks_off()
    ax.set_xlabel("número de processos")


def fig_lp_and_size(rows):
    """Força da relaxação linear e tamanho do modelo."""
    base = [r for r in rows if r["objetivo"] == "colors" and r["orcamento"] == SEM and int(r["n"]) <= 120
            and r["modelo"] in STYLE]
    fig, (a, b) = plt.subplots(1, 2, figsize=(7, 2.5), constrained_layout=True)
    lp = by_model_n(base, lambda r: num(r, "lp") / num(r, "pico") if num(r, "lp") is not None else None)
    nz = by_model_n(base, lambda r: num(r, "n_nonzeros"))
    for model in MODELS:
        for ax, data in ((a, lp), (b, nz)):
            if data[model]:
                ns = sorted(data[model])
                plot_line(ax, model, ns, [statistics.mean(data[model][n]) for n in ns])
    a.text(0.02, 0.83, "A-clique, R-clique e C coincidem", transform=a.transAxes, fontsize=8, color="#666666")
    a.set_ylabel("limitante LP / pico")
    a.set_ylim(0, 1.08)
    b.set_yscale("log")
    b.set_ylabel("não-zeros (média)")
    for ax in (a, b):
        size_axis(ax, base)
    fig.legend(*b.get_legend_handles_labels(), loc="outside upper center", ncols=5)
    save(fig, "lp_tamanho")


def fig_profile(rows):
    """Instâncias com ótimo provado em até t segundos (construção não incluída)."""
    sub = [r for r in rows if r["objetivo"] == "colors" and int(r["n"]) <= 120 and r["modelo"] in STYLE
           and r["modelo"] != "R-aresta"]
    fig, axes = plt.subplots(1, 2, figsize=(7, 2.5), sharey=True, constrained_layout=True)
    for ax, b in zip(axes, (SEM, MIN)):
        total = len({r["instancia"] for r in sub if r["orcamento"] == b})
        for model in MODELS:
            times = sorted(max(num(r, "tempo_s"), 0.01) for r in sub
                           if r["modelo"] == model and r["orcamento"] == b and solved(r))
            if model == "R-aresta" or not times:
                continue
            color, marker, ls = STYLE[model]
            ax.step([0.01] + times + [900], [0] + list(range(1, len(times) + 1)) + [len(times)], where="post",
                    color=color, lw=1.8, ls=ls, label=model, marker=marker, markevery=[len(times)], ms=6)
        ax.axhline(total, color="#999999", lw=0.8, ls=":")
        ax.set_xscale("log")
        ax.set_xlabel("tempo (s)")
        ax.set_title(TITLES[b])
    axes[0].set_ylabel("instâncias resolvidas")
    fig.legend(*axes[0].get_legend_handles_labels(), loc="outside upper center", ncols=4)
    save(fig, "perfil")


def fig_outcome(rows):
    """Por tamanho: fração de instâncias com ótimo, só viável, ou sem solução."""
    sub = [r for r in rows if r["objetivo"] == "colors" and int(r["n"]) <= 120]
    models = ["A-aresta", "A-clique", "R-clique"]
    ns = sorted({int(r["n"]) for r in sub})
    shades = {"ótimo provado": "#191919", "só viável": "#9c9c9c", "sem solução": "#ffffff"}
    fig, axes = plt.subplots(2, 3, figsize=(7, 3.4), sharex=True, sharey=True, constrained_layout=True)
    for i, b in enumerate((SEM, MIN)):
        for ax, model in zip(axes[i], models):
            bottom = [0.0] * len(ns)
            for label, color in shades.items():
                frac = []
                for n in ns:
                    rs = [r for r in sub if r["modelo"] == model and r["orcamento"] == b and int(r["n"]) == n]
                    kinds = ["ótimo provado" if solved(r) else "só viável" if num(r, "valor") is not None
                             else "sem solução" for r in rs]
                    frac.append(kinds.count(label) / len(rs) if rs else 0.0)
                ax.bar(range(len(ns)), frac, bottom=bottom, width=0.7, color=color, edgecolor="#666666", lw=0.6,
                       label=label)
                bottom = [x + y for x, y in zip(bottom, frac)]
            ax.set_title(f"{model}, {TITLES[b]}", fontsize=8)
            ax.set_xticks(range(len(ns)), [str(n) for n in ns])
            ax.set_yticks([0, 0.5, 1], ["0", "50%", "100%"])
            ax.grid(axis="x", visible=False)
    for ax in axes[1]:
        ax.set_xlabel("processos")
    fig.legend(*axes[0][0].get_legend_handles_labels(), loc="outside upper center", ncols=3)
    save(fig, "desfecho")


def fig_heuristic(rows):
    """Custo do EEGP em relação ao melhor custo conhecido (modelo C)."""
    ref = {r["instancia"]: num(r, "valor") for r in rows if r["modelo"] == "C" and r["objetivo"] == "cost"}
    eegp = [r for r in rows if r["modelo"] == "EEGP" and ref.get(r["instancia"])]
    fig, ax = plt.subplots(figsize=(4.6, 2.4), constrained_layout=True)
    for regime, color, marker, dx in (("folgado", "#257de0", "o", 0.97), ("apertado", "#f47230", "s", 1.03)):
        rs = [r for r in eegp if r["regime"] == regime]
        ok = [(int(r["n"]) * dx, 100 * (num(r, "custo") / ref[r["instancia"]] - 1)) for r in rs
              if num(r, "custo") is not None]
        fail = sum(1 for r in rs if num(r, "custo") is None)
        ax.scatter([x for x, _ in ok], [y for _, y in ok], color=color, marker=marker, s=34, edgecolor="white",
                   lw=0.6, zorder=3, label=f"{regime} ({fail} de {len(rs)} sem solução)")
    size_axis(ax, eegp)
    ax.set_ylabel("custo do EEGP acima\ndo modelo C (%)")
    ax.set_ylim(bottom=0)
    fig.legend(*ax.get_legend_handles_labels(), fontsize=8, loc="outside upper center", ncols=2)
    save(fig, "eegp")


def fig_compact(rows):
    """Tempo do modelo compacto, incluindo as instâncias grandes."""
    fig, ax = plt.subplots(figsize=(4.6, 2.4), constrained_layout=True)
    sub = [r for r in rows if r["modelo"] == "C"]
    series = (("colors", SEM, "min cores", "#257de0", "o"), ("cost", SEM, "min custo", "#f47230", "s"),
              ("colors", MIN, "min cores, custo ≤ mín.", "#00b894", "^"))
    for k, (obj, b, label, color, marker) in enumerate(series):
        rs = [r for r in sub if r["objetivo"] == obj and r["orcamento"] == b and num(r, "tempo_s") is not None]
        ax.scatter([int(r["n"]) * (0.95 + 0.05 * k) for r in rs], [max(num(r, "tempo_s"), 0.001) for r in rs],
                   color=color, marker=marker, s=28, edgecolor="white", lw=0.5, zorder=3, label=label)
    size_axis(ax, sub)
    ax.set_yscale("log")
    ax.axhline(900, color="#666666", lw=0.8, ls=":")
    ax.set_ylabel("tempo (s)")
    ax.text(0.01, 900, "limite", transform=ax.get_yaxis_transform(), fontsize=8, color="#666666", va="bottom")
    fig.legend(*ax.get_legend_handles_labels(), fontsize=8, loc="outside upper center", ncols=3, columnspacing=0.8, handletextpad=0.2)
    save(fig, "compacto")


def fig_budget(rows):
    """Cores mínimas não mudam com o orçamento, mas o custo da solução sem orçamento é maior."""
    cost = {r["instancia"]: num(r, "valor") for r in rows if r["modelo"] == "C" and r["objetivo"] == "cost"}
    sem = [r for r in rows if r["modelo"] == "C" and r["objetivo"] == "colors" and r["orcamento"] == SEM]
    fig, ax = plt.subplots(figsize=(4.6, 2.4), constrained_layout=True)
    for regime, color, marker, dx in (("folgado", "#257de0", "o", 0.97), ("apertado", "#f47230", "s", 1.03)):
        rs = [r for r in sem if r["regime"] == regime and cost.get(r["instancia"])]
        ax.scatter([int(r["n"]) * dx for r in rs], [100 * (num(r, "custo") / cost[r["instancia"]] - 1) for r in rs],
                   color=color, marker=marker, s=34, edgecolor="white", lw=0.6, zorder=3, label=regime)
    size_axis(ax, sem)
    ax.set_ylabel("custo extra sem\norçamento (%)")
    ax.set_ylim(bottom=-2)
    fig.legend(*ax.get_legend_handles_labels(), fontsize=8, loc="outside upper center", ncols=2)
    save(fig, "orcamento")


def load_online():
    with open(os.path.join(HERE, "..", "results", "online.csv")) as f:
        return list(csv.DictReader(f))


RULES = ["menos vagas", "menor custo", "primeiro", "mais cheio"]
SCENARIOS = {"inicio": ("chegada no início", "#257de0", ""), "antecedencia": ("com antecedência", "#f47230", "//")}


def online_stats(rows):
    """Por cenário e regra: mediana de cores extras (só execuções em que nenhuma regra recusou) e % com recusa."""
    refused = defaultdict(bool)
    for r in rows:
        refused[r["instancia"], r["cenario"], r["amostra"]] |= r["recusados"] != "0"
    out = {}
    for sc in SCENARIOS:
        for rule in RULES:
            rs = [r for r in rows if r["cenario"] == sc and r["regra"] == rule]
            paired = [100 * (int(r["cores"]) / int(r["otimo_offline"]) - 1) for r in rs
                      if not refused[r["instancia"], sc, r["amostra"]]]
            fail = {g: 100 * sum(r["recusados"] != "0" for r in rs if r["regime"] == g)
                    / sum(r["regime"] == g for r in rs) for g in ("folgado", "apertado")}
            out[sc, rule] = (statistics.median(paired), len(paired), max(paired), fail)
    return out


def fig_online(rows):
    """Versão dinâmica: preço de decidir sem ver o futuro."""
    st = online_stats(load_online())
    fig, axes = plt.subplots(1, 2, figsize=(7, 2.3), constrained_layout=True)
    for k, (sc, (label, color, hatch)) in enumerate(SCENARIOS.items()):
        xs = [i + (k - 0.5) * 0.38 for i in range(len(RULES))]
        for ax, vals in ((axes[0], [st[sc, r][0] for r in RULES]), (axes[1], [st[sc, r][3]["apertado"] for r in RULES])):
            bars = ax.bar(xs, vals, width=0.35, color=color, hatch=hatch, edgecolor="white", lw=0, label=label)
            ax.bar_label(bars, fmt="%.0f", fontsize=8, color="#191919")
    for ax in axes:
        ax.set_xticks(range(len(RULES)), [r.replace(" ", "\n") for r in RULES], fontsize=8)
        ax.grid(axis="x", visible=False)
        ax.margins(y=0.15)
    axes[0].set_ylabel("cores acima do\nótimo offline (%)")
    axes[1].set_ylabel("execuções com\nrecusa, apertado (%)")
    fig.legend(*axes[0].get_legend_handles_labels(), loc="outside upper center", ncols=2)
    save(fig, "online")


def summary(rows):
    """Números usados no texto."""
    bad = [r for r in rows if r["verificacao"] not in ("ok", "sem_solucao", "") and r["status"] != "too_large"]
    print(f"linhas={len(rows)}  verificação com erro={len(bad)}")
    for r in bad:
        print("  ", r["instancia"], r["modelo"], r["orcamento"], r["status"], r["verificacao"])
    best = defaultdict(dict)
    for r in rows:
        if r["objetivo"] == "colors" and solved(r):
            best[r["instancia"], r["orcamento"]][r["modelo"]] = round(num(r, "valor"))
    print("ótimos discordantes:", [k for k, v in best.items() if len(set(v.values())) > 1])
    for b in (SEM, MIN, "min+10%"):
        for model in MODELS:
            print(f"\n{model} [{b}]")
            for n in sorted({int(r["n"]) for r in rows}):
                rs = [r for r in rows if r["modelo"] == model and r["orcamento"] == b and int(r["n"]) == n
                      and r["objetivo"] == "colors"]
                if rs:
                    ok = [num(r, "tempo_s") for r in rs if solved(r)]
                    feas = sum(1 for r in rs if num(r, "valor") is not None)
                    print(f"  n={n}: {len(rs)} exec, ótimo={len(ok)}, viável={feas}, "
                          f"mediana_t={statistics.median(ok) if ok else math.nan:.2f}, "
                          f"status={sorted({r['status'] for r in rs})}")
    c = {r["instancia"]: r for r in rows if r["modelo"] == "C" and r["objetivo"] == "colors" and r["orcamento"] == SEM}
    cm = {r["instancia"]: r for r in rows if r["modelo"] == "C" and r["objetivo"] == "colors" and r["orcamento"] == MIN}
    above = [i for i, r in c.items() if solved(r) and round(num(r, "valor")) > round(num(r, "pico"))]
    print(f"\nC: ótimo acima do pico em {len(above)} de {sum(map(solved, c.values()))}: {above}")
    both = [i for i in c if i in cm and solved(c[i]) and solved(cm[i])]
    diff = [i for i in both if round(num(c[i], "valor")) != round(num(cm[i], "valor"))]
    for key, val in online_stats(load_online()).items():
        print("online", key, val)
    print(f"trade-off (B muda o nº de cores): {len(diff)} de {len(both)}: {diff}")


if __name__ == "__main__":
    data = load()
    for make in (fig_lp_and_size, fig_profile, fig_outcome, fig_heuristic, fig_compact, fig_budget, fig_online):
        make(data)
    summary(data)
