# Reserva de recursos em nuvem como coloração com agrupamento

Projeto de MC859 (Unicamp). Compara formulações de Programação Linear Inteira para
uma variante do problema de Ghribi & Zeghlache (IEEE CLOUD, 2014).

## Problema

Cada processo `i` ocupa `d_i` unidades em um intervalo fechado `[start, end]`. Cada recurso
`j` oferece um conjunto de cores (vagas), cada uma com um custo. Duas unidades de processos que
se sobrepõem no tempo não compartilham cor, e todas as unidades de um processo ficam no mesmo
recurso. Minimizamos o número de cores abertas, opcionalmente com custo total limitado por `B`.

## Estrutura

| Arquivo (`src/`) | Conteúdo |
|---|---|
| `instance.py` | dados, leitura/escrita em JSON e geradores |
| `common.py` | cliques, coloração por recurso, parâmetros do solver |
| `model_pli.py` | **A**: atribuição, conflitos por aresta ou por clique |
| `model_representatives.py` | **R**: representantes assimétricos, por aresta ou por clique |
| `model_compact.py` | **C**: compacto, sem variáveis por unidade |
| `eegp_heuristic.py` | heurística EEGP adaptada do artigo |
| `bruteforce.py`, `verify.py` | força bruta e verificador independente de soluções |
| `validate_bruteforce.py` | confere A, R e C contra a força bruta |
| `generate_planted_instances.py` | gera as instâncias finais |
| `online.py` | versão dinâmica simples: regras gulosas contra o ótimo offline |
| `run_experiments.py` | experimentos (CSV retomável) |
| `plots.py` | gráficos e resumo numérico |
| `plots_slides.py` | versões dos gráficos com letra maior, para os slides |

`instances/`: instâncias. `results/experimentos.csv`: resultados finais
(`resultados.csv` é o do checkpoint de 6/nov). `figuras/`: gráficos.

## Instalação

Python 3.12 e Gurobi 14 **com licença** (a acadêmica é gratuita; a que vem com o `pip` só resolve
modelos pequenos, o que basta para a validação). Coloque a licença em `~/gurobi.lic`, fora do repositório.

```bash
conda create -n gurobi python=3.12 && conda activate gurobi
pip install -r requirements.txt
```

## Execução

```bash
cd src
python validate_bruteforce.py                 # validação (menos de 1 min)
python generate_planted_instances.py          # regenera as instâncias (determinístico)
python run_experiments.py --time-limit 900    # experimentos completos (muitas horas; retomável)
python online.py                              # versão dinâmica (requer o CSV acima; segundos)
python plots.py                               # gráficos em ../figuras
python plots_slides.py                        # gráficos dos slides (figuras/slides_*)
```

Teste rápido, sem mexer nos resultados:

```bash
python run_experiments.py --time-limit 10 --sizes 20 --out /tmp/teste.csv
```

## Relatório e slides

```bash
tectonic relatorio_final.tex && tectonic apresentacao.tex
```

`apresentacao.tex` é a versão apresentada (visual); `apresentacao_detalhada.tex` tem mais texto e fórmulas.

```bash
# (opcional) versão detalhada
tectonic apresentacao_detalhada.tex
```

ou `pdflatex`, `bibtex`, `pdflatex`, `pdflatex`.
