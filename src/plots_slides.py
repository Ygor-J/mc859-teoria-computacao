"""Versões dos gráficos para os slides: letra maior, um painel por figura."""
import matplotlib.pyplot as plt

import plots
from plots import MIN, SEM, MODELS, STYLE, load, num, save, size_axis, solved

plt.rcParams.update({"font.size": 13, "axes.titlesize": 13, "legend.fontsize": 12})


def perfil(rows):
    sub = [r for r in rows if r["objetivo"] == "colors" and r["orcamento"] == SEM and int(r["n"]) <= 120]
    fig, ax = plt.subplots(figsize=(7, 3.6), constrained_layout=True)
    for model in ("C", "A-clique", "A-aresta", "R-clique"):
        times = sorted(max(num(r, "tempo_s"), 0.01) for r in sub if r["modelo"] == model and solved(r))
        color, marker, _ = STYLE[model]
        ax.step([0.01] + times + [900], [0] + list(range(1, len(times) + 1)) + [len(times)], where="post",
                color=color, lw=2.6, label=f"{model}: {len(times)}")
    ax.axhline(24, color="#999999", lw=1, ls=":")
    ax.set_xscale("log")
    ax.set_xlabel("tempo (s)")
    ax.set_ylabel("instâncias resolvidas")
    ax.legend(loc="center left", bbox_to_anchor=(1.01, 0.5), title="resolvidas (de 24)", title_fontsize=11)
    save(fig, "slides_perfil")


def desfecho(rows):
    sub = [r for r in rows if r["objetivo"] == "colors" and r["orcamento"] == MIN and int(r["n"]) <= 120]
    ns = sorted({int(r["n"]) for r in sub})
    shades = {"ótimo provado": "#191919", "só viável": "#9c9c9c", "sem solução": "#ffffff"}
    fig, axes = plt.subplots(1, 3, figsize=(9, 3.2), sharey=True, constrained_layout=True)
    for ax, model in zip(axes, ("A-aresta", "A-clique", "R-clique")):
        bottom = [0.0] * len(ns)
        for label, color in shades.items():
            frac = []
            for n in ns:
                rs = [r for r in sub if r["modelo"] == model and int(r["n"]) == n]
                kinds = ["ótimo provado" if solved(r) else "só viável" if num(r, "valor") is not None
                         else "sem solução" for r in rs]
                frac.append(kinds.count(label) / len(rs))
            ax.bar(range(len(ns)), frac, bottom=bottom, width=0.75, color=color, edgecolor="#666666", lw=0.8,
                   label=label)
            bottom = [x + y for x, y in zip(bottom, frac)]
        ax.set_title(model)
        ax.set_xticks(range(len(ns)), [str(n) for n in ns], fontsize=11)
        ax.set_yticks([0, 0.5, 1], ["0", "50%", "100%"])
        ax.grid(axis="x", visible=False)
        ax.set_xlabel("processos")
    fig.legend(*axes[0].get_legend_handles_labels(), loc="outside upper center", ncols=3)
    save(fig, "slides_desfecho")


def compacto(rows):
    sub = [r for r in rows if r["modelo"] == "C" and r["objetivo"] == "colors" and r["orcamento"] == SEM]
    fig, ax = plt.subplots(figsize=(6, 3.4), constrained_layout=True)
    ax.scatter([int(r["n"]) for r in sub], [max(num(r, "tempo_s"), 0.001) for r in sub], color="#f2a600", s=70,
               edgecolor="white", lw=0.8, zorder=3)
    size_axis(ax, sub)
    ax.set_yscale("log")
    ax.axhline(900, color="#666666", lw=1, ls=":")
    ax.text(0.01, 900, "limite: 900 s", transform=ax.get_yaxis_transform(), fontsize=11, color="#666666",
            va="bottom")
    ax.set_ylabel("tempo do modelo C (s)")
    save(fig, "slides_compacto")


def orcamento(rows):
    cost = {r["instancia"]: num(r, "valor") for r in rows if r["modelo"] == "C" and r["objetivo"] == "cost"}
    sem = [r for r in rows if r["modelo"] == "C" and r["objetivo"] == "colors" and r["orcamento"] == SEM
           and cost.get(r["instancia"])]
    fig, ax = plt.subplots(figsize=(6, 3.4), constrained_layout=True)
    ax.scatter([int(r["n"]) for r in sem], [100 * (num(r, "custo") / cost[r["instancia"]] - 1) for r in sem],
               color="#257de0", s=70, edgecolor="white", lw=0.8, zorder=3)
    size_axis(ax, sem)
    ax.set_ylim(bottom=-2)
    ax.set_ylabel("custo a mais sem\norçamento (%)")
    save(fig, "slides_orcamento")


def online(_rows):
    st = plots.online_stats(plots.load_online())
    fig, ax = plt.subplots(figsize=(7, 3.4), constrained_layout=True)
    for k, (sc, (label, color, hatch)) in enumerate(plots.SCENARIOS.items()):
        xs = [i + (k - 0.5) * 0.38 for i in range(len(plots.RULES))]
        bars = ax.bar(xs, [st[sc, r][0] for r in plots.RULES], width=0.35, color=color, hatch=hatch,
                      edgecolor="white", lw=0, label=label)
        ax.bar_label(bars, fmt="%.0f%%", fontsize=11)
    ax.set_xticks(range(len(plots.RULES)), plots.RULES)
    ax.grid(axis="x", visible=False)
    ax.margins(y=0.18)
    ax.set_ylabel("vagas a mais que\no ótimo (%)")
    ax.legend(loc="upper left")
    save(fig, "slides_online")


if __name__ == "__main__":
    data = load()
    for make in (perfil, desfecho, compacto, orcamento, online):
        make(data)
